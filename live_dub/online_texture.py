"""Online texture (--online-texture, live dubbing): the presenter's skin texture built from the
video while it plays, frame by frame, from that frame and the ones before it only, on the GPU
(docs/live-dubbing.md).

State per texel of a 512 x 512 texture over the face and lip patch:
  mean   de-lit colour (linear BGR) = video sample / exp(this frame's online light gain), a
         running mean over frames of equal quality
  bc     the head-pose cost of the frame(s) it came from: 2 |pitch| + |yaw| (degrees)
  br     their |roll| (tie-break only)
  lock   settled: written by a near-frontal pose and averaged over >= 8 frames; fixed from then
Per frame with her face found and her mouth closed (the very first such frame is taken as
closed), a texel the frame sees well (facing the camera, away from the mouth and eye openings)
is replaced when the frame's pose is clearly better, averaged when it is equally good (or both
are near-frontal), kept otherwise; a sample far from the texel's colour once it has one
(a microphone, a hand, a bad pose) is ignored.
The texture built from the state: written texels; texels never seen take their mirror texel
(the UV layout is left-right symmetric) with a smooth colour correction measured where both
sides are written; remaining holes a normalised blur, then the fill texture, colour-matched.
The online light fit then uses this texture, so the two stay in one frame.

Ported from the live-dubbing prototype (online_texture.py)."""
import numpy as np


import cv2
import torch
import torch.nn.functional as Fn

from .online_light import LIPS, SKIN, load_morph, load_prims


def head_angles(R, t):
    """(pitch, yaw, roll) in degrees of the mesh (forward +z, up +y) relative to looking straight at the camera from
    where the face is (so an off-centre face looking at the lens is frontal). R, t: OpenCV camera-from-mesh."""
    R = np.asarray(R, float); c = np.asarray(t, float).ravel(); ez = -c / np.linalg.norm(c)
    ex = np.cross([0., -1., 0.], ez); ex /= np.linalg.norm(ex); ey = np.cross(ez, ex)
    f, u = R[:, 2], R[:, 1]
    yaw = np.degrees(np.arctan2(f @ ex, f @ ez)); pitch = np.degrees(np.arctan2(f @ ey, np.hypot(f @ ex, f @ ez)))
    roll = np.degrees(np.arctan2(u @ ex, u @ ey))
    return pitch, yaw, roll


