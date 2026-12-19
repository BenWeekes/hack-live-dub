"""--client-equiv: the avatar config's ParentConfig chain and the client's rules for every stage."""
import copy
import json
import re
from pathlib import Path
from urllib.parse import urljoin
from urllib.request import urlopen

from .wrinkles import WM_BAND_DEFAULTS, WM_DRIVERS


# ===========================================================================================
# Client equivalence (--client-equiv)
# ===========================================================================================
#
# With --client-equiv every stage this renderer implements is set the way the client sets it,
# decided from the avatar's own config exactly as the engine decides it. What follows mirrors
# engine sources (staging @ b1b374b0):
#   SDK webgl/Config.js           ParentConfig chain + deepMerge ('#' skipped, '@' replaces)
#   engine core/config.ts         Devices.<Desktop|Mobile> merged over the config
#   a2c/mouth.ts                  A2CMouthV5 defaults (installA2C5Params) and the merge rules
#                                 (updateConfigs, mergePerBSParams, mergeOneEuroConfig);
#                                 getA2CMouth: A2C.5.2 = arMode (no OneEuro, coupled clamp at
#                                 knee 0.5, interpolateMarks), SplitCenterPart
#   core/bsmixer.ts               bsMultiplier (SkipLegacyMultiplier), MixerFrameFadeIn
#   a2c/teeth.ts                  teeth tint defaults; Speech section; activeBSToMouthDist
#   vba/mask.ts, vba/viewport.ts  Face.Materials, BlurMat calibration (BlurReference)
# See docs/client-equiv-gaps.md for what is not implemented yet; main() lists it on every run.

A2C5_LIP_MODES = ['lipsBothNarrow', 'lipsBothUpTurned', 'lipsBothMoveUp', 'lipsBothCenterPart',
                  'lipsBothQuarterPart', 'lipsTopCenterOuterFlat', 'lipsTopQuarterOuterUp',
                  'lipsBottomQuarterOuterWide', 'lipsBottomOuterDown',
                  'lipsBottomQuarterOuterDown']
A2C5_BS_ORDER = A2C5_LIP_MODES + ['lipsJawDown']
SPLIT_CENTER_PART = ['lipsTopCenterPart', 'lipsBottomCenterPart']
# MorphConstants.morphToMouthOpenV5 / V5Split (teeth tint; activeBSToMouthDist)
MOUTH_OPEN_V5 = {'lipsBothCenterPart': 0.01652, 'lipsBothQuarterPart': -0.001577,
                 'smileLipsBottomDown': 0.01471}
MOUTH_OPEN_V5_SPLIT = {'lipsTopCenterPart': 0.00826, 'lipsBottomCenterPart': 0.00826,
                       'lipsBothQuarterPart': -0.001577, 'smileLipsBottomDown': 0.01471}
COUPLED_KNEE = 0.5                      # BSMixer.setCoupledLipClamp default
SKIN_DRIVER_ONE_EURO = {'minCutoff': 1.0, 'beta': 20, 'dCutoff': 0.3}
TEETH_DEFAULTS = {                      # A2CTeeth constructor defaults
    'TeethMeshName': 'mesh_0_3', 'MinMouthOpenDist': 0.0, 'MaxMouthOpenDist': 0.01,
    'MeanMouthOpenDist': 0.007, 'MouthColourSlope': 8.0,
    'TeethColorOpen': [0.9, 0.9, 0.9], 'TeethColorClose': [0.1, 0.04, 0.04],
    'TeethUpdateMouthOpenDiff': 0.01, 'TeethUpdateInterval': 1,
}
BLUR_REFERENCE = {'Width': 1243, 'Height': 1069}   # vba/mask.ts BLUR_REFERENCE
# A2CMouthV5.LEGACY_PARAMS: pruned from the defaults, and blocked from coming back by name
A2C5_LEGACY_PARAMS = {
    'LipsTopUpMultiplier', 'LipsTopQuarterUpMultiplier', 'LipsBottomDownMultiplier',
    'LipsNarrowMultiplier', 'LipsBottomQuarterDownMultiplier', 'LipsTopThinMultiplier',
    'LipsTopQuarterThinMultiplier', 'LipsBottomThinMultiplier', 'LipsRaiseMultiplier',
    'PurseMultiplier', 'LipsBottomDownMax', 'LipsNarrowMin', 'LipsTopUpMaxVelocity',
    'LipsTopQuarterUpMaxVelocity', 'LipsBottomDownMaxVelocity',
    'LipsBottomQuarterDownMaxVelocity', 'LipsNarrowMaxVelocity', 'LipsRaiseMaxVelocity',
    'LipsTopQuarterThinMaxVelocity', 'SmileReduceRateNarrow', 'SmileReduceRateTop',
    'SmileReduceRateBottom', 'SmileBottomQuarterDownRate', 'NarrowThickRate',
    'NarrowInsideOutRate', 'MouthClosedThreshold', 'MouthAlmostClosedThreshold',
    'MouthClosedTopWeight', 'MouthClosedBotWeight', 'SmoothParams'}
