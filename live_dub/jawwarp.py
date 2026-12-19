"""Jaw warp (--jaw-warp, live dubbing): her real jaw moved to where the avatar's is, by a 2D
warp of the video frame, so her real chin does not show below the avatar's
(docs/live-dubbing.md).

Her real face is the avatar's skin at rest plus gain x her jaw opening (from the live tracker)
x the skin's jawOpen target; the avatar's face is the same skin with this frame's weights, both
at this frame's pose. The per-vertex screen offset (her real point - the avatar's point) is
rasterised on the avatar's skin (visible surface, 1x), extended beyond the skin by a normalised
Gaussian blur on a 128 x 128 grid that fades to zero within about 3 % of the box, and the frame's
face box is backward-warped: out(x) = frame(x + d(x)). Her chin and jaw land where the avatar's
are and her neck is pulled up behind them; frames with her mouth shut are unchanged.

The rasteriser is two Triton kernels: one program per triangle writes (depth, triangle) keys
into an int64 z-buffer with atomic min; one lane per pixel resolves the winner's barycentrics.

Ported from the live-dubbing prototype (rt_raster.py, realtime_e2e.py GPURender.jaw_warp)."""
import numpy as np
import torch, triton
import triton.language as tl

BIG = torch.iinfo(torch.int64).max


@triton.jit(do_not_specialize=["w", "h"])          # crop size changes per frame: no recompile per divisibility class
def _raster(P, Z, F, zr, zbuf, w, h, BLOCK: tl.constexpr):
    t = tl.program_id(0)
    i0 = tl.load(F + 3 * t); i1 = tl.load(F + 3 * t + 1); i2 = tl.load(F + 3 * t + 2)
    ax = tl.load(P + 2 * i0); ay = tl.load(P + 2 * i0 + 1); bx = tl.load(P + 2 * i1); by = tl.load(P + 2 * i1 + 1)
    cx = tl.load(P + 2 * i2); cy = tl.load(P + 2 * i2 + 1)
    za = tl.load(Z + i0); zb = tl.load(Z + i1); zc = tl.load(Z + i2); zmin = tl.load(zr); zinv = tl.load(zr + 1)
    ar = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
    mnx = tl.maximum(tl.minimum(tl.minimum(ax, bx), cx), 0.0); mny = tl.maximum(tl.minimum(tl.minimum(ay, by), cy), 0.0)
    mxx = tl.minimum(tl.maximum(tl.maximum(ax, bx), cx), (w - 1) * 1.0); mxy = tl.minimum(tl.maximum(tl.maximum(ay, by), cy), (h - 1) * 1.0)
    x0 = mnx.to(tl.int32); x0 = x0 + (x0.to(tl.float32) < mnx).to(tl.int32)          # ceil (>= 0)
    y0 = mny.to(tl.int32); y0 = y0 + (y0.to(tl.float32) < mny).to(tl.int32)
    x1 = tl.where(mxx < 0, -1, mxx.to(tl.int32)); y1 = tl.where(mxy < 0, -1, mxy.to(tl.int32))   # floor
    nx = tl.maximum(x1 - x0 + 1, 0); ny = tl.maximum(y1 - y0 + 1, 0)
    n = tl.where(ar < 0, nx * ny, 0); nxs = tl.maximum(nx, 1)
    for s in range(0, n, BLOCK):
        o = s + tl.arange(0, BLOCK); m = o < n
        px = x0 + o % nxs; py = y0 + o // nxs; qx = px.to(tl.float32); qy = py.to(tl.float32)
        l0 = ((cx - bx) * (qy - by) - (cy - by) * (qx - bx)) / ar
        l1 = ((ax - cx) * (qy - cy) - (ay - cy) * (qx - cx)) / ar
        l2 = ((bx - ax) * (qy - ay) - (by - ay) * (qx - ax)) / ar
        ins = m & (l0 >= -1e-5) & (l1 >= -1e-5) & (l2 >= -1e-5)
        zz = l0 * za + l1 * zb + l2 * zc
        zq = tl.minimum(tl.maximum((zz - zmin) * zinv, 0.0), 1099511627775.0).to(tl.int64)
        key = (zq << 21) | t.to(tl.int64)
        tl.atomic_min(zbuf + py * w + px, key, mask=ins)