class OnlineTexture:
    def __init__(self, gltf, fill, mask, K, St=512, pw=2.0, tol=1.5, rtol=2.0, settle=8.0, n_settle=8, n_avg=16,
                 min_facing=0.5, jaw_max=0.06, jump=0.6, dev="cuda"):
        """fill: the texture for texels never seen (BGR uint8, the bundle's own face texture); mask: the face mask
        laid out like it (uint8, or None)."""
        self.dev, self.St, self.K = dev, St, torch.as_tensor(K, dtype=torch.float32, device=dev)
        self.pw, self.tol, self.rtol, self.settle, self.n_settle, self.n_avg = pw, tol, rtol, settle, n_settle, n_avg
        self.min_facing, self.jaw_max, self.jump = min_facing, jaw_max, jump
        prims = [load_prims(gltf, m) for m in (SKIN, LIPS)]; D = [load_morph(gltf, m, "jawOpen") for m in (SKIN, LIPS)]
        off = np.cumsum([0] + [len(p[0]) for p in prims])
        V = np.concatenate([p[0] for p in prims]); UV = np.concatenate([p[2] for p in prims])
        F = np.concatenate([p[1] + off[i] for i, p in enumerate(prims)])
        # texel i <-> u = i / (St - 1) (the renderer's grid_sample align_corners=True convention)
        tid = np.full((St, St), -1, np.int32); P = UV * (St - 1)
        for i, f in enumerate(F): cv2.fillConvexPoly(tid, np.round(P[f] * 16).astype(np.int32), int(i), shift=4)
        ys, xs = np.nonzero(tid >= 0); t = tid[ys, xs]; q = np.stack([xs, ys], 1).astype(np.float64)
        a, b, c = P[F[t, 0]], P[F[t, 1]], P[F[t, 2]]
        den = (b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0]
        l1 = ((q - a)[:, 0] * (c - a)[:, 1] - (q - a)[:, 1] * (c - a)[:, 0]) / den
        l2 = ((b - a)[:, 0] * (q - a)[:, 1] - (b - a)[:, 1] * (q - a)[:, 0]) / den
        bary = np.clip(np.stack([1 - l1 - l2, l1, l2], 1), 0, 1); bary /= bary.sum(1, keepdims=True)
        # texels near an open mesh boundary (mouth opening, eye holes, outline) in UV: mixed pixels, never sampled
        E = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1)
        ue, cnt_e = np.unique(E, axis=0, return_counts=True); bnd = ue[cnt_e == 1]
        bimg = np.zeros((St, St), np.uint8)
        for e in bnd: cv2.line(bimg, tuple(np.round(P[e[0]]).astype(int)), tuple(np.round(P[e[1]]).astype(int)), 255, 1)
        near = cv2.dilate(bimg, np.ones((5, 5), np.uint8))[ys, xs] > 0
        g = lambda x, dt=torch.float32: torch.as_tensor(np.ascontiguousarray(x), dtype=dt, device=dev)
        self.V, self.D, self.F = g(V), g(np.concatenate(D)), g(F, torch.long)
        self.st, self.bary, self.gidx, self.near = g(t, torch.long), g(bary), g(ys * St + xs, torch.long), g(near, torch.bool)
        self.uv = g(np.stack([xs, ys], 1) / (St - 1))
        self.cov = torch.zeros(St * St, dtype=torch.bool, device=dev); self.cov[self.gidx] = True
        m8 = np.full((St, St), 255, np.uint8) if mask is None else mask
        MK = cv2.resize(m8, (St, St), interpolation=cv2.INTER_AREA)[ys, xs] > 127
        self.inmask = g(MK, torch.bool)                                                  # texels the avatar's skin shows
        TEX = cv2.resize(fill, (St, St), interpolation=cv2.INTER_AREA)
        lin = np.where(TEX / 255. <= 0.04045, TEX / 255. / 12.92, ((TEX / 255. + 0.055) / 1.055) ** 2.4).astype(np.float32)
        self.FILL = g(lin).permute(2, 0, 1)                                              # (3,St,St) linear
        self.tex = self.FILL.clone()                                                     # current texture (3,St,St)
        n = len(t); self.mean = torch.zeros(n, 3, device=dev); self.cnt = torch.zeros(n, device=dev)
        self.bc = torch.full((n,), 1e9, device=dev); self.br = torch.full((n,), 1e9, device=dev)
        self.lock = torch.zeros(n, dtype=torch.bool, device=dev)
        self.first = True; self.n_upd = 0; self.n_frames = 0; self.settled = False
        k = lambda s: torch.as_tensor(cv2.getGaussianKernel(int(6 * s) | 1, s).ravel().astype(np.float32), device=dev)
        self.k2, self.k3, self.k15 = k(2.0), k(3.0), k(1.5)                             # k3, k15: on the 4x-reduced grid

    # ---- state save / load (the same host across clips of one continuous video)
    def state(self):
        return dict(mean=self.mean, cnt=self.cnt, bc=self.bc, br=self.br, lock=self.lock, first=self.first,
                    n_upd=self.n_upd, n_frames=self.n_frames, settled=self.settled)

    def load(self, s):
        for k_ in ("mean", "cnt", "bc", "br", "lock"): setattr(self, k_, s[k_].to(self.dev))
        self.first, self.n_upd, self.n_frames, self.settled = s["first"], s["n_upd"], s["n_frames"], s["settled"]
        self.build()

    def blur(self, x, k):
        c = x.shape[0]; r = len(k) // 2; x = x[None]
        x = Fn.conv2d(Fn.pad(x, (r, r, 0, 0), mode="replicate"), k.view(1, 1, 1, -1).expand(c, 1, 1, len(k)), groups=c)
        x = Fn.conv2d(Fn.pad(x, (0, 0, r, r), mode="replicate"), k.view(1, 1, -1, 1).expand(c, 1, len(k), 1), groups=c)
        return x[0]

    @torch.no_grad()
    def step(self, frame_u8, R, t, jaw, g, off=(0, 0), Rg=None, tg_=None):
        """One gated frame (caller checks face + presence). frame_u8: (h,w,3) uint8 BGR crop at off; R, t numpy;
        g: (RG,RG,3) log light map of this frame. Returns True if the texture changed."""
        if self.settled: return False
        self.n_frames += 1
        if not self.first and jaw >= self.jaw_max: return False
        pitch, yaw, roll = head_angles(R, t); c = self.pw * abs(pitch) + abs(yaw); r = abs(roll)
        if Rg is None:                                  # pageable upload = a stream sync; the real-time loop passes pinned copies
            Rg = torch.as_tensor(R, dtype=torch.float32, device=self.dev); tg_ = torch.as_tensor(np.ravel(t), dtype=torch.float32, device=self.dev)
        v = self.V + (0.0 if self.first else float(jaw)) * self.D; pc = v @ Rg.T + tg_
        p = pc[:, :2] / pc[:, 2:] * self.K[[0, 1], [0, 1]] + self.K[:2, 2]
        F = self.F; A, B, C = pc[F[:, 0]], pc[F[:, 1]], pc[F[:, 2]]
        nrm = torch.cross(B - A, C - A, dim=1); nrm = nrm / nrm.norm(dim=1, keepdim=True).clamp_min(1e-12)
        ctr = (A + B + C) / 3; ctr = ctr / ctr.norm(dim=1, keepdim=True)
        pa, pb, pcn = p[F[:, 0]], p[F[:, 1]], p[F[:, 2]]
        sa = ((pb - pa)[:, 0] * (pcn - pa)[:, 1] - (pb - pa)[:, 1] * (pcn - pa)[:, 0])
        facing = (nrm * ctr).sum(1).abs() * (sa < 0)                                    # front faces only (common.raster)
        st = self.st; xs = (self.bary[:, :, None] * torch.stack([pa[st], pb[st], pcn[st]], 1)).sum(1)
        H, W = frame_u8.shape[:2]; lut = getattr(self, "lut", None)
        if lut is None:
            self.lut = lut = torch.as_tensor(np.where(np.arange(256) / 255. <= 0.04045, np.arange(256) / 255. / 12.92,
                                                      ((np.arange(256) / 255. + 0.055) / 1.055) ** 2.4), dtype=torch.float32, device=self.dev)
        img = lut[frame_u8.long()].permute(2, 0, 1)[None]
        gx = (xs[:, 0] - off[0] + 0.5) / W * 2 - 1; gy = (xs[:, 1] - off[1] + 0.5) / H * 2 - 1
        Vs = Fn.grid_sample(img, torch.stack([gx, gy], 1)[None, None], align_corners=False)[0, :, 0].T
        G = g.reshape(g.shape[0], g.shape[1], 3).permute(2, 0, 1)[None]
        gs = Fn.grid_sample(G, (self.uv * 2 - 1)[None, None], align_corners=False, padding_mode="border")[0, :, 0].T
        s = Vs / torch.exp(gs)                                                          # de-lit sample
        fw = ((facing[st] - (self.min_facing - 0.15)) / 0.3).clamp(0, 1)               # soft facing weight
        ok = (fw > 0) & (gx.abs() < 1) & (gy.abs() < 1) & ~self.near & (Vs.min(1).values > 0.002) & ~self.lock
        has = self.cnt > 0
        jump = (torch.log(s.clamp_min(1e-4)) - torch.log(self.tex.reshape(3, -1).T[self.gidx].clamp_min(1e-4))).abs().max(1).values > self.jump
        ok = ok & ~(has & jump)
        front = (self.bc < self.settle) & bool(c < self.settle)                           # both near-frontal: average, settle
        better = ok & ~front & (facing[st] >= self.min_facing) & ((c < self.bc - self.tol) | (((c - self.bc).abs() <= self.tol) & (r < self.br - self.rtol)))
        equal = ok & ~better & (front | (((c - self.bc).abs() <= self.tol) & ((r - self.br).abs() <= self.rtol)))
        # feathered replace: the better region's edge (2 texels) and low-facing texels blend instead of a hard cut
        St = self.St; bi = torch.zeros(St * St, device=self.dev); bi[self.gidx] = better.float()
        al = ((self.blur(bi.reshape(1, St, St), self.k2).reshape(-1)[self.gidx] * 2).clamp(0, 1) * fw * ok)
        al = torch.where(self.cnt > 0, al, (al > 0).float())                           # unseen texel: take the sample
        self.mean = self.mean + al[:, None] * (s - self.mean)
        self.cnt = torch.where(better, torch.ones_like(self.cnt), torch.where((al > 0) & (self.cnt == 0), torch.ones_like(self.cnt), self.cnt))
        self.bc = torch.where(better, torch.full_like(self.bc, c), self.bc); self.br = torch.where(better, torch.full_like(self.br, r), self.br)
        n1 = (self.cnt + 1).clamp(max=self.n_avg)
        self.mean = torch.where(equal[:, None], self.mean + (s - self.mean) / n1[:, None], self.mean)
        self.cnt = torch.where(equal, self.cnt + 1, self.cnt)
        self.lock |= (self.bc < self.settle) & (self.cnt >= self.n_settle)
        self.first = False; self.n_upd += 1; self.last_pose = (pitch, yaw, roll)
        self.build()
        return True

    def build(self):
        St = self.St; N = St * St; w = self.cnt > 0
        O = torch.zeros(N, 3, device=self.dev); O[self.gidx] = self.mean; Wm = torch.zeros(N, device=self.dev); Wm[self.gidx] = w.float()
        O = O.T.reshape(3, St, St); Wm = Wm.reshape(1, St, St)
        Om, Wmm = O.flip(-1), Wm.flip(-1)
        both = Wm * Wmm; Lr = (torch.log(O.clamp_min(1e-4)) - torch.log(Om.clamp_min(1e-4))) * both
        dn = lambda x: Fn.avg_pool2d(x[None], 4)[0]; up = lambda x: Fn.interpolate(x[None], (St, St), mode="bilinear", align_corners=False)[0]
        bb = self.blur(dn(both), self.k3); Dx = up(self.blur(dn(Lr), self.k3) / bb.clamp_min(1e-3) * (bb > 1e-3))
        Mf = Om * torch.exp(Dx)                                                         # mirror, seam-matched
        aw = ((self.blur(Wm, self.k2) - 0.5) / 0.4).clamp(0, 1)                         # feather into own at the seam
        own_side = torch.where(Wmm > 0, aw * O + (1 - aw) * Mf, O)
        X = torch.where(Wm > 0, own_side, torch.where(Wmm > 0, Mf, torch.zeros_like(O)))
        have = ((Wm + Wmm) > 0).float()
        hb = up(self.blur(dn(have), self.k15)); Xb = up(self.blur(dn(X * have), self.k15)) / hb.clamp_min(1e-3)
        X = torch.where(have > 0, X, Xb); have2 = torch.maximum(have, (hb > 0.05).float())
        so, sf = (O * Wm).sum((1, 2)), (self.FILL * Wm).sum((1, 2))                    # fill texture colour-matched to her
        gain = torch.where(sf > 1e-3, so / sf.clamp_min(1e-3), torch.ones_like(sf))[:, None, None]
        fa = self.blur(have2, self.k2).clamp(0, 1)
        self.tex = torch.where(self.cov.reshape(1, St, St), fa * X + (1 - fa) * self.FILL * gain, self.FILL * gain)

    def coverage(self):
        """over the face-mask texels: fraction written (own), own-or-mirror, locked (host sync: call rarely).
        Sets self.settled once 95 % of the texels seen are locked (no more updates)."""
        St = self.St; w = torch.zeros(St * St, device=self.dev); w[self.gidx] = (self.cnt > 0).float()
        both = torch.maximum(w.reshape(St, St), w.reshape(St, St).flip(-1)).reshape(-1)[self.gidx]
        m = self.inmask; r = (float(w[self.gidx][m].mean()), float(both[m].mean()), float(self.lock[m].float().mean()))
        if r[2] >= 0.95 * r[0]: self.settled = True                                    # 95 % of the texels seen are locked
        return r