PER_BS_PARAM_RE = re.compile(r'(Multiplier|MaxVelocity|Min|Max)$')

# Client stages not implemented here yet (docs/client-equiv-gaps.md); printed on every
# --client-equiv run so a render never claims more than it has.
CLIENT_GAPS = [
    'F1 stickyLips / lipsTurn (speech_aux)',
    'F2 base smile (expression source)',
    'F3 smile-wide reduce',
    'F4 wmCheek and wrinkle sets beyond 3',
    'F5 video background + face mask alpha',
    'F6 mouth-bag occluder',
    'L1 Expression transitions / perturbation',
    'L2 per-expression speechStyleParams Variations',
    'head pose (Jnt_Root) -- fixed pose here (the tracking under --video)',
]


def a2c5_style_defaults():
    """`speechStyleParams` as A2CMouthV5.installA2C5Params leaves them before the avatar
    config is applied (only the keys this renderer reads; the inherited A2C.3/A2C.4 keys
    that survive the pruning drive nothing on the A2C.5 path)."""
    d = {f'{n[0].upper()}{n[1:]}Multiplier': 1.0 for n in A2C5_BS_ORDER}
    d.update({
        'LipsJawDownMax': 2.0, 'LipsBothNarrowMax': 2.0, 'LipsBothNarrowMin': -2.0,
        'LipsBothNarrowMaxVelocity': 0.1302, 'LipsBothUpTurnedMaxVelocity': 0.1302,
        'LipsBothMoveUpMaxVelocity': 0.1042, 'LipsBothCenterPartMaxVelocity': 0.1562,
        'LipsBothQuarterPartMaxVelocity': 0.2865, 'LipsTopCenterOuterFlatMaxVelocity': 0.1823,
        'LipsTopQuarterOuterUpMaxVelocity': 0.1823,
        'LipsBottomQuarterOuterWideMaxVelocity': 0.1562,
        'LipsBottomOuterDownMaxVelocity': 0.1042,
        'LipsBottomQuarterOuterDownMaxVelocity': 0.1042, 'LipsJawDownMaxVelocity': 0.1302,
        'LipsCheekRaiseMaxVelocity': 0.0625,
        'SmileWideReduceCenterPart': 1.0, 'SmileWideReduceQuarterPart': 1.0,
        'SmileWideReduceNarrow': 1.0,
        'WmPurseMultiplier': 1.0, 'WmFunnelMultiplier': 1.0, 'WmWidenMultiplier': 1.0,
        'WmPurseMaxVelocity': 0.0688, 'WmFunnelMaxVelocity': 0.0592,
        'WmWidenMaxVelocity': 0.0763,
        'OneEuroConfig': {
            'fps': 25,
            'default': {'minCutoff': 1.0, 'beta': 150, 'dCutoff': 0.3},
            'lipsBothCenterPart': {'minCutoff': 0.3, 'beta': 300, 'dCutoff': 0.1},
            'lipsBothQuarterPart': {'minCutoff': 0.5, 'beta': 300, 'dCutoff': 0.15},
            'lipsBothNarrow': {'minCutoff': 0.8, 'beta': 100, 'dCutoff': 0.2},
            'lipsJawDown': {'minCutoff': 1.0, 'beta': 200, 'dCutoff': 0.3},
        },
        'ClosureGate': {'bs': 'lipsBothCenterPart', 'threshold': 0.2, 'gamma': 2.0},
        'WmBands': dict(WM_BAND_DEFAULTS),
    })
    return d


def _update_configs(base, custom):
    """mouth.ts updateConfigs: copy only keys already in `base`, recursing into objects."""
    if custom is None:
        return
    for k, v in custom.items():
        if k in base:
            if isinstance(base[k], dict):
                _update_configs(base[k], v if isinstance(v, dict) else {})
            else:
                base[k] = v


