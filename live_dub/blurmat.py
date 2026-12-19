"""BlurMat (the mouth's transmission layer): its geometry, material and the client's
per-device calibration (vba/viewport.ts updateTransmissionCalibration). The drawing is in
the renderer and shaders.py."""
import math

import numpy as np

from .client_equiv import BLUR_REFERENCE
from .constants import BLUR_MAT
from .gltf import apply_material_overrides, load_material, load_prim, mesh_with_material


def load_blur(cfg, channel_names, gltf, W, H, tvec, overrides, skipped, notes):
    """BlurMat: geometry, material (glTF + Face.Materials) and the per-device calibration
    of vba/viewport.ts updateTransmissionCalibration.

    The client calibrates a BlurMat whose ior Face.Materials sets above 1: the blur was
    tuned on a reference canvas (Face.BlurReference, default 1243x1069) and is rescaled so
    it keeps the same size RELATIVE TO THE MOUTH, assuming the mouth spans a fixed share
    of the canvas height: lod = lod_ref + log2(H / H_ref). Here the head is framed much
    closer than in the client (it is ~`tvec` units away instead of the engine's ~26), so
    the canvas height that would show the mouth as large as this image does is
    H x z_engine / z_here, and that is the H the calibration is fed. ior is then solved
    back with this image's width, and below lod 0 the material fades with
    opacity = 1 + lod, all as the client does."""
    bi = mesh_with_material(gltf, BLUR_MAT)
    if bi is None:
        notes.append(f'no {BLUR_MAT} in this bundle; nothing to blur')
        return None
    V, F, U, M, names, _, _ = load_prim(gltf, {BLUR_MAT}, channel_names, bi)
    n2i = {n: i for i, n in enumerate(names)}
    keep = [n for n in channel_names if n in n2i]
    prim = dict(V=V.astype(np.float32), F=F.astype(np.int32), mats={BLUR_MAT},
                role='blur', mesh=bi, cols=[channel_names.index(n) for n in keep],
                M=(np.stack([M[n2i[n]] for n in keep]).astype(np.float32) if keep
                   else np.zeros((0, len(V), 3), np.float32)))
    m = load_material(gltf, {BLUR_MAT}, channel_names, bi)
    skipped += apply_material_overrides(m, overrides)
    if not m['transmission'] > 0:
        notes.append(f'{BLUR_MAT} has transmission {m["transmission"]:g}: the client '
                          'draws it as an ordinary material, which is not modelled; not drawn')
        return None
    if m['transmission'] < 1 or m['spec_intensity'] > 0:
        notes.append(f'{BLUR_MAT}: transmission {m["transmission"]:g}, specularIntensity '
                          f'{m["spec_intensity"]:g} -- only the transmitted light is modelled')
    ior, opacity, rough = m['ior'], m['opacity'], m['roughness']
    ref = cfg.get('blurReference', BLUR_REFERENCE)
    configured = any(e.get('name') == BLUR_MAT and e.get('property') == 'ior'
                     for e in overrides)
    cal = None
    if configured and ref and ior > 1 and rough > 0:
        z_eng = abs(float(np.asarray(cfg['lighting']['engineHeadPose'])[2, 3]))
        z_here = float(tvec[2])
        h_eff = H * z_eng / z_here
        lod_ref = math.log2(ref['Width']) * rough * min(max(2 * ior - 2, 0.0), 1.0)
        lod = lod_ref + math.log2(h_eff / ref['Height'])
        alpha = min(max(1 + lod, 0.0), 1.0)
        cal = dict(ior_cfg=ior, lod_ref=lod_ref, lod=lod, h_eff=h_eff,
                   ref=(ref['Width'], ref['Height']))
        ior = 1 + min(max(lod, 0.0) / (rough * math.log2(W)), 1.0) / 2
        opacity = opacity * alpha
    lod_used = math.log2(W) * rough * min(max(2 * ior - 2, 0.0), 1.0)
    return dict(prim=prim, mat=m, ior=ior, opacity=opacity, roughness=rough,
                transmission=min(m['transmission'], 1.0), cal=cal, lod=lod_used)
