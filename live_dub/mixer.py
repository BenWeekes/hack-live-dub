"""A2C.5: the process stage (A2CMouthV5, per speech mark) and the BSMixer (to frame rate)."""
import math

import numpy as np

from .client_equiv import SPLIT_CENTER_PART
from .constants import DISPATCH_UPDATE_LAG_MS, ENGINE_FRAME_MS


# ===========================================================================================
# Process stage — what A2CMouthV5.executeSpeechMark does to one speech mark
# ===========================================================================================

class OneEuro:
    """The 1€ filter. `te` is the sampling period the parameters were tuned at (the model's
    own ~25 Hz mark rate), not the output frame rate."""

    def __init__(self, min_cutoff, beta, d_cutoff, te):
        self.min_cutoff, self.beta, self.d_cutoff, self.te = min_cutoff, beta, d_cutoff, te
        self.x_prev = self.x_raw_prev = None
        self.dx_prev = 0.0

    @staticmethod
    def _alpha(te, cutoff):
        r = 2 * math.pi * cutoff * te
        return r / (r + 1)

    def filter(self, x):
        if self.x_prev is None:
            self.x_prev = self.x_raw_prev = x
            return x
        dx = (x - self.x_raw_prev) / self.te
        self.x_raw_prev = x
        a_d = self._alpha(self.te, self.d_cutoff)
        self.dx_prev = a_d * dx + (1 - a_d) * self.dx_prev
        a = self._alpha(self.te, self.min_cutoff + self.beta * abs(self.dx_prev))
        self.x_prev = a * x + (1 - a) * self.x_prev
        return self.x_prev


def smoothstep(x, a, b):
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def wm_drivers(cfg, narrow, quarter, center):
    """The wrinkle drivers (A2CMouthV5): `WmBands` band functions of the lip modes (filtered
    and gated, before their multipliers), then each driver's own <Name>Multiplier / Min /
    Max, held to [0, 1]. Returns {name: value} for `cfg['wmDrivers']`. No velocity clamp:
    that is the mixer's (or `wm_clamp`'s)."""
    sp = cfg['speechStyleParams']
    B, H = sp['WmBands'], cfg['wmHeightParams']
    height = H['lipsBothCenterPart'] * center + H['lipsBothQuarterPart'] * quarter
    wm = {
        'wmPurse': smoothstep(narrow, B['purseStart'], B['purseFull'])
                   * (1 - smoothstep(height, B['purseHeightStart'], B['purseHeightFull'])),
        'wmFunnel': smoothstep(-quarter, B['sealStart'], B['sealFull'])
                    * smoothstep(height, B['funnelHeightStart'], B['funnelHeightFull']),
        'wmWiden': smoothstep(-narrow, B['widenStart'], B['widenFull']),
    }
    out = {}
    for name in cfg['wmDrivers']:
        key = name[0].upper() + name[1:]                       # wmPurse -> WmPurse
        v = wm[name] * sp.get(key + 'Multiplier', 1.0)
        lo, hi = sp.get(key + 'Min'), sp.get(key + 'Max')
        if lo is not None:
            v = max(v, lo)
        if hi is not None:
            v = min(v, hi)
        out[name] = min(max(v, 0.0), 1.0)
    return out


def wm_clamp(cfg, name, seq, fps):
    """One wrinkle driver's velocity clamp over a sequence of output frames at `fps`, as the
    mixer's per-channel clip does it: <Name>MaxVelocity per 16.67 ms, scaled by the frame
    interval, from 0. Unchanged when the config has no MaxVelocity for it."""
    mv = cfg['speechStyleParams'].get(name[0].upper() + name[1:] + 'MaxVelocity')
    if mv is None:
        return np.asarray(seq, np.float64)
    m = mv * (1000.0 / fps) / ENGINE_FRAME_MS
    out, prev = np.zeros(len(seq)), 0.0
    for i, t in enumerate(seq):
        prev = max(prev - m, min(float(t), prev + m))
        out[i] = prev
    return out