def _merge_per_bs(base, custom, blocked):
    """mouth.ts mergePerBSParams: admit numeric per-blendshape params with no default."""
    for k, v in (custom or {}).items():
        if (isinstance(v, (int, float)) and not isinstance(v, bool) and k not in base
                and PER_BS_PARAM_RE.search(k) and k not in blocked):
            base[k] = v


def _merge_one_euro(base, custom):
    """mouth.ts mergeOneEuroConfig: per-BS blocks merged field-wise over the entry (or
    `default` when new); `fps` copied."""
    for k, v in (custom or {}).items():
        if k == 'fps':
            base['fps'] = v
        elif isinstance(v, dict):
            base[k] = {**base.get(k, base.get('default', {})), **v}


def engine_style_params(speech):
    """The live `speechStyleParams` of an A2C.5 mouth for this Speech section."""
    d = a2c5_style_defaults()
    if speech.get('oneEuroConfig') is not None:
        _merge_one_euro(d['OneEuroConfig'], speech['oneEuroConfig'])
    if speech.get('oneEuroFPS') is not None:
        d['OneEuroConfig']['fps'] = speech['oneEuroFPS']
    custom = speech.get('speechStyleParams')
    _update_configs(d, custom)
    _merge_per_bs(d, custom, A2C5_LEGACY_PARAMS)
    _merge_one_euro(d['OneEuroConfig'], (custom or {}).get('OneEuroConfig'))
    return d


def _sdk_deep_merge(a, b):
    """SDK webgl/Config.js deepMerge: '#key' is skipped, '@key' replaces wholesale."""
    out = dict(a)
    for k, v in b.items():
        if k.startswith('#'):
            continue
        if k.startswith('@'):
            out[k[1:]] = v
        elif isinstance(out.get(k), dict) and isinstance(v, dict):
            out[k] = _sdk_deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _engine_deep_merge(a, b):
    """engine core/config.ts deepMerge: '#key' dropped from the result at every level."""
    out = dict(a)
    for k, v in b.items():
        out[k] = (_engine_deep_merge(a[k], v) if isinstance(a.get(k), dict)
                  and isinstance(v, dict) else v)
    return {k: v for k, v in out.items() if not k.startswith('#')}


def _read_json(src):
    if re.match(r'https?://', src):
        with urlopen(src, timeout=30) as r:
            return json.loads(r.read().decode('utf-8'))
    return json.load(open(src, encoding='utf-8'))


def load_avatar_config(src, device='Desktop'):
    """An avatar config as the client ends up with it: the ParentConfig chain resolved
    (relative to the referring config) and the Devices.<device> block merged on top.
    Returns (config, [sources, child first])."""
    chain, seen = [], set()

    def rec(url):
        if url in seen:
            print(f'circular ParentConfig at {url}; ignored')
            return {}
        seen.add(url)
        chain.append(url)
        c = _read_json(url)
        parent = c.pop('ParentConfig', None)
        if parent:
            base = (urljoin(url, parent) if re.match(r'https?://', url)
                    else parent if re.match(r'https?://', parent)
                    else str(Path(url).parent / parent))
            c = _sdk_deep_merge(rec(base), c)
        return c

    cfg = rec(src)
    devices = cfg.pop('Devices', None)
    if isinstance(devices, dict) and device in devices:
        cfg = _engine_deep_merge(cfg, devices[device])
    return cfg, chain


