"""Online face colour (--online-light, live dubbing): a per-frame log-gain map for the face,
fitted from the video frame being drawn and nothing later, so it works on footage nobody has
prepared (docs/live-dubbing.md).

Per frame, from that frame only:

    per UV cell c:  y_c = log( sum_s a_s V(x_s) / sum_s a_s T(u_s) )     (linear light, per channel)
                    g   = argmin  sum_c w_c (g_c - y_c)^2 + lam |grad g|^2  (screened Poisson, dense Cholesky)
                    w_c = min(pixels_c / 12, 1) * [cell under the mask or the lips]
                          * (1 + ring_w [mask fade ring]) * (mouth cells fade with her jaw)

then a second pass without the samples far from the first solution (hair, specks, the mouth
showing through the lip rim). The face colour is drawn as texture x exp(g(uv)) in linear light.
UV samples: each of S x S UV points gets its triangle and barycentrics once; per frame they are
projected through the pose and read from the frame (bilinear). Back-facing and grazing
triangles, and samples within `edge_px` of a visible mesh boundary (eyes, mouth, outline), are
dropped. A slow under-lip correction (`C`, >= 0, in a band under the lower lip, learned on
frames with the mouth closed) lifts the texture's baked shadow there; the fit uses the corrected
texture. All per-frame maths is torch on the GPU, float32.

Ported from the live-dubbing prototype's online_light_gpu.py, itself built on the offline
fit's estimate (face_lighting_fix fit_gain_maps.py, stage 1)."""
import json
from pathlib import Path

import numpy as np

SKIN, LIPS = 'Std_Skin_Head', 'OpaqueMat'


def _gltf(path):
    path = Path(path)
    g = json.load(open(path))
    return g, open(path.parent / g['buffers'][0]['uri'], 'rb').read()


def _acc(g, b, idx, n):
    a = g['accessors'][idx]
    bv = g['bufferViews'][a['bufferView']]
    off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    st = bv.get('byteStride', n * 4)
    raw = np.frombuffer(b, np.uint8, count=a['count'] * st, offset=off).reshape(a['count'], st)
    return raw[:, :n * 4].copy().view('<f4').reshape(a['count'], n).astype(np.float64)


def load_prims(gltf, material):
    """Every primitive using `material`, in file order: vertices (V, 3), faces (F, 3), UVs
    (V, 2), object space, as the glTF stores them."""
    g, b = _gltf(gltf)
    V, F, UV, off = [], [], [], 0
    for mesh in g['meshes']:
        for p in mesh['primitives']:
            if g['materials'][p['material']]['name'] != material:
                continue
            v = _acc(g, b, p['attributes']['POSITION'], 3)
            uv = _acc(g, b, p['attributes']['TEXCOORD_0'], 2)
            ia = g['accessors'][p['indices']]
            ib = g['bufferViews'][ia['bufferView']]
            dt = '<u2' if ia['componentType'] == 5123 else '<u4'
            f = np.frombuffer(b, dt, ia['count'],
                              ib.get('byteOffset', 0) + ia.get('byteOffset', 0))
            V.append(v); F.append(f.reshape(-1, 3).astype(np.int64) + off); UV.append(uv)
            off += len(v)
    if not V:
        raise SystemExit(f'--online-light: no primitive with material {material} in {gltf}')
    return np.concatenate(V), np.concatenate(F), np.concatenate(UV)


def load_morph(gltf, material, name):
    """Morph target `name` (POSITION deltas) of every primitive using `material`, in
    load_prims' order; zeros where a primitive lacks it."""
    g, b = _gltf(gltf)
    out = []
    for mesh in g['meshes']:
        names = mesh.get('extras', {}).get('targetNames', [])
        for p in mesh['primitives']:
            if g['materials'][p['material']]['name'] != material:
                continue
            nv = g['accessors'][p['attributes']['POSITION']]['count']
            if name not in names:
                out.append(np.zeros((nv, 3)))
                continue
            out.append(_acc(g, b, p['targets'][names.index(name)]['POSITION'], 3))
    return np.concatenate(out)


def _uv_cover(prim, RG):
    import cv2
    m = np.zeros((RG, RG), np.uint8)
    for tri in prim[1]:
        cv2.fillConvexPoly(m, np.round(prim[2][tri] * (RG - 1)).astype(np.int32), 1)
    return m


