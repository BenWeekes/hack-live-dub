"""Scene lighting: the engine's lights and their transfer into this renderer's camera."""
import math

import numpy as np


# Scene lighting, from vba-mouth-lighting-calibration.md (Sasha A2C.5.2). Like WM, whether it
# renders is decided by --light alone; a config `lighting` section overrides these per key.
#
# `lights` are the engine's Scenes.<s>.Lights[] verbatim, so their positions are in the
# ENGINE's world frame: the three.js camera at the origin, +Y up, looking down -Z, with the
# head ~26 units away. `engineHeadPose` is the Jnt_Root matrix (the media server's `trans`)
# at a frame where the lights were measured; it takes mesh-local coordinates into that
# world. The two are what carry a light across to this renderer's own camera (see
# `camera_lights`).
LIGHTING_DEFAULT = {
    'lights': [
        {'id': 'KeyDirectionalLight', 'position': {'x': -0.05, 'y': 0.25, 'z': 0.60},
         'light': {'type': 'directional', 'color': '#e9efff', 'intensity': 3.7}},
        {'id': 'HemiLight', 'position': {'x': 0.0, 'y': 1.0, 'z': 0.0},
         'light': {'type': 'hemisphere', 'color': '#beebfe', 'groundColor': '#feba95',
                   'intensity': 1.0}},
    ],
    'engineHeadPose': [[0.9991, -0.0214, 0.0357, 0.0837],      # pyjama_idle frame 98
                       [0.0252, 0.9935, -0.1107, 1.8210],
                       [-0.0331, 0.1115, 0.9932, -26.2182],
                       [0.0, 0.0, 0.0, 1.0]],
    # three.js before r155 scaled every light by pi ("legacy" lights); the engine's
    # outputColorSpace / USE_NORMALMAP_TANGENTSPACE put it after that, i.e. physical units.
    'legacyLights': False,
    # a2c/teeth.ts: MouthMat's base colour follows mouth openness. It tints only the lit
    # diffuse; the material's emissive is added regardless.
    'teeth': {
        'TeethColorOpen': [1.0, 1.0, 1.0], 'TeethColorClose': [0.2, 0.15, 0.05],
        'MouthColourSlope': 9.0, 'MinMouthOpenDist': 0.0, 'MaxMouthOpenDist': 0.01,
        'MeanMouthOpenDist': 0.005, 'TeethUpdateMouthOpenDiff': 0.01,
        'mouthOpenWeights': {'lipsBothCenterPart': 0.01652,
                             'lipsBothQuarterPart': -0.001577,
                             'smileLipsBottomDown': 0.01471},
    },
}
MAX_DIR_LIGHTS, MAX_HEMI_LIGHTS = 4, 2


def apply_lighting_defaults(cfg):
    """Fill in every lighting value the config leaves out, in place."""
    lc = cfg.get('lighting') or {}
    cfg['lighting'] = {**LIGHTING_DEFAULT, **lc,
                       'teeth': {**LIGHTING_DEFAULT['teeth'], **lc.get('teeth', {})}}
    return cfg


def _srgb_hex_to_linear(c):
    """A three.js colour ('#rrggbb', '0xrrggbb' or an int) in linear RGB, as
    `new THREE.Color(hex)` stores it under colour management."""
    v = int(c.lstrip('#'), 16) if isinstance(c, str) and c.startswith('#') else int(str(c), 0)
    rgb = np.array([(v >> 16) & 255, (v >> 8) & 255, v & 255]) / 255.0
    return np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)


def camera_lights(lcfg, R):
    """The engine's lights in this renderer's camera frame.

    The engine and this renderer do not share a frame. The engine's world is the three.js
    camera (+Y up, -Z forward) with the head 26 units away under a per-frame pose; this
    renderer works in an OpenCV camera (+Y down, +Z forward) with the head at `rvec`/`tvec`,
    ~12 units away and pitched differently. What has to survive is the light's angle to the
    FACE, so each direction is carried through the head's own frame: engine world ->
    mesh-local by the inverse of `engineHeadPose`, then mesh-local -> camera by `R`. A plain
    axis flip would instead keep the angle to the camera, and be off by the difference in
    head pitch between the two poses.

    Directional lights are position -> target (the target defaults to the origin, as
    three.js's does); a hemisphere light's up is its normalised position. Both are returned
    as unit vectors pointing TOWARDS the light, with colour x intensity in linear RGB."""
    P = np.asarray(lcfg['engineHeadPose'], np.float64)
    U, _, Vt = np.linalg.svd(P[:3, :3])                   # rotation part, scale removed
    to_cam = np.asarray(R, np.float64) @ (U @ Vt).T
    scale = math.pi if lcfg.get('legacyLights') else 1.0
    vec = lambda d: np.array([d.get('x', 0.0), d.get('y', 0.0), d.get('z', 0.0)], np.float64)
    out = dict(dir=[], hemi=[], ambient=np.zeros(3))
    for L in lcfg['lights']:
        spec = L.get('light', {})
        kind = spec.get('type', '').lower().replace('light', '')
        col = _srgb_hex_to_linear(spec.get('color', '#ffffff')) * spec.get('intensity', 1.0) * scale
        # no position: three.js leaves Directional/HemisphereLight at Object3D.DEFAULT_UP
        # (0, 1, 0), and vba/lights.ts only sets one when the config has it
        pos = vec(L['position']) if L.get('position') else np.array([0.0, 1.0, 0.0])
        if kind == 'directional':
            d = pos - vec(L.get('target', {}))
            d = to_cam @ (d / np.linalg.norm(d))
            out['dir'].append(dict(id=L.get('id'), L=d, color=col))
        elif kind == 'hemisphere':
            up = to_cam @ (pos / np.linalg.norm(pos))
            gnd = (_srgb_hex_to_linear(spec.get('groundColor', '#000000'))
                   * spec.get('intensity', 1.0) * scale)
            out['hemi'].append(dict(id=L.get('id'), up=up, sky=col, ground=gnd))
        elif kind == 'ambient':
            out['ambient'] = out['ambient'] + col
        else:
            raise SystemExit(f"--light: light {L.get('id')!r} has type {spec.get('type')!r}; "
                             'only directional, hemisphere and ambient are supported')
    if len(out['dir']) > MAX_DIR_LIGHTS or len(out['hemi']) > MAX_HEMI_LIGHTS:
        raise SystemExit(f'--light: at most {MAX_DIR_LIGHTS} directional and '
                         f'{MAX_HEMI_LIGHTS} hemisphere lights are supported')
    return out
