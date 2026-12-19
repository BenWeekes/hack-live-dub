"""Wrinkle maps (WM, --wm): the defaults a config that says nothing about WM gets, and the
textures and per-map values for the renderer."""
import numpy as np


# Wrinkle-map defaults, taken from sasha-a2c5's avatar config. A config that says nothing
# about WM still gets these, so whether wrinkle maps render is decided by --wm alone and
# never by which config happened to be loaded. Anything the config does name wins.
WM_DRIVERS = ['wmPurse', 'wmFunnel', 'wmWiden']
WM_HEIGHT_PARAMS = {'lipsBothCenterPart': 0.16163, 'lipsBothQuarterPart': -0.01543}
WM_STYLE_DEFAULTS = {             # speechStyleParams; Wm<Name>Min / Max have no default
    'WmPurseMultiplier': 1.0, 'WmFunnelMultiplier': 1.0, 'WmWidenMultiplier': 1.0,
    'WmPurseMaxVelocity': 0.06, 'WmFunnelMaxVelocity': 0.06, 'WmWidenMaxVelocity': 0.05,
}
WM_BAND_DEFAULTS = {
    'purseStart': 0.55, 'purseFull': 0.92, 'purseHeightStart': 0.03, 'purseHeightFull': 0.06,
    'sealStart': 0.30, 'sealFull': 0.44, 'funnelHeightStart': 0.032, 'funnelHeightFull': 0.085,
    'widenStart': 0.0, 'widenFull': 0.15,
}
WRINKLE_MAPS_DEFAULT = {          # Scenes.<s>.Face.WrinkleMaps, values only
    'Type': 'custom',
    'Masks': {'purseMask': {'mask': 'WM_Mask', 'channel': 'r'},
              'funnelMask': {'mask': 'WM_Mask', 'channel': 'g'},
              'widenMask': {'mask': 'WM_Mask', 'channel': 'b'}},
    'Maps': [{'name': 'wmPurse', 'mask': 'purseMask', 'side': 'both', 'set': 1},
             {'name': 'wmFunnel', 'mask': 'funnelMask', 'side': 'both', 'set': 2},
             {'name': 'wmWiden', 'mask': 'widenMask', 'side': 'both', 'set': 3}],
}
WM_MAP_FIELD_DEFAULTS = {'side': 'both', 'multiplier': 1.0, 'residual': 0.0, 'max': 1.0}
WM_MAX_MAPS = 8


def apply_wm_defaults(cfg):
    """Fill in every WM value the config leaves out, in place."""
    sp = cfg.setdefault('speechStyleParams', {})
    for k, v in WM_STYLE_DEFAULTS.items():
        sp.setdefault(k, v)
    sp['WmBands'] = {**WM_BAND_DEFAULTS, **sp.get('WmBands', {})}
    cfg.setdefault('wmDrivers', list(WM_DRIVERS))
    cfg['wmHeightParams'] = {**WM_HEIGHT_PARAMS, **cfg.get('wmHeightParams', {})}
    ro = cfg['resultOrder']
    ro.extend(n for n in cfg['wmDrivers'] if n not in ro)
    wmc = cfg.get('wrinkleMaps') or WRINKLE_MAPS_DEFAULT
    cfg['wrinkleMaps'] = {'Type': wmc.get('Type', 'custom'),
                          'Masks': wmc.get('Masks', WRINKLE_MAPS_DEFAULT['Masks']),
                          'Maps': [{**WM_MAP_FIELD_DEFAULTS, **m}
                                   for m in wmc.get('Maps', WRINKLE_MAPS_DEFAULT['Maps'])]}
    return cfg


def load_wrinkle_maps(cfg, channel_names, base_bgr, gltf):
    """The face's wrinkle-map textures and per-map values, from `cfg['wrinkleMaps']`.

    File names are fixed: WM_Diffuse_Set<set>.jpg and <mask>.png beside the .gltf. They
    are laid out like the base colour texture (the engine's flipY on the WM textures and
    its (u, 1 - v) lookup cancel out), so they are resampled to its size if they differ."""
    import cv2
    root = gltf.parent
    wmc = cfg['wrinkleMaps']
    if wmc['Type'] != 'custom':
        raise SystemExit(f"--wm: WrinkleMaps.Type {wmc['Type']!r} is not supported "
                         "(only 'custom')")
    h, w = base_bgr.shape[:2]

    def read(name):
        img = cv2.imread(str(root / name), cv2.IMREAD_COLOR)
        if img is None:
            raise SystemExit(f'--wm: {name} not in the bundle (expected beside '
                             f'{gltf.name})')
        if img.shape[:2] != (h, w):
            img = cv2.resize(img, (w, h), interpolation=cv2.INTER_LINEAR)
        return img / 255.0

    lin = lambda c: np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    maps, masks = [], {}
    for m in wmc['Maps']:
        if m['name'] not in channel_names:
            raise SystemExit(f"--wm: map {m['name']!r} names no channel "
                             f'(known: {channel_names})')
        if m['set'] not in (1, 2, 3):
            raise SystemExit(f"--wm: map {m['name']!r} uses set {m['set']}; "
                             'there are only sets 1-3')
        mk = wmc['Masks'][m['mask']]
        masks.setdefault(mk['mask'], None)
        maps.append(dict(name=m['name'], col=channel_names.index(m['name']),
                         set=m['set'], mask=mk['mask'],
                         channel={'b': 0, 'g': 1, 'r': 2}[mk['channel']],   # BGR
                         side={'both': 0, 'left': 1, 'right': 2}[m['side']],
                         multiplier=float(m['multiplier']),
                         residual=float(m['residual']), max=float(m['max'])))
    if len(maps) > WM_MAX_MAPS:
        raise SystemExit(f'--wm: {len(maps)} maps, at most {WM_MAX_MAPS} supported')
    if len(masks) != 1:
        raise SystemExit(f'--wm: maps use {len(masks)} mask files {sorted(masks)}; '
                         'one mask texture (channels r/g/b) is supported')
    return dict(maps=maps, base=lin(base_bgr / 255.0),
                sets=[lin(read(f'WM_Diffuse_Set{k}.jpg')) for k in (1, 2, 3)],
                mask=read(next(iter(masks)) + '.png'))
