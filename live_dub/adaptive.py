"""Adaptive face colour (`Scenes.<s>.Face.AdaptiveColour`, --adaptive): a per-frame gain on
the face's emissive colour, fitted offline per clip, so the unlit skin follows the clip's
lighting, exposure and white balance.

Source: the client, engine/src/vba/adaptive-face.ts and three/include/
trl_adaptive_face_pars.glsl (#1050); format and model in the client's
engine/docs/design/vba/adaptive-colour.md. For a face fragment in frame i:

    g    = a + B . n_obj + mean(uv) + w0 basis0(uv) + w1 basis1(uv)       (per channel)
    B    = [x y z] coefficients x the rotation of trans[i] (scale removed)
    emissive *= exp(g)                         (after the wrinkle-map mix, linear colour)

`ac` (14 numbers per frame of the clip's tracking: a.rgb, x.rgb, y.rgb, z.rgb, w0, w1)
gives a, x, y, z, w; the four maps (mean, basis0, basis1, normals; raw float16, size^2 x 3,
row 0 = v 0) sit in the configured folder. A frame without `ac` gets the static `mean`
only; the switch eases over 0.2 s, as the client's does."""
import re
from pathlib import Path
from urllib.parse import unquote
from urllib.request import urlopen

import numpy as np

from .constants import V_T

AC_LEN = 14
EASE_S = 0.2                       # adaptive-face.ts EASE_S
MAPS = ('mean', 'basis0', 'basis1', 'normals')
NORMAL_MIN = 0.3                   # |grid normal| at or below this: outside the face


def resolve(A, cfg):
    """(folder or URL, where it came from), or (None, why it is off). --no-adaptive wins,
    then --adaptive, then (--client-equiv) the avatar config's Face.AdaptiveColour, an
    /assets/... path resolved in --assets-repo, as Face.Mask is."""
    if A.no_adaptive:
        return None, '--no-adaptive'
    if getattr(A, 'online_light', False):
        return None, '--online-light (fitted from each frame instead)'
    if A.adaptive:
        return A.adaptive, '--adaptive'
    ref = cfg.get('adaptiveColour')
    if not isinstance(ref, str) or not ref.strip():
        return None, None
    ref = ref.strip()
    if re.match(r'https?://', ref):
        return ref, f'Face.AdaptiveColour {ref}'
    path = Path(A.assets_repo) / unquote(ref).strip('/')
    if not path.is_dir():
        raise SystemExit(f'Face.AdaptiveColour {ref} is not in {A.assets_repo} (pass '
                         '--assets-repo, --adaptive DIR, or --no-adaptive)')
    return str(path), f'Face.AdaptiveColour {ref}'


def _read(src, name):
    if re.match(r'https?://', src):
        with urlopen(src.rstrip('/') + f'/{name}.f16.bin', timeout=30) as r:
            return r.read()
    path = Path(src) / f'{name}.f16.bin'
    if not path.is_file():
        raise SystemExit(f'adaptive colour: {path} not found')
    return path.read_bytes()


def load_maps(src):
    """The four maps as float32 (size, size, 3), RGB, row 0 = v 0. The size comes from the
    file size (bytes = size^2 x 3 x 2), and all four must match, as the client checks."""
    out, size = {}, None
    for name in MAPS:
        b = _read(src, name)
        n = len(b) // 6
        s = int(round(np.sqrt(n)))
        if len(b) % 6 or s * s != n:
            raise SystemExit(f'adaptive colour: {name}.f16.bin is {len(b)} bytes, not a '
                             'square size^2 x 3 float16 map')
        if size is not None and s != size:
            raise SystemExit(f'adaptive colour: {name}.f16.bin is {s}^2, the others {size}^2')
        size = s
        out[name] = np.frombuffer(b, '<f2').astype(np.float32).reshape(s, s, 3)
    return out, size


def light_normals(uv, nrm, grid):
    """adaptive-face.ts buildLightNormals: per vertex, a bilinear lookup in the normal grid
    at the vertex's glTF UV (texel centres at (i + 0.5) / size, clamped at the edges),
    normalised; the mesh NORMAL where the grid is (near) zero, i.e. outside the face. The
    bundle's UVs are used as they are: its face materials carry no KHR_texture_transform
    (checked in `check_no_texture_transform`)."""
    size = grid.shape[0]
    fx = uv[:, 0].astype(np.float64) * size - 0.5
    fy = uv[:, 1].astype(np.float64) * size - 0.5
    x0, y0 = np.floor(fx).astype(np.int64), np.floor(fy).astype(np.int64)
    ax, ay = (fx - x0)[:, None], (fy - y0)[:, None]
    cl = lambda a: np.clip(a, 0, size - 1)
    G = lambda x, y: grid[cl(y), cl(x)].astype(np.float64)
    n = ((1 - ay) * ((1 - ax) * G(x0, y0) + ax * G(x0 + 1, y0))
         + ay * ((1 - ax) * G(x0, y0 + 1) + ax * G(x0 + 1, y0 + 1)))
    ln = np.linalg.norm(n, axis=1)
    out = n.copy()
    outside = ln <= NORMAL_MIN
    if nrm is None:
        out[outside] = (0.0, 0.0, 1.0)
    else:
        out[outside] = nrm[outside]
    ln = np.linalg.norm(out, axis=1)
    ln[ln == 0] = 1.0
    return (out / ln[:, None]).astype(np.float32), int(outside.sum())