def client_equiv_config(base, avatar, scene='default'):
    """Renderer config for --client-equiv: framing and structural constants from `base`
    (config.json), every client-decided value from the avatar config. Returns (cfg, notes)
    where notes are the lines printed on the run."""
    speech = avatar.get('Speech') or {}
    face = ((avatar.get('Scenes') or {}).get(scene) or {}).get('Face') or {}
    sc = (avatar.get('Scenes') or {}).get(scene) or {}
    ver = str((avatar.get('Avatar') or {}).get('A2VVersion') or speech.get('A2VVersion') or '2.1')
    if not ver.startswith('A2C.5'):
        raise SystemExit(f'--client-equiv: avatar A2VVersion is {ver!r}; only A2C.5.x is '
                         'implemented')
    ar = ver.startswith('A2C.5.2')
    split = speech.get('SplitCenterPart') is True
    sp = engine_style_params(speech)
    eu = sp['OneEuroConfig']
    fps = eu.get('fps', 25)

    cfg = {k: copy.deepcopy(base[k]) for k in ('render', 'output_fps', 'skinDrivers',
                                               'wmHeightParams') if k in base}
    cfg['a2cVersion'] = ver
    cfg['arMode'] = ar
    cfg['splitCenterPart'] = split
    cfg['bsOrder'] = list(A2C5_BS_ORDER)
    cfg['lipModes'] = list(A2C5_LIP_MODES)
    drivers = [d['name'] for d in cfg['skinDrivers']]
    # the mixer's channels: Both is replaced by Top/Bottom in split mode (A2CMouthV5 hands
    # BSMixer the buffer minus the Both slot), appended after the drivers
    cfg['resultOrder'] = ([n for n in A2C5_BS_ORDER if not (split and n == 'lipsBothCenterPart')]
                          + drivers + list(WM_DRIVERS) + (SPLIT_CENTER_PART if split else []))
    coupled = list(A2C5_BS_ORDER)
    if split:
        i = coupled.index('lipsBothCenterPart')
        coupled[i:i + 1] = SPLIT_CENTER_PART
    cfg['coupledModes'] = coupled
    cfg['couple'] = ar
    cfg['knee'] = COUPLED_KNEE
    cfg['interpolateMarks'] = ar
    cfg['speechStyleParams'] = sp
    cfg['oneEuro'] = {n: {**(eu.get(n) or eu.get('default') or {}), 'te': 1.0 / fps}
                      for n in A2C5_BS_ORDER}
    cfg['driverFilters'] = {n: {**SKIN_DRIVER_ONE_EURO, 'te': 1.0 / fps} for n in drivers}
    g = {'bs': 'lipsBothCenterPart', 'threshold': 0.2, 'gamma': 2.0,
         **(sp.get('ClosureGate') or {})}
    cfg['closureGate'] = g
    key = lambda n, s: f'{n[0].upper()}{n[1:]}{s}'
    cfg['multiplierKeys'] = {n: key(n, 'Multiplier') for n in A2C5_BS_ORDER}
    cfg['minKeys'] = {n: key(n, 'Min') for n in A2C5_BS_ORDER}
    cfg['maxKeys'] = {n: key(n, 'Max') for n in A2C5_BS_ORDER}
    cfg['bsMultiplier'] = 1.0 if speech.get('SkipLegacyMultiplier') else 0.8
    cfg['frameFadeIn'] = float(speech.get('MixerFrameFadeIn', 0.018))
    cfg['dispatchTween'] = True          # Animator.morphTo's retargeting tween (see mixer)
    cfg['offsetBlendshapes'] = dict(face.get('OffsetBlendshapes') or {})

    notes = []
    wmc = face.get('WrinkleMaps')
    if wmc and wmc.get('Type', 'none') != 'none':
        keep = [m for m in wmc.get('Maps', []) if m.get('name') in WM_DRIVERS]
        drop = [m.get('name') for m in wmc.get('Maps', []) if m.get('name') not in WM_DRIVERS]
        cfg['wrinkleMaps'] = {**wmc, 'Maps': keep}
        # only the maps a driver here feeds; none left (e.g. Ashley: wmCheek alone) = off
        cfg['wmOn'] = bool(keep)
        if drop:
            notes.append(f'wrinkle maps not rendered (no driver here yet, F4): {drop}')
    else:
        cfg['wmOn'] = False

    teeth = {**TEETH_DEFAULTS, **{k: speech[k] for k in TEETH_DEFAULTS if k in speech}}
    teeth['mouthOpenWeights'] = dict(MOUTH_OPEN_V5_SPLIT if split else MOUTH_OPEN_V5)
    lighting = {'teeth': teeth}
    if sc.get('Lights'):
        lighting['lights'] = sc['Lights']
    else:
        notes.append('scene has no Lights; using the renderer default lights')
    cfg['lighting'] = lighting
    cfg['materials'] = list(face.get('Materials') or [])
    cfg['blurReference'] = face.get('BlurReference', BLUR_REFERENCE)
    cfg['faceMask'] = bool(face.get('Mask'))
    cfg['faceMaskPath'] = face.get('Mask')
    # the A2C model the client loads, and the audio delay it plays with (--speech)
    extra = speech.get('A2VExtraOptions') or {}
    cfg['a2cModelPath'] = extra.get('modelPath')
    cfg['predictionLatency'] = extra.get('predictionLatency')
    # vba/mask.ts: the adaptive colour module exists when this is a non-empty string
    cfg['adaptiveColour'] = face.get('AdaptiveColour')
    return cfg, notes