@triton.jit(do_not_specialize=["npix", "w"])
def _resolve(zbuf, P, F, UV, cov, uvo, npix, w, big, BLOCK: tl.constexpr):
    o = tl.program_id(0) * BLOCK + tl.arange(0, BLOCK); m = o < npix
    k = tl.load(zbuf + o, mask=m, other=big); c = m & (k != big)
    t = tl.where(c, (k & 2097151).to(tl.int32), 0)
    i0 = tl.load(F + 3 * t, mask=c, other=0); i1 = tl.load(F + 3 * t + 1, mask=c, other=0); i2 = tl.load(F + 3 * t + 2, mask=c, other=0)
    ax = tl.load(P + 2 * i0); ay = tl.load(P + 2 * i0 + 1); bx = tl.load(P + 2 * i1); by = tl.load(P + 2 * i1 + 1)
    cx = tl.load(P + 2 * i2); cy = tl.load(P + 2 * i2 + 1)
    ar = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax); ar = tl.where(c, ar, 1.0)
    qx = (o % w).to(tl.float32); qy = (o // w).to(tl.float32)
    l0 = ((cx - bx) * (qy - by) - (cy - by) * (qx - bx)) / ar
    l1 = ((ax - cx) * (qy - cy) - (ay - cy) * (qx - cx)) / ar
    l2 = ((bx - ax) * (qy - ay) - (by - ay) * (qx - ax)) / ar
    u = l0 * tl.load(UV + 2 * i0) + l1 * tl.load(UV + 2 * i1) + l2 * tl.load(UV + 2 * i2)
    v = l0 * tl.load(UV + 2 * i0 + 1) + l1 * tl.load(UV + 2 * i1 + 1) + l2 * tl.load(UV + 2 * i2 + 1)
    tl.store(cov + o, c.to(tl.int8), mask=m)
    tl.store(uvo + 2 * o, tl.where(c, u, 0.0), mask=m); tl.store(uvo + 2 * o + 1, tl.where(c, v, 0.0), mask=m)


def raster(P, Z, F32, UV, h, w):
    """P (V,2) float32 screen coords in the crop (pixel centres at integers), Z (V,) camera depth, F32 (Nf,3) int32,
    UV (V,2). Returns cov (h,w) bool, uv (h,w,2) in [0,1] (0 where uncovered). No host sync."""
    dev = P.device; P = P.contiguous(); Z = Z.contiguous()
    zr = torch.stack([Z.min(), 1.0 / (Z.max() - Z.min() + 1e-9) * (2 ** 40 - 1)])
    zbuf = torch.full((h * w,), BIG, dtype=torch.int64, device=dev)
    _raster[(F32.shape[0],)](P, Z, F32, zr, zbuf, w, h, BLOCK=64)
    cov = torch.empty(h * w, dtype=torch.int8, device=dev); uv = torch.empty(h * w, 2, dtype=torch.float32, device=dev)
    _resolve[(triton.cdiv(h * w, 1024),)](zbuf, P, F32, UV, cov, uv, h * w, w, BIG, BLOCK=1024)
    return cov.view(h, w).bool(), uv.view(h, w, 2)


class JawWarp:
    """`V_skin` (V, 3) the avatar's skin at rest, `JD` (V, 3) its jawOpen target, `F` (Nf, 3)
    its triangles, all in the renderer's skin order; `K` the camera; `gain`: her jaw opening is
    taken as gain x the tracker's estimate (the lip-gap estimate under-reads the drop)."""

    def __init__(self, V_skin, JD, F, K, gain=2.0, dev='cuda'):
        self.dev, self.gain = dev, gain
        g = lambda x, dt=torch.float32: torch.as_tensor(np.ascontiguousarray(x), dtype=dt, device=dev)
        self.V, self.JD, self.F32 = g(V_skin), g(JD), g(F, torch.int32)
        self.K = np.asarray(K, np.float64)
        w = torch.exp(-0.5 * (torch.arange(-12, 13, device=dev, dtype=torch.float32) / 4.0) ** 2)
        self.wg = w / w.sum()
        # compile the kernels now (~0.5 s): the first warp would otherwise stall a live stream
        P = torch.tensor([[1.0, 1.0], [6.0, 1.0], [1.0, 6.0]], device=dev)
        raster(P, torch.ones(3, device=dev), torch.tensor([[0, 2, 1]], dtype=torch.int32,
                                                          device=dev), P, 8, 8)
        torch.cuda.synchronize()

    def proj(self, v, R, t):
        f = torch.tensor([self.K[0, 0], self.K[1, 1]], dtype=torch.float32, device=self.dev)
        c = torch.tensor(self.K[:2, 2], dtype=torch.float32, device=self.dev)
        pc = v @ R.T + t
        return pc[:, :2] / pc[:, 2:] * f + c, pc[:, 2]

    def blur128(self, x):
        """(1, C, h, w): separable Gaussian (sigma 4) on a 128 x 128 grid, back at (h, w)."""
        F = torch.nn.functional
        h, w = x.shape[-2:]
        y = F.interpolate(x, (128, 128), mode='area')
        c = y.shape[1]
        y = F.conv2d(F.pad(y, (12, 12, 0, 0), mode='replicate'),
                     self.wg.view(1, 1, 1, -1).expand(c, 1, 1, 25), groups=c)
        y = F.conv2d(F.pad(y, (0, 0, 12, 12), mode='replicate'),
                     self.wg.view(1, 1, -1, 1).expand(c, 1, 25, 1), groups=c)
        return F.interpolate(y, (h, w), mode='bilinear', align_corners=False)

    @torch.no_grad()
    def __call__(self, frame, V_av, R, t, jaw, box):
        """frame: (H, W, 3) uint8 BGR numpy; V_av: (V, 3) the avatar's skin this frame (torch or
        numpy); R, t: the pose; jaw: her jaw opening; box: (x0, y0, x1, y1). Returns the box's
        warped pixels, (y1 - y0, x1 - x0, 3) uint8."""
        F = torch.nn.functional
        x0, y0, x1, y1 = box
        H, W = frame.shape[:2]
        h, w = y1 - y0, x1 - x0
        R = torch.as_tensor(np.asarray(R), dtype=torch.float32, device=self.dev)
        t = torch.as_tensor(np.asarray(t), dtype=torch.float32, device=self.dev)
        V_av = torch.as_tensor(np.asarray(V_av) if not torch.is_tensor(V_av) else V_av,
                               dtype=torch.float32, device=self.dev)
        o = torch.tensor([x0, y0], dtype=torch.float32, device=self.dev)
        Pa, za = self.proj(V_av, R, t)
        Pr, _ = self.proj(self.V + self.gain * float(jaw) * self.JD, R, t)
        cov, d = raster(Pa - o, za, self.F32, Pr - Pa, h, w)
        c = cov.float()[None, None]
        dd = d.permute(2, 0, 1)[None]
        b = self.blur128(torch.cat([dd * c, c], 1))
        bc = b[:, 2:]
        fill = b[:, :2] / bc.clamp_min(1e-4) * (bc * 2).clamp(0, 1)
        dd = torch.where(c > 0, dd, fill)[0]                  # (2, h, w) pixels
        M = 48
        X0, Y0 = max(x0 - M, 0), max(y0 - M, 0)
        X1, Y1 = min(x1 + M, W), min(y1 + M, H)
        src = torch.from_numpy(np.ascontiguousarray(frame[Y0:Y1, X0:X1])).to(self.dev)
        src = src.permute(2, 0, 1).float()[None]
        yy, xx = torch.meshgrid(torch.arange(y0, y1, device=self.dev, dtype=torch.float32),
                                torch.arange(x0, x1, device=self.dev, dtype=torch.float32),
                                indexing='ij')
        gx = (xx + dd[0] - X0) / max(X1 - X0 - 1, 1) * 2 - 1
        gy = (yy + dd[1] - Y0) / max(Y1 - Y0 - 1, 1) * 2 - 1
        out = F.grid_sample(src, torch.stack([gx, gy], -1)[None], mode='bilinear',
                            padding_mode='border', align_corners=True)[0]
        return out.round().clamp(0, 255).byte().permute(1, 2, 0).cpu().numpy()