class ProcessStage:
    def __init__(self, cfg, no_euro=False, no_gate=False, couple_minmax=False):
        self.cfg = cfg
        self.no_euro, self.no_gate = no_euro, no_gate
        self.couple_minmax = couple_minmax
        self.order = cfg['bsOrder']
        self.result_order = cfg['resultOrder']
        self.sp = cfg['speechStyleParams']
        self.filters = {k: OneEuro(v['minCutoff'], v['beta'], v['dCutoff'], v.get('te', 0.04))
                        for k, v in cfg['oneEuro'].items()}
        self.driver_filters = {k: OneEuro(v['minCutoff'], v['beta'], v['dCutoff'],
                                          v.get('te', 0.04))
                               for k, v in cfg['driverFilters'].items()}

    def step(self, raw):
        cfg, sp = self.cfg, self.sp
        sm = {n: float(raw[i]) for i, n in enumerate(self.order)}

        # 1. per-blendshape OneEuro
        if not self.no_euro:
            for n in list(sm):
                f = self.filters.get(n)
                if f is not None:
                    sm[n] = f.filter(sm[n])

        # 2. closure gate, on the mouth-open HEIGHT (centre + quarter parting, the WM height
        #    basis) as the engine's applyClosureGate does: a negative height is floored at 0,
        #    anything below threshold x wc is squashed by h^gamma, and the correction is
        #    written back to the gated mode. With quarterPart = 0 this is exactly the old
        #    scalar gate on the mode; a mode outside the height basis still gets that.
        g = cfg['closureGate']
        x = sm.get(g['bs'])
        if not self.no_gate and x is not None:
            thr, gam = g['threshold'], g['gamma']
            H = cfg['wmHeightParams']
            wc = H.get(g['bs'])
            if wc is None or wc <= 0:
                if x < thr:
                    sm[g['bs']] = thr * (max(x, 0.0) / thr) ** gam
            else:
                h = wc * x + H['lipsBothQuarterPart'] * sm.get('lipsBothQuarterPart', 0.0)
                thr_h = wc * thr
                if h < thr_h:
                    h_gated = thr_h * (max(h, 0.0) / thr_h) ** gam
                    sm[g['bs']] = x + (h_gated - h) / wc

        # 3. multipliers and clamps
        val, bnd = {}, {}
        for n in self.order:
            mult = sp.get(cfg['multiplierKeys'].get(n, ''), 1.0)
            val[n] = sm[n] * (1.0 if mult is None else mult)
            bnd[n] = (sp.get(cfg['minKeys'].get(n, ''), -10),
                      sp.get(cfg['maxKeys'].get(n, ''), 10))

        if self.couple_minmax:
            # Scale the whole pose by ONE factor instead of clipping each channel on its
            # own, the same argument as the coupled velocity clamp: an independent clip
            # moves one mode and not the others, so the pose leaves its own trajectory and
            # the mouth shape distorts. Scoped to bsOrder, like the velocity coupling --
            # lipsCheekRaise and the wm* drivers are derived band functions and must not
            # set the pace for the mouth.
            #
            # A scale can only pull a value back TOWARDS zero, so it can fix an overshoot
            # (|v| past a bound of the same sign) and cannot fix a value that is the wrong
            # side of zero from its bound -- LipsBothNarrowMin and LipsJawDownMin are both
            # 0.0, and a negative value there would need s = 0, i.e. the whole face to
            # rest. Those fall through to the per-channel clip below, which is the only
            # sane reading of a one-sided floor at zero.
            s = 1.0
            for n in self.order:
                v, (lo, hi) = val[n], bnd[n]
                if v > hi > 0:
                    s = min(s, hi / v)
                elif v < lo < 0:
                    s = min(s, lo / v)
            if s < 1.0:
                for n in self.order:
                    val[n] *= s

        out = {}
        for n in self.order:
            lo, hi = bnd[n]
            v = min(max(lo, val[n]), hi)
            if n == 'lipsNarrow' and v > 0:
                v *= sp['PurseMultiplier']
            out[n] = v

        # 4. skin drivers — projections of the lip modes, each with its own OneEuro, then
        #    the driver's own <Name>Multiplier / Min / Max (applyPerBSParams).
        #    --no-euro bypasses these too: they are OneEuro filters like any other, and a
        #    render described as unfiltered must not leave one running on the face.
        nmodes = len(cfg['lipModes'])
        for d in cfg['skinDrivers']:
            s = sum(out[self.order[i]] * d['dir'][i] for i in range(nmodes))
            s = min(max((max(0.0, s - d['lo'])) / d['hi'], 0.0), 1.0)
            v = s if self.no_euro else self.driver_filters[d['name']].filter(s)
            out[d['name']] = self.per_bs(d['name'], v)

        # 5. wrinkle drivers — bands on the filtered, PRE-multiplier modes. These drive
        #    wrinkle-map textures, not geometry; the renderer blends them in with --wm.
        out.update(wm_drivers(cfg, sm['lipsBothNarrow'], sm['lipsBothQuarterPart'],
                              sm['lipsBothCenterPart']))

        # 6. Speech.SplitCenterPart (A2CMouthV5.applySplitCenterPart): lipsTopCenterPart and
        #    lipsBottomCenterPart each take the gated, PRE-multiplier centre part through
        #    their OWN Multiplier / Min / Max. The Both channel stays here for the drivers
        #    above but is not in resultOrder, so it never reaches the mixer.
        if cfg.get('splitCenterPart'):
            x = sm['lipsBothCenterPart']
            for n in SPLIT_CENTER_PART:
                out[n] = self.per_bs(n, x)
        return [out[n] for n in self.result_order]

    def per_bs(self, name, v):
        """A2CMouth.applyPerBSParams: <Name>Multiplier, then <Name>Min, then <Name>Max,
        each only if the style params carry it."""
        sp, key = self.sp, name[0].upper() + name[1:]
        if sp.get(key + 'Multiplier') is not None:
            v *= sp[key + 'Multiplier']
        if sp.get(key + 'Min') is not None:
            v = max(v, sp[key + 'Min'])
        if sp.get(key + 'Max') is not None:
            v = min(v, sp[key + 'Max'])
        return v