def _srgb_to_linear(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


class OnlineLight:
    """The fit. `texture` is the face texture as the renderer draws it (BGR uint8), `mask` the
    face mask laid out like it (uint8, or None: the whole face), `K` the camera."""

    def __init__(self, gltf, texture, mask, K, RG=32, S=256, lam=None, ring_w=6.0,
                 reject=0.35, dark=0.25, jaw_gate=0.15, mu=0.02, edge_px=2.0, dev='cuda'):
        import cv2
        import torch
        from scipy.spatial import cKDTree
        self.torch = torch
        self.dev, self.RG, self.reject, self.dark = dev, RG, reject, dark
        self.jaw_gate, self.mu, self.edge_px = jaw_gate, mu, edge_px
        lam = 0.25 * (RG / 32) ** 2 if lam is None else lam
        prims = [load_prims(gltf, m) for m in (SKIN, LIPS)]
        D = [load_morph(gltf, m, 'jawOpen') for m in (SKIN, LIPS)]
        off = np.cumsum([0] + [len(p[0]) for p in prims])
        V = np.concatenate([p[0] for p in prims])
        UV = np.concatenate([p[2] for p in prims])
        F = np.concatenate([p[1] + off[i] for i, p in enumerate(prims)])
        # UV raster table, once: the triangle and barycentrics of every UV sample
        tid = np.full((S, S), -1, np.int32)
        P = UV * S - 0.5
        for i, f in enumerate(F):
            cv2.fillConvexPoly(tid, np.round(P[f] * 16).astype(np.int32), int(i), shift=4)
        ys, xs = np.nonzero(tid >= 0)
        t = tid[ys, xs]
        q = np.stack([xs, ys], 1).astype(np.float64)
        a, b, c = P[F[t, 0]], P[F[t, 1]], P[F[t, 2]]
        den = (b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0]
        l1 = ((q - a)[:, 0] * (c - a)[:, 1] - (q - a)[:, 1] * (c - a)[:, 0]) / den
        l2 = ((b - a)[:, 0] * (q - a)[:, 1] - (b - a)[:, 1] * (q - a)[:, 0]) / den
        bary = np.clip(np.stack([1 - l1 - l2, l1, l2], 1), 0, 1)
        bary /= bary.sum(1, keepdims=True)
        uv = (q + 0.5) / S
        th, tw = texture.shape[:2]
        tl = _srgb_to_linear(texture / 255.).astype(np.float32)
        nb = -(-len(uv) // 1024) * 1024
        pad = lambda z: np.pad(z, (0, nb - len(z))).reshape(-1, 1024).astype(np.float32)
        Ts = cv2.remap(tl, pad(uv[:, 0] * (tw - 1)), pad(uv[:, 1] * (th - 1)),
                       cv2.INTER_LINEAR).reshape(-1, 3)[:len(uv)]
        cell = (np.clip((uv[:, 1] * RG).astype(int), 0, RG - 1) * RG
                + np.clip((uv[:, 0] * RG).astype(int), 0, RG - 1))
        m8 = np.full((th, tw), 255, np.uint8) if mask is None else mask
        AG = cv2.resize(cv2.resize(m8, (tw, th), interpolation=cv2.INTER_AREA).astype(np.float32)
                        / 255, (RG, RG), interpolation=cv2.INTER_AREA)
        REL = ((AG > 0.01) | (_uv_cover(prims[1], RG) > 0)).ravel()
        RING = ((AG > 0.03) & (AG < 0.9)).ravel()
        idx = np.arange(RG * RG).reshape(RG, RG)
        e = np.concatenate([np.stack([x.ravel(), y.ravel()], 1)
                            for x, y in [(idx[:, :-1], idx[:, 1:]), (idx[:-1], idx[1:])]])
        Lap = np.zeros((RG * RG, RG * RG), np.float32)
        np.add.at(Lap, (e[:, 0], e[:, 0]), 1); np.add.at(Lap, (e[:, 1], e[:, 1]), 1)
        np.add.at(Lap, (e[:, 0], e[:, 1]), -1); np.add.at(Lap, (e[:, 1], e[:, 0]), -1)
        g = lambda x, dt=torch.float32: torch.as_tensor(np.ascontiguousarray(x), dtype=dt,
                                                        device=dev)
        self.V, self.D, self.F = g(V), g(np.concatenate(D)), g(F, torch.long)
        self.st, self.bary, self.Ts = g(t, torch.long), g(bary), g(Ts)
        self.cell = g(cell, torch.long)
        tri_uv = np.abs(((UV[F[:, 1]] - UV[F[:, 0]])[:, 0] * (UV[F[:, 2]] - UV[F[:, 0]])[:, 1]
                         - (UV[F[:, 1]] - UV[F[:, 0]])[:, 1] * (UV[F[:, 2]] - UV[F[:, 0]])[:, 0])
                        / 2) + 1e-12
        self.tri_uv_area = g(tri_uv)
        self.samp_uv = g(np.full(len(t), 1.0 / S ** 2))
        self.wmask = g(REL * (1 + ring_w * RING))
        self.lamL = g(lam * Lap)
        self.K = g(K)
        self.eye = 1e-6 * torch.eye(RG * RG, device=dev)
        lv = np.arange(256) / 255.
        self.lut = g(_srgb_to_linear(lv))
        # mesh boundary edges (one adjacent triangle): a sample within edge_px of one, on
        # screen, mixes with what is behind it, so it is dropped
        E = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1)
        tri_of = np.tile(np.arange(len(F)), 3)
        _, inv, cnt_e = np.unique(E, axis=0, return_inverse=True, return_counts=True)
        bnd = np.nonzero(cnt_e[inv.ravel()] == 1)[0]
        eb = E[bnd]
        mid = (UV[eb[:, 0]] + UV[eb[:, 1]]) / 2
        dd, nn = cKDTree(mid).query(uv, k=6)
        cand = np.nonzero(dd[:, 0] < 0.06)[0]
        self.bE, self.bT = g(eb, torch.long), g(tri_of[bnd], torch.long)
        self.cand, self.cand_e = g(cand, torch.long), g(nn[cand], torch.long)
        # mouth cells (the lip patch, dilated by one cell): their data weight fades with her
        # jaw opening, and they hold their last value through a weak temporal prior
        lipc = cv2.dilate((_uv_cover(prims[1], RG) > 0).astype(np.uint8),
                          np.ones((3, 3), np.uint8)).ravel() > 0
        self.mouth = g(lipc.astype(np.float32))
        self.n = RG * RG
        self.prev = None
        # under-lip correction C (S x S, log, >= 0) in a band under the lower lip
        lu = prims[1][2]
        ux0, uy0 = lu.min(0); ux1, uy1 = lu.max(0); um = (uy0 + uy1) / 2
        gy, gx = (np.mgrid[0:S, 0:S] + 0.5) / S
        band = ((gx > ux0 - 0.01) & (gx < ux1 + 0.01) & (gy > um)
                & (gy < uy1 + 0.035)).astype(np.float32)
        band = cv2.GaussianBlur(band, (0, 0), 2.0)
        self.S = S
        self.gidx = g(ys * S + xs, torch.long)
        self.uvs = g(uv)
        self.band = g(band.ravel())
        self.band_s = self.band[self.gidx]
        self.Craw = torch.zeros(S * S, 3, device=dev)
        self.Cimg = torch.zeros(1, 3, S, S, device=dev)
        self.Cs = torch.zeros(len(t), 3, device=dev)
        self.c_rate, self.c_cap, self.c_jaw = 0.03, 0.7, 0.06
        self.n_fine = 0
        k1 = cv2.getGaussianKernel(7, 1.5).astype(np.float32)
        self.blurk = g(np.tile((k1 @ k1.T)[None, None], (3, 1, 1, 1)))

    def _learn_fine(self, g, Vs, keep):
        torch, S = self.torch, self.S
        F = torch.nn.functional
        self.n_fine += 1
        G = g.reshape(self.RG, self.RG, 3).permute(2, 0, 1)[None]
        gs = F.grid_sample(G, (self.uvs * 2 - 1)[None, None], align_corners=False,
                           padding_mode='border')[0, :, 0].T
        r = (torch.log(Vs.clamp_min(1e-5)) - torch.log((self.Ts * torch.exp(self.Cs))
                                                       .clamp_min(1e-5)) - gs)
        ok = (keep & (self.band_s > 0.02)).float()
        sm = torch.zeros(S * S, 3, device=self.dev).index_add_(0, self.gidx,
                                                               r.clamp(-1, 1) * ok[:, None])
        ct = torch.zeros(S * S, device=self.dev).index_add_(0, self.gidx, ok)
        self.Craw += self.c_rate * torch.where(ct[:, None] > 0, sm / ct.clamp_min(1)[:, None],
                                               torch.zeros_like(sm))
        self.Craw.clamp_(0, self.c_cap)
        C = (self.Craw * self.band[:, None]).T.reshape(1, 3, S, S)
        self.Cimg = F.conv2d(F.pad(C, (3, 3, 3, 3), mode='replicate'), self.blurk, groups=3)
        self.Cs = self.Cimg[0].reshape(3, -1).T[self.gidx]

    def _solve(self, vs, ts, cnt, gate):
        torch = self.torch
        y = torch.log(vs.clamp_min(1e-5)) - torch.log(ts.clamp_min(1e-5))
        w = (cnt / 12.0).clamp(max=1.0) * self.wmask * (1 - self.mouth * (1 - gate))
        mu = self.mu if self.prev is not None else 0.0
        A = torch.diag(w + mu) + self.lamL + self.eye
        rhs = (w[:, None] * torch.where(cnt[:, None] > 0, y, torch.zeros_like(y))
               + (mu * self.prev if mu else 0))
        return torch.cholesky_solve(rhs, torch.linalg.cholesky_ex(A).L)

    def step(self, frame_u8, R, t, jaw=0.0, off=(0, 0), learn=True):
        """frame_u8: (H, W, 3) uint8 BGR (numpy, or a tensor on the GPU), the frame or a crop of
        it at `off` = (x0, y0) holding the whole face; R (3, 3), t (3,): OpenCV camera-from-mesh;
        jaw: her jawOpen. Returns the log gain (RG, RG, 3), BGR, rows = v."""
        torch = self.torch
        with torch.no_grad():
            fr = (frame_u8 if torch.is_tensor(frame_u8)
                  else torch.from_numpy(np.ascontiguousarray(frame_u8)).to(self.dev))
            H, W = fr.shape[:2]
            v = self.V + float(jaw) * self.D
            R = torch.as_tensor(np.asarray(R), dtype=torch.float32, device=self.dev)
            t = torch.as_tensor(np.asarray(t), dtype=torch.float32, device=self.dev)
            pc = v @ R.T + t
            p = pc[:, :2] / pc[:, 2:] * self.K[[0, 1], [0, 1]] + self.K[:2, 2]
            pa, pb, pcn = p[self.F[:, 0]], p[self.F[:, 1]], p[self.F[:, 2]]
            sa = ((pb - pa)[:, 0] * (pcn - pa)[:, 1] - (pb - pa)[:, 1] * (pcn - pa)[:, 0]) / 2
            ratio = (-sa) / self.tri_uv_area                  # > 0: front-facing
            nan = torch.full_like(ratio, float('nan'))
            med = torch.where(ratio > 0, ratio, nan).nanmedian()
            good_tri = ratio > 0.25 * med                     # drops back-facing and grazing
            st = self.st
            xs = (self.bary[:, :, None] * torch.stack([pa[st], pb[st], pcn[st]], 1)).sum(1)
            a_s = ratio[st].clamp_min(0) * self.samp_uv       # screen pixels per sample
            img = self.lut[fr.long()].permute(2, 0, 1)[None]
            gx = (xs[:, 0] - off[0] + 0.5) / W * 2 - 1
            gy = (xs[:, 1] - off[1] + 0.5) / H * 2 - 1
            Vs = torch.nn.functional.grid_sample(img, torch.stack([gx, gy], 1)[None, None],
                                                 align_corners=False)[0, :, 0].T
            inside = (gx.abs() < 1) & (gy.abs() < 1)
            keep = (good_tri[st] & inside & (Vs.min(1).values > 0.004)
                    & (self.Ts.min(1).values > 0.004))
            e0, e1 = p[self.bE[self.cand_e, 0]], p[self.bE[self.cand_e, 1]]
            q = xs[self.cand][:, None]
            d = e1 - e0
            tt = (((q - e0) * d).sum(-1) / (d * d).sum(-1).clamp_min(1e-9)).clamp(0, 1)
            dist = (q - (e0 + tt[..., None] * d)).norm(dim=-1)
            near = ((dist < self.edge_px) & good_tri[self.bT[self.cand_e]]).any(1)
            keep[self.cand] = keep[self.cand] & ~near
            resid_ok = torch.ones_like(keep)
            Ts = self.Ts * torch.exp(self.Cs)
            gate = max(0.0, 1.0 - float(jaw) / self.jaw_gate)
            for it in range(2):
                k = keep & resid_ok
                wa = a_s * k
                cnt = torch.zeros(self.n, device=self.dev).index_add_(0, self.cell, wa)
                vs = torch.zeros(self.n, 3, device=self.dev).index_add_(0, self.cell,
                                                                        Vs * wa[:, None])
                ts = torch.zeros(self.n, 3, device=self.dev).index_add_(0, self.cell,
                                                                        Ts * wa[:, None])
                g = self._solve(vs, ts, cnt, gate)
                if it == 0:                                   # drop samples far from pass 1
                    rs = (torch.log(Vs.clamp_min(1e-5)) - torch.log(Ts.clamp_min(1e-5))
                          - g[self.cell])
                    r = rs.abs().max(1).values
                    rk = torch.where(keep, r, torch.full_like(r, float('nan')))
                    m_ = rk.nanmedian()
                    mad = (rk - m_).abs().nanmedian() * 1.4826
                    resid_ok = r < torch.clamp(m_ + 3 * mad, min=self.reject)
                    # much darker than the pass-1 light: the mouth or a shadow through the rim
                    resid_ok &= rs.mean(1) > -self.dark
            self.prev = g
            if learn and float(jaw) < self.c_jaw:
                self._learn_fine(g, Vs, keep)
            return g.reshape(self.RG, self.RG, 3)

    def correction(self):
        """The under-lip correction as (S, S, 3) float32, BGR, rows = v."""
        return self.Cimg[0].permute(1, 2, 0).cpu().numpy()
