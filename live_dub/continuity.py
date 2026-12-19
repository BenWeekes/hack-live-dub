"""Bounded translated-speech activity and fail-closed video continuity."""
from collections import deque
import numpy as np

RATE = 48000


class SpeechActivity:
    """Activity in committed translated PCM coordinates, independent of the microphone."""
    def __init__(self):
        self.intervals = deque(maxlen=2048)

    def append(self, pcm, start):
        samples = np.frombuffer(pcm, '<i2').astype(np.float32)
        for offset in range(0, len(samples), 480):
            block = samples[offset:offset+480]
            # Ignore digital silence/dither, retaining quiet synthesized speech.
            if len(block) and float(np.sqrt(np.mean(block*block))) > 12:
                lo, hi = start+offset, start+offset+len(block)
                if self.intervals and lo <= self.intervals[-1][1]:
                    lo = self.intervals.pop()[0]
                self.intervals.append((lo, hi))

    def active(self, sample):
        before, after = RATE*60//1000, RATE*140//1000
        while self.intervals and self.intervals[0][1]+after < sample:
            self.intervals.popleft()
        return any(lo-before <= sample <= hi+after for lo, hi in self.intervals)


class SilencePose:
    """Settle to a stable neutral pose; silence must not expose model idle drift."""
    def __init__(self):
        self.last = None
        self.quiet_since = None

    def apply(self, values, ms, active):
        values = np.asarray(values, np.float32)
        if active:
            self.last = values.copy()
            self.quiet_since = None
            return values
        if self.last is None:
            return np.zeros_like(values)
        if self.quiet_since is None:
            self.quiet_since = ms
        fraction = max(0., 1.-max(0., ms-self.quiet_since)/100.)
        return self.last*fraction


def minimum_mouth_width(samples):
    """Hysteresis: acquire at 30px; preserve a calibrated identity down to 24px."""
    return 24 if samples >= 8 else 30


class ClosedMouthVideo:
    """Only generated frames, a validated neutral snapshot, or blank can be published.

    A whole-frame neutral snapshot freezes honestly when tracking/rendering is uncertain;
    it is never overlaid at stale coordinates on a moving/new source face. The last
    closed whole frame remains visible through recalibration instead of flashing black.
    """
    def __init__(self, blank):
        self.blank = blank
        self.neutral = None
        self.last_neutral = None
        self.identity = None
        self.holding_since = None
        self.good_run = 0
        self.started = False
        self.reason = None
        self.held_neutral = None

    def update_neutral(self, frame, identity):
        if self.identity is not None and identity < self.identity:
            return  # An in-flight render may complete after an explicit clear.
        if identity != self.identity:
            self.held_neutral = self.held_neutral or self.neutral or self.last_neutral
            self.identity = identity
            self.neutral = None
            self.holding_since = None
            self.good_run = 0
            self.started = False
            self.reason = None
        if frame is not None:
            self.neutral = bytes(frame)
            self.last_neutral = self.neutral

    def choose(self, frame, state, ms, stalled=False):
        state = dict(state or {})
        same_identity = state.get('identity_revision', self.identity) == self.identity
        good = frame is not None and bool(state.get('mouth_replaced')) and same_identity and not stalled and not state.get('observation_held')
        reason = ('identity_changed' if not same_identity else 'source_video_stalled' if stalled
                  else state.get('reason') or 'render_deadline_missed')
        if good and self.neutral is not None:
            self.good_run += 1
            if self.holding_since is None or (self.good_run >= 3 and ms-self.holding_since >= 100):
                self.holding_since = None
                self.held_neutral = None
                self.started = True
                return frame, dict(state, mouth_hidden=True, neutral_hold=False)
        else:
            self.good_run = 0
            self.reason = reason
            if self.holding_since is None:
                self.holding_since = ms
                self.held_neutral = self.held_neutral or self.neutral or self.last_neutral
        snapshot = self.held_neutral or self.neutral or self.last_neutral
        if snapshot is not None:
            return snapshot, dict(state='degraded', reason='recalibrating' if self.neutral is None else self.reason or 'recovering_tracking',
                mouth_replaced=False, mouth_hidden=True, neutral_hold=True,
                samples=state.get('samples', 0), speech_active=state.get('speech_active'))
        return self.blank, dict(state='warming', reason=reason, mouth_replaced=False,
            mouth_hidden=True, neutral_hold=False, samples=state.get('samples', 0))