# ===========================================================================================
# BSMixer — mark rate to frame rate, with the velocity clamp
# ===========================================================================================

class Mixer:
    """BSMixer, one tick at a time: `push` a processed mark as it arrives, `tick` an output
    frame. Hold each mark until the next arrives, rate-limit, apply the dispatch gain and
    tween. The state carried from tick to tick (the clamp's last output, the mesh value, the
    Animator tweens) is the client's, so stepping it is how the client runs it.

    The clamp allowance is `<Name>MaxVelocity` per 16.67 ms, so on a grid that is not 60 fps
    it is scaled by the real frame interval -- otherwise a 25 fps render would clamp 2.4x
    harder than the engine does. The output rate can therefore be anything; the engine's
    velocities hold at every rate.

    Config `interpolateMarks: true` replaces the hold with a linear blend: between marks k
    and k+1 the target moves from mark k to mark k+1 in proportion to elapsed time, so a
    25 fps model step is spread over the 2-3 output frames it spans instead of landing in
    one. That needs mark k+1 before it is due: a one-mark look-ahead (`lookahead_ms`), so
    the mouth runs one mark (40 ms) behind the marks, and live the audio is delayed by the
    same amount to keep the sync (a2c4-train CLIENT_MARK_INTERPOLATION.md). A tick is only
    correct if every mark up to its time + `lookahead_ms` has been pushed. Before the first
    mark the blend starts from the zero pose one mark period earlier; after the last mark,
    or while the next has not arrived, it holds the last one.

    The engine's `holdDelayFrames` jitter buffer is not modelled: its one use, waiting for a
    mark to have landed, is covered by the interpolation look-ahead."""

    def __init__(self, cfg, fps, mark_period_ms, no_clamp=False, unclamp=(), couple=False,
                 knee=0.0):
        self.names = names = cfg['resultOrder']
        sp = cfg['speechStyleParams']
        # `unclamp` lifts the limiter on named channels only, leaving the rest clamped — the
        # way to test whether one channel's allowance is what distorts a whole articulation.
        self.maxvel = [None if n in unclamp else sp.get(n[0].upper() + n[1:] + 'MaxVelocity')
                       for n in names]
        # Coupling is scoped to the lip modes. `resultOrder` also carries lipsCheekRaise and
        # the wm* wrinkle drivers, which are band functions derived from the modes -- wmFunnel
        # alone asks for 16.8x its allowance on a normal take -- so coupling to them would let
        # a texture driver set the pace for the whole mouth. They keep the per-channel clip.
        # cfg['coupledModes'] is the engine's coupled set when it differs from bsOrder
        # (SplitCenterPart puts Top/Bottom in place of Both).
        lip = set(cfg.get('coupledModes', cfg['bsOrder']))
        self.grp = [j for j, n in enumerate(names) if n in lip]
        self.gset = set(self.grp)
        self.nef = (1000.0 / fps) / ENGINE_FRAME_MS
        self.mult, fade = cfg['bsMultiplier'], cfg['frameFadeIn']
        self.frac = min(1.0, (1.0 / fps) / fade) if fade > 0 else 1.0
        self.interp = bool(cfg.get('interpolateMarks', False))
        self.period = mark_period_ms
        self.lookahead_ms = mark_period_ms if self.interp else 0.0
        self.no_clamp, self.couple, self.knee = no_clamp, couple, knee
        # cfg['dispatchTween'] (client equivalence): BSMixer dispatches every tick through
        # Animator.morphTo(name, value, frameFadeIn), whose tween only moves its END while
        # active and re-arms once finished (a sawtooth, see mixer4). frameFadeIn 0 is an
        # immediate write. Without the flag, the older one-pole approximation `frac` is kept.
        self.exact_tween = bool(cfg.get('dispatchTween'))
        self.fade_ms = fade * 1000.0
        self.tw = {}                    # Animator tween: channel index -> [start, end, t0_ms]
        self.prev = [0.0] * len(names)  # what the clamp let through last frame
        self.cur = [0.0] * len(names)   # the tween's output, i.e. the mesh value
        self.zero = [0.0] * len(names)
        self.times, self.marks = [], []

    def push(self, t_ms, row):
        """A processed mark at its time. Marks must come in time order."""
        if self.times and t_ms <= self.times[-1]:
            raise ValueError(f'mark at {t_ms} ms after one at {self.times[-1]} ms')
        self.times.append(t_ms)
        self.marks.append(row)

    def newest_ms(self):
        return self.times[-1] if self.times else None

    def discard_before(self, t_ms):
        """Bound live history, preserving predecessors for future interpolation.

        Does not alter clamp/tween state. Call only with a cutoff earlier than
        subsequent tick times. Offline callers need not use this method.
        """
        import bisect
        keep = max(0, bisect.bisect_right(self.times, t_ms)-2)
        if keep:
            del self.times[:keep]
            del self.marks[:keep]

    def _dispatch(self, j, val, t_ms):
        cur, tw = self.cur, self.tw
        if not self.exact_tween:
            cur[j] += (val - cur[j]) * self.frac
            return
        if self.fade_ms <= 0:
            cur[j] = val
            return
        if j in tw:
            tw[j][1] = val
        else:
            tw[j] = [cur[j], val, t_ms]
        s0, e, t0 = tw[j]
        x = (t_ms + DISPATCH_UPDATE_LAG_MS - t0) / self.fade_ms
        if x > 1.0:
            cur[j] = e
            del tw[j]
        else:
            cur[j] = s0 + (e - s0) * x

    def tick(self, t_ms, nef=None, target=None):
        """The mesh values at output time `t_ms` (a list, in `names` order). `nef` overrides
        the frame interval (in engine frames) for this tick; `target` replaces the clamp's
        input (a captured BSMixer.update input)."""
        import bisect
        nef = self.nef if nef is None else nef
        marks, prev, names, maxvel = self.marks, self.prev, self.names, self.maxvel
        k = bisect.bisect_right(self.times, t_ms) - 1
        tgt = self.zero if k < 0 else marks[k]
        if self.interp and k + 1 < len(marks):
            a_pose = self.zero if k < 0 else marks[k]
            t0 = self.times[0] - self.period if k < 0 else self.times[k]
            t1 = self.times[k + 1]
            a = min(1.0, max(0.0, (t_ms - t0) / (t1 - t0))) if t1 > t0 else 1.0
            b_pose = marks[k + 1]
            tgt = [x + (y - x) * a for x, y in zip(a_pose, b_pose)]
        if target is not None:
            tgt = target
        if self.couple and not self.no_clamp:
            # One scale for the whole step. The channel furthest over its own allowance
            # sets the pace for all of them, so the direction of the move is preserved
            # exactly: the pose can only lag ALONG the trajectory, never leave it, and
            # two modes can no longer arrive on different frames. That arrival skew is
            # what the independent per-channel clip below produces, and it reads as the
            # mouth shape wobbling while every single channel stays monotone.
            #
            # knee = 0 is a hard limit (s = 1/need). knee > 0 lets the tail through,
            # bounded: as need -> inf, s * need -> 1 + knee, so no channel ever moves
            # faster than (1 + knee) x its MaxVelocity.
            knee = self.knee
            need = 0.0
            for j in self.grp:
                mv = maxvel[j]
                if mv is None:
                    continue
                need = max(need, abs(tgt[j] - prev[j]) / (mv * nef))
            s = 1.0 if need <= 1.0 else (1.0 + knee) / (need + knee)
            for j in range(len(names)):
                if j in self.gset:
                    t = prev[j] + (tgt[j] - prev[j]) * s
                else:
                    t = tgt[j]                         # derived driver: its own clip
                    mv = maxvel[j]
                    if mv is not None:
                        m = mv * nef
                        t = max(prev[j] - m, min(t, prev[j] + m))
                prev[j] = t
                self._dispatch(j, t * self.mult, t_ms)
        else:
            for j in range(len(names)):
                t = tgt[j]
                mv = maxvel[j]
                if mv is not None and not self.no_clamp:
                    m = mv * nef
                    t = max(prev[j] - m, min(t, prev[j] + m))
                prev[j] = t
                self._dispatch(j, t * self.mult, t_ms)
        return list(self.cur)