def check_no_texture_transform(gltf, mats):
    """The client samples the maps at the emissive map's transformed UV. This renderer reads
    UVs as they are, so a face material with KHR_texture_transform (the quantised runtime
    glTF) would sample the wrong place; stop instead."""
    import json
    g = json.load(open(gltf))
    for m in g.get('materials', []):
        if m.get('name') not in mats:
            continue
        for ref in (m.get('emissiveTexture'),
                    (m.get('pbrMetallicRoughness') or {}).get('baseColorTexture')):
            if ref and 'KHR_texture_transform' in (ref.get('extensions') or {}):
                raise SystemExit(f"adaptive colour: {gltf.name} material {m['name']} has "
                                 'KHR_texture_transform (a quantised runtime glTF?); use the '
                                 'unquantised bundle')


def tracking_ac(rows):
    """Per tracking entry: (ac (n, 14) float64, has (n,) bool, wrong-length count). An `ac`
    of the wrong length is treated as missing, as the client does."""
    n = len(rows)
    ac, has, bad = np.zeros((n, AC_LEN)), np.zeros(n, bool), 0
    for i, r in enumerate(rows):
        v = r.get('ac')
        if v is None:
            continue
        if len(v) != AC_LEN:
            bad += 1
            continue
        ac[i], has[i] = v, True
    return ac, has, bad


class Gain:
    """The per-frame uniforms, stepped once per rendered frame in order, with the client's
    ease: the weight moves towards 1 (frame has `ac`) or 0 by dt / 0.2 s, the first frame
    jumps (dt 0), and the last `ac` seen is kept while easing out. dt is the video's frame
    period (the client steps once per new video frame). Everything comes out in BGR, the
    renderer's channel order."""

    def __init__(self, ac=None, has=None, fps=30.0):
        self.ac, self.has = ac, has
        self.dt = 1.0 / float(fps)
        self.first, self.weight, self.seen, self.last = True, 0.0, False, np.zeros(AC_LEN)

    def step(self, index, R_cv):
        """(a (3,), B (3, 3), w (2,)) for tracking frame `index`; B maps the object-space
        normal to log gain. `R_cv` is the renderer's (OpenCV) rotation, V_T @ the tracking's."""
        on = self.has is not None and bool(self.has[index])
        return self.step_ac(self.ac[index] if on else None, R_cv)

    def step_ac(self, ac, R_cv):
        """The same for a frame whose `ac` row is given (None: the frame has none), as a
        stream's pose carries it."""
        dt = 0.0 if self.first else self.dt
        self.first = False
        on = ac is not None
        if on:
            self.last, self.seen = ac, True
        target = 1.0 if on else 0.0
        step = dt / EASE_S
        self.weight = (min(target, self.weight + step) if target > self.weight
                       else max(target, self.weight - step))
        if on and dt == 0.0:
            self.weight = 1.0
        if not self.seen or self.weight == 0.0:
            return np.zeros(3), np.zeros((3, 3)), np.zeros(2)
        k, A = self.weight, self.last
        M = V_T[:3, :3] @ np.asarray(R_cv, np.float64)      # the tracking's own rotation
        s = k / np.linalg.norm(M[0])
        coeff = np.stack([A[3:6], A[6:9], A[9:12]])           # rows x, y, z; columns RGB
        B = s * (coeff.T @ M)                                  # B[c][j] = sum_k coeff_k[c] M[k][j]
        return k * A[0:3][::-1], B[::-1], k * A[12:14]         # RGB rows -> BGR


def load(A, cfg, vid):
    """Everything the renderer needs, or None when off: the maps, where they came from,
    and the per-frame `ac` of the tracking (--video)."""
    src, how = resolve(A, cfg)
    if src is None:
        return None
    maps, size = load_maps(src)
    ac = has = None
    bad = 0
    if vid:
        ac, has, bad = vid['ac'], vid['ac_has'], vid['ac_bad']
    return dict(src=src, how=how, maps=maps, size=size, ac=ac, has=has, bad=bad,
                fps=float(vid['fps']) if vid else 30.0)