def mixer(cfg, marks, mark_times_ms, fps, n_frames, no_clamp=False, unclamp=(), couple=False,
          knee=0.0, times_ms=None, targets=None):
    """The whole clip through `Mixer`: every mark pushed, then one tick per output frame at
    i / fps. `times_ms` replaces the output grid with real tick times (the allowance then
    follows each tick's own interval) and `targets` gives the clamp's input per tick directly
    (a captured BSMixer.update input) instead of deriving it from the marks. Both exist only
    to check this against a live capture; a render passes neither."""
    period = (float(np.median(np.diff(mark_times_ms))) if len(mark_times_ms) > 1
              else 1000.0 / 25)
    mx = Mixer(cfg, fps, period, no_clamp=no_clamp, unclamp=unclamp, couple=couple, knee=knee)
    for t, row in zip(mark_times_ms, marks):
        mx.push(t, row)
    step_ms = 1000.0 / fps
    if times_ms is not None:
        n_frames = len(times_ms)
    out = np.zeros((n_frames, len(mx.names)), np.float32)
    for i in range(n_frames):
        t_ms, nef = i * step_ms, None
        if times_ms is not None:
            t_ms = times_ms[i]
            nef = 1.0 if i == 0 else (times_ms[i] - times_ms[i - 1]) / ENGINE_FRAME_MS
        out[i] = mx.tick(t_ms, nef=nef, target=None if targets is None else targets[i])
    return out
