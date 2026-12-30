"""The offscreen GL renderer: a flat background, or (--video) the face box over the video."""
from pathlib import Path
from urllib.parse import unquote

import numpy as np

from .constants import (BAG_MATS, FACE_MATS, MOUTH_MATS, OCCLUDER_MAT, OPAQUE_MATS,
                        SKIN_MATS, V_T)
from .gltf import (apply_material_overrides, find_bundle_gltf, load_material, load_prim,
                   mesh_with_material)
from .lighting import MAX_DIR_LIGHTS, MAX_HEMI_LIGHTS, camera_lights
from .shaders import (FRAG_BLUR_GLSL, FRAG_DEPTH_GLSL, FRAG_LIT_GLSL, FRAG_UNLIT_GLSL, MORPH_MAX,
                      VERT_BLUR_GLSL, VERT_GLSL, with_defines)
from . import adaptive as adaptive_mod
from .wrinkles import WM_MAX_MAPS
from .blurmat import load_blur
from .teeth import teeth_colour, teeth_primitive
from .wrinkles import load_wrinkle_maps


MORPH_UNIT, MASK_UNIT, BG_UNIT = 11, 12, 13   # texture units (1-5 WM, 6-9 lit, 10 BlurMat)
ADAPT_UNITS = {'adaptMean': 14, 'adaptBasis0': 15, 'adaptBasis1': 16}   # --adaptive maps
ONLINE_UNITS = {'onlineGain': 17, 'onlineFix': 18}                      # --online-light
CROP_SNAP, CROP_PAD = 16, 8             # --video face box: snapped to 16 px, 8 px margin

# ===========================================================================================
# Renderer
# ===========================================================================================

class Renderer:
    """The avatar, one frame per `submit`, read back by `collect`.

    `video`, when given, switches to the composite mode (--video): a dict with the frame
    size `W`/`H`, `fov`, the per-frame tracked pose `R` (n, 3, 3) / `t` (n, 3), the face mask
    image `mask` (grayscale, None = no mask), `alpha` (a gain on the mask), `crop`
    (supersample only the face's box, else the whole frame) and `wmax` (the largest weight per
    channel, to size the box). The avatar is drawn as premultiplied RGBA into that box and
    blended over the video's box in the downsample pass.

    `face_only` draws only the face texture's primitives (skin and lips), without the mouth
    interior, the occluder or BlurMat, and puts the mask on the lips too: the quick check of a
    mesh and a mask on a video that vba-preprocess/mesh_tracking_rendering.py makes.

    `adaptive` (adaptive.load) turns on the adaptive face colour: the face primitives' colour
    times the per-frame gain (live_dub/adaptive.py). `online` ({'underlip': bool}, needs
    `video`) turns on the online face colour instead: a gain fitted from each video frame as it
    is drawn (live_dub/online_light.py, live dubbing). `live` ({'texture': bool, 'jaw_warp':
    gain or None, 'tex_every', 'tex_warm'}, needs `online`) adds the online texture and the jaw
    warp (live_dub/online_texture.py, jawwarp.py)."""

    NRING = 3                                   # frames in flight (asynchronous readback)

    def __init__(self, cfg, assets, channel_names, wm=False, light=False, blur=False,
                 video=None, face_only=False, adaptive=None, online=None, live=None):
        import cv2, moderngl
        self.cv2, self.moderngl = cv2, moderngl
        r = cfg['render']
        self.mouth_highlight_gain = tuple(r.get('mouthHighlightGain', (1., 1., 1.)))
        self.mouth_shadow_fill = tuple(r.get('mouthShadowFill', (0., 0., 0.)))
        self.appearance_opening=1.;self.appearance_palette={};self.appearance_weights={};self.appearance_contrast=1.;self.appearance_mix=0.
        self.video = video
        self.face_only = face_only
        self.SS = r['supersample']
        if video:
            self.W, self.H = video['W'], video['H']
            fov = video['fov']
        else:
            self.W, self.H = r['width'], r['height']
            fov = r['fov_deg']
        self.bg = r['background'] / 255.0
        self.rvec = np.array(r['rvec'], np.float64).reshape(3, 1)
        self.tvec = np.array(r['tvec'], np.float32)
        if video:
            # the blur calibration reads the head distance from tvec: the tracked one here
            self.tvec = np.median(video['t'], axis=0).astype(np.float32)
        self.bundle = Path(assets)
        self.gltf = find_bundle_gltf(self.bundle)

        prims, missing = [], []
        # far to near; the face is two primitives (skin and the opaque lips), because the
        # client treats them differently once the face has a mask (see `skin_transparent`).
        # A bundle whose whole face is one material simply has no 'opaque' primitive.
        roles = (() if face_only else (('bag', BAG_MATS), ('mouth', MOUTH_MATS))) \
            + (('opaque', OPAQUE_MATS), ('skin', SKIN_MATS))
        for role, mats in roles:
            got = load_prim(self.gltf, mats, channel_names)
            if got is None:
                if role == 'opaque':
                    continue
                raise SystemExit(f'{self.gltf.name}: no {sorted(mats)} primitive on the head')
            V, F, U, M, names, tex, N = got
            n2i = {n: i for i, n in enumerate(names)}
            missing.extend(n for n in channel_names if n not in n2i)
            keep = [n for n in channel_names if n in n2i]
            if tex is None:
                raise SystemExit(f'{self.gltf.name}: no baseColorTexture on any '
                                 f'{sorted(mats)} primitive')
            img = cv2.imread(str(self.gltf.parent / unquote(tex)))
            if img is None:
                raise SystemExit(f'texture not in the bundle: {tex} (expected beside '
                                 f'{self.gltf.name})')
            prims.append(dict(V=V.astype(np.float32), F=F.astype(np.int32),
                              U=U.astype(np.float32), T=img, N=N, mats=mats, role=role,
                              mesh=None,
                              M=np.stack([M[n2i[n]] for n in keep]).astype(np.float32),
                              cols=[channel_names.index(n) for n in keep]))
        self.missing = [n for n in channel_names if n in set(missing)]
        self.prims = prims
        self.face_prims = [p for p in prims if p['role'] in ('opaque', 'skin')]
        self.occluder = None
        if video and not face_only:
            oi = mesh_with_material(self.gltf, OCCLUDER_MAT)
            if oi is None:
                self.notes = [f'no {OCCLUDER_MAT} in this bundle: the mouth interior is '
                              'drawn whole over the video']
            else:
                V, F, _, M, names, _, _ = load_prim(self.gltf, {OCCLUDER_MAT}, channel_names, oi)
                n2i = {n: i for i, n in enumerate(names)}
                keep = [n for n in channel_names if n in n2i]
                self.occluder = dict(
                    V=V.astype(np.float32), F=F.astype(np.int32), mats={OCCLUDER_MAT},
                    role='occluder', mesh=oi, cols=[channel_names.index(n) for n in keep],
                    M=(np.stack([M[n2i[n]] for n in keep]).astype(np.float32) if keep
                       else np.zeros((0, len(V), 3), np.float32)))
        # The client makes the skin transparent (alpha = Face.Mask) whenever the face has a
        # mask; transparent objects are left out of three.js's transmission capture and are
        # drawn after the transmissive ones. The mask alpha itself is rendered only over a video
        # (--video); without one the skin stays opaque, but the order and the capture follow
        # the client.
        self.skin_transparent = bool(cfg.get('faceMask')) or bool(video)
        self.material_overrides = list(cfg.get('materials') or [])
        self.overrides_skipped = []
        self.notes = getattr(self, 'notes', [])
        self.wm = load_wrinkle_maps(cfg, channel_names, prims[-1]['T'], self.gltf) if wm else None
        self.frame_scale = 1.0
        if not video:                           # a tracked pose is the real one: no reframe
            self._reframe(r, np.concatenate([p['V'] for p in self.face_prims]))
        self.blur = None
        if blur and not face_only:
            self.blur = load_blur(cfg, channel_names, self.gltf, self.W, self.H, self.tvec,
                                  self.material_overrides, self.overrides_skipped, self.notes)
        # after the reframe, so the camera is still fitted to the neutral head
        # the engine sends the 'offset' source through the same dispatch gain as speech, so a
        # configured teethPitch of -1.5 reaches the mesh as -1.2 at bsMultiplier 0.8 (x1.0 is
        # a no-op, which is every A2C.5 config so far)
        gain = cfg.get('bsMultiplier', 1.0)
        self._apply_offsets({k: float(v) * gain
                             for k, v in (cfg.get('offsetBlendshapes') or {}).items()},
                            channel_names)

        if video:
            self._plan_crops()
        else:
            self.crop = (self.W, self.H)
        # the render target: the whole image, or (--video) the face's box
        self.RW, self.RH = self.crop
        Ws, Hs = self.RW * self.SS, self.RH * self.SS
        self.focal = self.H * self.SS / (2 * np.tan(np.deg2rad(fov / 2)))
        self.ctx, self.gl_backend = _gl_context(moderngl)
        self.adapt = self._init_adaptive(adaptive) if adaptive else None
        self.online = self._init_online(online, fov) if online else None
        if live and live.get('texture') and not self.online:
            raise SystemExit('--online-texture goes with --online-light (it is de-lit by its fit)')
        self.live = self._init_live(live, fov, channel_names) if live else None
        self.defs = (('ADAPT',) if self.adapt else ()) + (('ONLINE',) if self.online else ())
        if r.get('appearanceLab',False):self.defs+=('APPEARANCE_LAB',)
        self.prog = self.ctx.program(vertex_shader=with_defines(VERT_GLSL, *self.defs),
                                     fragment_shader=with_defines(FRAG_UNLIT_GLSL, *self.defs))
        self.down = self.ctx.program(
            vertex_shader="""#version 330
            in vec2 in_pos; out vec2 v_t;
            void main(){ v_t = in_pos * 0.5 + 0.5; gl_Position = vec4(in_pos, 0.0, 1.0); }""",
            fragment_shader="""#version 330
            uniform sampler2D src; uniform int ss;
            uniform int over; uniform sampler2D bg;       // --video: the frame's box, top row first
            in vec2 v_t; out vec4 f_col;
            void main(){                                  // exact SSxSS box average
                ivec2 base = ivec2(gl_FragCoord.xy) * ss;
                vec4 acc = vec4(0.0);
                for (int y = 0; y < ss; ++y)
                    for (int x = 0; x < ss; ++x)
                        acc += texelFetch(src, base + ivec2(x, y), 0);
                acc /= float(ss * ss);
                if (over == 1) {
                    // premultiplied face over the video, in 8-bit display values as
                    // vba-preprocess/mesh_tracking_rendering.py blends: face*a + frame*(1-a).
                    // a = 0 returns the frame's own byte.
                    ivec2 sz = textureSize(bg, 0);
                    ivec2 q = ivec2(gl_FragCoord.x, sz.y - 1 - int(gl_FragCoord.y));
                    vec3 v = texelFetch(bg, q, 0).rgb;
                    f_col = vec4(acc.rgb + (1.0 - acc.a) * v, 1.0);
                } else {
                    f_col = vec4(acc.rgb, 1.0);
                }
            }""")
        self.down['ss'].value = self.SS
        self.down['over'].value = int(bool(video))
        # --video renders premultiplied RGBA (alpha = coverage x Face.Mask), laid over the
        # frame's box in the downsample pass; the box comes back as BGR
        self.ncomp = 4 if video else 3
        if video:
            self.bgtex = self.ctx.texture(self.crop, 3)
            self.bgtex.filter = (moderngl.NEAREST, moderngl.NEAREST)
            self.down['bg'].value = BG_UNIT
        if self.blur:
            self._init_blur(Ws, Hs)
        self.sstex = self.ctx.texture((Ws, Hs), self.ncomp)
        self.sstex.filter = (moderngl.NEAREST, moderngl.NEAREST)
        self.fbo = self.ctx.framebuffer(color_attachments=[self.sstex],
                                        depth_attachment=self.ctx.depth_renderbuffer((Ws, Hs)))
        self.small = self.ctx.framebuffer(
            color_attachments=[self.ctx.renderbuffer((self.RW, self.RH), components=3)])
        self.quad = self.ctx.vertex_array(
            self.down, [(self.ctx.buffer(np.array([-1, -1, 3, -1, -1, 3], 'f4').tobytes()),
                         '2f', 'in_pos')])
        self.ctx.enable(moderngl.DEPTH_TEST)
        self.ctx.depth_func = '<'
        # back faces culled by GL. The CPU rule this replaces kept the triangles with negative
        # signed area in image coordinates (+Y down); NDC has +Y up, so those are the
        # counter-clockwise ones, GL's default front face.
        self.ctx.front_face = 'ccw'
        self.ctx.cull_face = 'back'
        for p in self.prims:
            t = np.ascontiguousarray(p['T'][::-1])          # GL texture origin is bottom-left
            p['tex'] = self.ctx.texture((t.shape[1], t.shape[0]), 3, t.tobytes())
            p['tex'].filter = (moderngl.LINEAR, moderngl.LINEAR)
            p['uvbuf'] = self.ctx.buffer(np.ascontiguousarray(
                np.column_stack([p['U'][:, 0], 1.0 - p['U'][:, 1]]).astype('f4')).tobytes())
            self._upload_geometry(p)
            p['vao'] = self.ctx.vertex_array(
                self.prog, [(p['vbo'], '3f', 'in_pos'), (p['uvbuf'], '2f', 'in_uv')]
                + self._adapt_attr(p), index_buffer=p['ibo'], index_element_size=4)
        if self.occluder:
            o = self.occluder
            self._upload_geometry(o)
            o['prog'] = self.ctx.program(vertex_shader=VERT_BLUR_GLSL,
                                         fragment_shader=FRAG_DEPTH_GLSL)
            o['vao'] = self.ctx.vertex_array(o['prog'], [(o['vbo'], '3f', 'in_pos')],
                                             index_buffer=o['ibo'], index_element_size=4)
        # --light draws with its own program, so the unlit path is untouched by it
        self.lit = self._init_lighting(cfg, channel_names) if light else None
        self.progs = [self.prog] + ([self.lit['prog']] if self.lit else [])
        for prog in self.progs:
            prog['wmOn'].value = 0
            prog['maskOn'].value = 0
        if video:
            # Face.Mask, resampled to the base colour texture it is laid out like
            skin = next(p for p in prims if p['role'] == 'skin')
            h, w = skin['T'].shape[:2]
            m = video['mask'] if video['mask'] is not None else np.full((h, w), 255, np.uint8)
            if m.shape[:2] != (h, w):
                m = cv2.resize(m, (w, h), interpolation=cv2.INTER_LINEAR)
            m = np.ascontiguousarray(m[::-1])
            self.mask_tex = self.ctx.texture((w, h), 1, m.tobytes())
            self.mask_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
            self.mask_tex.use(MASK_UNIT)
            for prog in self.progs:
                prog['faceMask'].value = MASK_UNIT
                prog['maskGain'].value = float(video.get('alpha', 1.0))
        if self.adapt:
            for key, unit in ADAPT_UNITS.items():
                self.adapt['tex'][key].use(unit)
                for prog in self.progs:
                    prog[key].value = unit
        if self.online:
            for key, unit in ONLINE_UNITS.items():
                self.online['tex'][key].use(unit)
                for prog in self.progs:
                    prog[key].value = unit
        if self.wm:
            wm = self.wm
            for unit, (key, img) in enumerate((('wmBase', wm['base']), ('wmSet1', wm['sets'][0]),
                                               ('wmSet2', wm['sets'][1]),
                                               ('wmSet3', wm['sets'][2]),
                                               ('wmMask', wm['mask'])), start=1):
                t = np.ascontiguousarray(img[::-1].astype('f4'))
                gt = self.ctx.texture((t.shape[1], t.shape[0]), 3, t.tobytes(), dtype='f4')
                gt.filter = (moderngl.LINEAR, moderngl.LINEAR)
                gt.use(unit)
                for prog in self.progs:
                    prog[key].value = unit
                wm.setdefault('gl', []).append(gt)
            pad = lambda xs, dt: np.array(list(xs) + [0] * (WM_MAX_MAPS - len(xs)), dt).tobytes()
            sel = np.zeros((WM_MAX_MAPS, 3), 'f4')
            for k, m in enumerate(wm['maps']):
                sel[k, m['channel']] = 1.0
            for prog in self.progs:
                prog['wmCount'].value = len(wm['maps'])
                prog['wmSetIdx'].write(pad([m['set'] for m in wm['maps']], 'i4'))
                prog['wmSide'].write(pad([m['side'] for m in wm['maps']], 'i4'))
                prog['wmMul'].write(pad([m['multiplier'] for m in wm['maps']], 'f4'))
                prog['wmRes'].write(pad([m['residual'] for m in wm['maps']], 'f4'))
                prog['wmMax'].write(pad([m['max'] for m in wm['maps']], 'f4'))
                prog['wmSel'].write(sel.tobytes())
        self.Ws, self.Hs = Ws, Hs
        self.geo_progs = self.progs + ([self.blur['prog']] if self.blur else []) \
            + ([self.occluder['prog']] if self.occluder else [])
        for prog in self.geo_progs:
            prog['fx'].value = self.focal; prog['fy'].value = self.focal
            prog['W'].value = float(Ws);   prog['H'].value = float(Hs)
            prog['near'].value = 1.0;      prog['far'].value = 200.0
            prog['morphTex'].value = MORPH_UNIT
        self._set_origin((0, 0))
        # readback ring: frame i is read into its own pixel buffer while i+1.. are drawn
        nbytes = self.RW * self.RH * 3
        self.ring = [dict(pbo=self.ctx.buffer(reserve=nbytes), query=self.ctx.query(time=True),
                          meta=None) for _ in range(self.NRING)]
        self.inflight = []
        self.gpu_ns = []

    def _upload_geometry(self, p):
        """Static vertex/index buffers and the morph-delta texture of one primitive."""
        moderngl = self.moderngl
        p['vbo'] = self.ctx.buffer(np.ascontiguousarray(p['V'].astype('f4')).tobytes())
        p['ibo'] = self.ctx.buffer(np.ascontiguousarray(p['F'].astype('i4')).tobytes())
        p['nidx'] = int(p['F'].size)
        nm = len(p['cols'])
        if nm > MORPH_MAX:
            raise SystemExit(f"{sorted(p['mats'])}: {nm} driven morph targets, at most "
                             f'{MORPH_MAX} supported')
        nv = len(p['V'])
        if nv > self.ctx.info['GL_MAX_TEXTURE_SIZE']:
            raise SystemExit(f"{sorted(p['mats'])}: {nv} vertices, more than one texture row")
        d = (np.ascontiguousarray(p['M'][:nm].astype('f4')) if nm
             else np.zeros((1, nv, 3), 'f4'))
        p['mtex'] = self.ctx.texture((nv, max(nm, 1)), 3, d.tobytes(), dtype='f4')
        p['mtex'].filter = (moderngl.NEAREST, moderngl.NEAREST)

    def _plan_crops(self):
        """--video: the box the avatar is drawn in, per frame. Its size is fixed for the
        clip (the largest box the head needs at any tracked pose), its origin follows the
        head. The head's extent bounds every vertex at every weight this clip reaches
        (`video['wmax']`, per channel, plus the offsets): |delta| x max |weight|, summed over
        the channels, around the neutral vertex. So the box never clips the head."""
        v = self.video
        n = len(v['R'])
        if not v['crop']:
            self.box = None
            self.crop, self.origins = (self.W, self.H), np.zeros((n, 2), np.int64)
            return
        allp = self.prims + ([self.occluder] if self.occluder else [])
        wmax = np.abs(np.asarray(v['wmax'], np.float32)) + np.abs(self.offset_cols)
        los, his = [], []
        for p in allp:
            reach = (np.tensordot(wmax[p['cols']], np.abs(p['M']), axes=(0, 0))
                     if p['cols'] else 0.0)
            los.append((p['V'] - reach).min(0)); his.append((p['V'] + reach).max(0))
        lo, hi = np.min(los, axis=0), np.max(his, axis=0)
        corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1])
                            for z in (lo[2], hi[2])], np.float64)
        self.box = dict(corners=corners, f=self.H / (2 * np.tan(np.deg2rad(v['fov'] / 2))))
        x0, x1, y0, y1 = self._extent(v['R'], v['t'])
        snap = lambda a: int(np.ceil(a / CROP_SNAP) * CROP_SNAP)
        k = float(v.get('box_scale', 1.0))      # live tracking: a margin over the planning pose
        cw = min(snap((x1 - x0).max() * k + 2 * CROP_PAD + CROP_SNAP), snap(self.W))
        ch = min(snap((y1 - y0).max() * k + 2 * CROP_PAD + CROP_SNAP), snap(self.H))
        cw, ch = min(cw, self.W), min(ch, self.H)
        self.crop = (int(cw), int(ch))
        self.origins = self._origins(v['R'], v['t'])

    def _extent(self, R, t):
        """Per pose (R (n, 3, 3), t (n, 3)): the screen extent x0, x1, y0, y1 of the head's
        bounding box."""
        b = self.box
        cam = np.einsum('nij,kj->nki', R, b['corners']) + t[:, None, :]
        Z = np.maximum(cam[..., 2], 1e-6)
        px = b['f'] * cam[..., 0] / Z + self.W / 2.0
        py = b['f'] * cam[..., 1] / Z + self.H / 2.0
        return px.min(1), px.max(1), py.min(1), py.max(1)

    def _origins(self, R, t):
        """Per pose: the face box's top-left, the box centred on the head, snapped to
        CROP_SNAP and kept inside the frame. The size is the clip's (`_plan_crops`)."""
        if self.box is None:
            return np.zeros((len(R), 2), np.int64)
        cw, ch = self.crop
        x0, x1, y0, y1 = self._extent(R, t)
        ox = np.floor(((x0 + x1) / 2 - cw / 2) / CROP_SNAP) * CROP_SNAP
        oy = np.floor(((y0 + y1) / 2 - ch / 2) / CROP_SNAP) * CROP_SNAP
        ox = np.clip(ox, 0, self.W - cw).astype(np.int64)
        oy = np.clip(oy, 0, self.H - ch).astype(np.int64)
        return np.stack([ox, oy], 1)

    def _set_origin(self, origin):
        """The box's top-left in the video frame: the principal point moves by it, so the
        projection is the full frame's, cut to the box."""
        x0, y0 = origin
        cx = (self.W / 2.0 - x0) * self.SS
        cy = (self.H / 2.0 - y0) * self.SS
        for prog in self.geo_progs:
            prog['cx'].value = cx; prog['cy'].value = cy

    def _init_lighting(self, cfg, channel_names):
        """The lit program, each primitive's glTF material, and the lights carried into
        this camera's frame (`camera_lights`). Called once the unlit VAOs exist."""
        cv2, moderngl, root = self.cv2, self.moderngl, self.gltf.parent
        lcfg = cfg['lighting']
        if self.video:
            # The tracked pose IS the engine's head pose (trans = V_T @ [R | t]), so the
            # engine's lights reach this camera by V_T alone, whatever the head does.
            lights = camera_lights({**lcfg, 'engineHeadPose': np.eye(4)}, V_T[:3, :3])
        else:
            lights = camera_lights(lcfg, cv2.Rodrigues(self.rvec)[0])
        prog = self.ctx.program(vertex_shader=with_defines(VERT_GLSL, 'LIT', *self.defs),
                                fragment_shader=with_defines(FRAG_LIT_GLSL, *self.defs))
        bgr = lambda c: np.asarray(c, np.float32)[::-1]
        pad3 = lambda xs, n: np.array(list(xs) + [[0, 0, 0]] * (n - len(xs)), 'f4').tobytes()
        prog['nDir'].value = len(lights['dir'])
        prog['dirL'].write(pad3([L['L'] for L in lights['dir']], MAX_DIR_LIGHTS))
        prog['dirC'].write(pad3([bgr(L['color']) for L in lights['dir']], MAX_DIR_LIGHTS))
        prog['nHemi'].value = len(lights['hemi'])
        prog['hemiUp'].write(pad3([L['up'] for L in lights['hemi']], MAX_HEMI_LIGHTS))
        prog['hemiSky'].write(pad3([bgr(L['sky']) for L in lights['hemi']], MAX_HEMI_LIGHTS))
        prog['hemiGnd'].write(pad3([bgr(L['ground']) for L in lights['hemi']], MAX_HEMI_LIGHTS))
        prog['ambient'].value = tuple(float(x) for x in bgr(lights['ambient']))

        cache = {}

        def gl_tex(uri, rgb=False):
            if (uri, rgb) not in cache:
                img = cv2.imread(str(root / unquote(uri)), cv2.IMREAD_COLOR)
                if img is None:
                    raise SystemExit(f'--light: texture not in the bundle: {uri}')
                if rgb:
                    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                t = np.ascontiguousarray(img[::-1])
                g = self.ctx.texture((t.shape[1], t.shape[0]), 3, t.tobytes())
                g.filter = (moderngl.LINEAR, moderngl.LINEAR)
                cache[uri, rgb] = g
            return cache[uri, rgb]

        for p in self.prims:
            if p['N'] is None:
                raise SystemExit(f"--light: the {sorted(p['mats'])} primitives carry no NORMAL")
            m = load_material(self.gltf, p['mats'], channel_names)
            self.overrides_skipped += apply_material_overrides(m, self.material_overrides)
            p['mat'] = m
            p['lit_tex'] = dict(emisTex=m['emissive_tex'] and gl_tex(m['emissive_tex']),
                                specTex=m['spec_tex'] and gl_tex(m['spec_tex']),
                                mrTex=m['mr_tex'] and gl_tex(m['mr_tex']),
                                nrmTex=m['normal_tex'] and gl_tex(m['normal_tex'], rgb=True))
            p['lit_uni'] = dict(
                baseFactor=tuple(float(x) for x in bgr(m['base'])),
                emisFactor=tuple(float(x) for x in bgr(m['emissive'])),
                specColor=tuple(float(x) for x in bgr(m['spec_color'])),
                dielectricF0=((m['ior'] - 1.0) / (m['ior'] + 1.0)) ** 2,
                specIntensity=float(m['spec_intensity']),
                roughFactor=float(m['roughness']), metalFactor=float(m['metallic']),
                normalScale=float(m['normal_scale']),
                hasEmis=int(m['emissive_tex'] is not None), hasSpec=int(m['spec_tex'] is not None),
                hasMR=int(m['mr_tex'] is not None), hasNrm=int(m['normal_tex'] is not None))
            p['nbuf'] = self.ctx.buffer(np.ascontiguousarray(p['N'].astype('f4')).tobytes())
            p['lit_vao'] = self.ctx.vertex_array(
                prog, [(p['vbo'], '3f', 'in_pos'), (p['uvbuf'], '2f', 'in_uv'),
                       (p['nbuf'], '3f', 'in_nrm')] + self._adapt_attr(p),
                index_buffer=p['ibo'], index_element_size=4)

        # a2c/teeth.ts: the tint goes on the mesh Speech.TeethMeshName names (three.js names
        # a glTF mesh's primitives mesh_<m>, mesh_<m>_1, ...), MouthMat when it names none
        t = lcfg['teeth']
        w = t['mouthOpenWeights']
        return dict(prog=prog, lights=lights, teeth=t,
                    teeth_prim=teeth_primitive(self.prims, t, self.gltf, self.notes),
                    open_cols=[(channel_names.index(n), float(k)) for n, k in w.items()
                               if n in channel_names],
                    open_absent=[n for n in w if n not in channel_names],
                    extent=None)

    def _init_adaptive(self, ad):
        """--adaptive: the three gain maps as float textures (BGR, rows flipped as every
        texture here; no mipmaps, linear, clamped, no sRGB: they are data), and each face
        primitive's smoothed lighting normal (adaptive.light_normals)."""
        moderngl = self.moderngl
        adaptive_mod.check_no_texture_transform(self.gltf, FACE_MATS)
        tex = {}
        for key, name in (('adaptMean', 'mean'), ('adaptBasis0', 'basis0'),
                          ('adaptBasis1', 'basis1')):
            m = np.ascontiguousarray(ad['maps'][name][..., ::-1][::-1].astype('f4'))
            t = self.ctx.texture((m.shape[1], m.shape[0]), 3, m.tobytes(), dtype='f4')
            t.filter = (moderngl.LINEAR, moderngl.LINEAR)
            t.repeat_x = t.repeat_y = False
            tex[key] = t
        fallback = {}
        for p in self.face_prims:
            p['lnrm'], fallback[p['role']] = adaptive_mod.light_normals(
                p['U'], p['N'], ad['maps']['normals'])
        return dict(ad, tex=tex, fallback=fallback,
                    gain=adaptive_mod.Gain(ad['ac'], ad['has'], ad['fps']))

    def _init_online(self, opts, fov):
        """--online-light: the fit (online_light.OnlineLight) on the face texture and mask as
        drawn here, in this camera, and its two float textures: the frame's log gain (RG x RG)
        and the under-lip correction (S x S), both zero until the first frame."""
        from .online_light import OnlineLight
        moderngl = self.moderngl
        if not self.video:
            raise SystemExit('--online-light needs --video: it is fitted from the video frames')
        skin = next(p for p in self.prims if p['role'] == 'skin')
        f = self.H / (2 * np.tan(np.deg2rad(fov / 2)))
        K = np.array([[f, 0, self.W / 2.0], [0, f, self.H / 2.0], [0, 0, 1.0]])
        fit = OnlineLight(self.gltf, skin['T'], self.video['mask'], K)
        tex = {}
        for key, n in (('onlineGain', fit.RG), ('onlineFix', fit.S)):
            t = self.ctx.texture((n, n), 3, np.zeros((n, n, 3), 'f4').tobytes(), dtype='f4')
            t.filter = (moderngl.LINEAR, moderngl.LINEAR)
            t.repeat_x = t.repeat_y = False
            tex[key] = t
        return dict(fit=fit, tex=tex, underlip=bool(opts.get('underlip', True)), n_fine=0,
                    frames=0, ms=[])

    def _init_live(self, opts, fov, channel_names):
        """--online-texture and --jaw-warp: the texture builder over this bundle's face texture
        (the fill for texels not seen yet) and mask, and the warp on the skin primitive."""
        from .online_light import SKIN, load_morph, load_prims
        out = dict(n_gated=0, every=int(opts.get('tex_every', 3)), warm=int(opts.get('tex_warm', 20)),
                   tex=None, warp=None, tex_ms=[], warp_ms=[], hidden=0)
        f = self.H / (2 * np.tan(np.deg2rad(fov / 2)))
        K = np.array([[f, 0, self.W / 2.0], [0, f, self.H / 2.0], [0, 0, 1.0]])
        skin = next(p for p in self.prims if p['role'] == 'skin')
        if opts.get('texture'):
            from .online_texture import OnlineTexture
            out['tex'] = OnlineTexture(self.gltf, skin['T'], self.video['mask'], K)
            # the colour fit works against the online texture from the first frame on (before
            # anything is seen it is the fill), so the two stay in one frame
            self._fit_texture(out['tex'])
        if opts.get('jaw_warp') is not None:
            from .jawwarp import JawWarp
            V, F, _ = load_prims(self.gltf, SKIN)
            V0 = load_prim(self.gltf, skin['mats'], channel_names, skin['mesh'])[0]  # the renderer's skin, before offsets
            if V.shape != V0.shape or not np.allclose(V, V0, atol=1e-6):
                raise SystemExit('--jaw-warp: the skin primitive is laid out differently here')
            out['warp'] = JawWarp(V, load_morph(self.gltf, SKIN, 'jawOpen'), F, K,
                                  gain=float(opts['jaw_warp']))
            out['skin'] = skin
        return out

    def _fit_texture(self, ot):
        """The colour fit's texture samples from the online texture `ot`."""
        import torch
        L = self.online['fit']
        L.Ts = torch.nn.functional.grid_sample(ot.tex[None], (L.uvs * 2 - 1)[None, None],
                                               align_corners=True)[0, :, 0].T.contiguous()

    def _write_face_texture(self):
        """The online texture (linear, St x St) into every face texture, at its own size,
        encoded sRGB 8-bit as the bundle's are; and into the light fit's texture samples."""
        import torch
        F = torch.nn.functional
        ot = self.live['tex']
        self._fit_texture(ot)
        x = ot.tex.clamp(0, 1)
        enc = torch.where(x <= 0.0031308, x * 12.92, 1.055 * x.clamp_min(1e-12) ** (1 / 2.4) - 0.055)
        if 'targets' not in self.live:          # every GL texture the face is drawn from
            targets = {}
            for p in self.face_prims:
                lit = [p['lit_tex']['emisTex']] if self.lit and p['lit_tex'].get('emisTex') else []
                for t in [p['tex']] + lit:
                    targets[id(t)] = t
            self.live['targets'] = list(targets.values())
        for t in self.live['targets']:
            w, h = t.size
            img = enc if (h, w) == tuple(enc.shape[1:]) else F.interpolate(
                enc[None], (h, w), mode='bilinear', align_corners=True)[0]
            u8 = (img * 255 + 0.5).clamp(0, 255).byte().permute(1, 2, 0).flip(0)
            t.write(np.ascontiguousarray(u8.cpu().numpy()).tobytes())

    def _live_frame(self, frame, pose, origin, jaw, visible, weights):
        """Live dubbing, once per video frame before it is drawn: the colour fit, the online
        texture, the jaw warp (in place, on the face box of `frame`). Returns whether the avatar
        is drawn on this frame."""
        import time
        import torch
        lv = self.live
        # the fit and the texture read the face's own box: the face and lips at this pose and jaw
        # opening, 4 px around (the prototype's crop, so both see the same samples)
        x0, y0, x1, y1 = self._fit_box(pose, jaw or 0.0)
        crop = torch.from_numpy(np.ascontiguousarray(frame[y0:y1, x0:x1])).to('cuda')
        g = (self._online_step(crop, pose, (x0, y0), jaw, learn=visible and jaw is not None)
             if self.online else None)
        if lv is None:
            return visible
        if lv['tex'] is not None and visible:
            t0 = time.perf_counter()
            lv['n_gated'] += 1
            ot = lv['tex']
            if ot.n_upd == 0 or lv['n_gated'] % lv['every'] == 0:
                if ot.step(crop, pose[0], pose[1], jaw or 0.0, g, (x0, y0)):
                    self._write_face_texture()
                    lv['tex_ms'].append((time.perf_counter() - t0) * 1000.0)
                if ot.n_upd and ot.n_frames % 120 == 0 and not ot.settled:
                    ot.coverage()
        show = visible and (lv['tex'] is None
                            or (lv['tex'].n_upd > 0 and lv['n_gated'] >= lv['warm']))
        return show

    def _jaw_warp(self, frame, pose, origin, jaw, weights):
        """Her real jaw moved to the avatar's, on this output frame's face box, in place."""
        import time
        lv = self.live
        t0 = time.perf_counter()
        morphed = lambda p: p['V'] + (np.tensordot(weights[p['cols']], p['M'], axes=(0, 0))
                                      if p['cols'] else 0.0)
        V_av = morphed(lv['skin'])
        # the warped box: the avatar's face and lips at this pose and mouth, 8 px around, kept
        # inside the face box the composite reads (the prototype's crop)
        R, tv = np.asarray(pose[0]), np.asarray(pose[1])
        pc = np.concatenate([morphed(p) for p in self.face_prims]) @ R.T + tv
        f = self.live['warp'].K
        P = pc[:, :2] / pc[:, 2:] * [f[0, 0], f[1, 1]] + f[:2, 2]
        ox, oy = origin
        cw, ch = self.crop
        x0 = max(int(np.floor(P[:, 0].min())) - 8, ox)
        y0 = max(int(np.floor(P[:, 1].min())) - 8, oy)
        x1 = min(int(np.ceil(P[:, 0].max())) + 8, ox + cw)
        y1 = min(int(np.ceil(P[:, 1].max())) + 8, oy + ch)
        if x1 > x0 and y1 > y0:
            frame[y0:y1, x0:x1] = lv['warp'](frame, V_av, R, tv, jaw or 0.0, (x0, y0, x1, y1))
        lv['warp_ms'].append((time.perf_counter() - t0) * 1000.0)

    def _fit_box(self, pose, jaw):
        """(x0, y0, x1, y1): the face and lips projected at this pose and jaw opening, 4 px
        around, inside the frame."""
        f = self.online['fit'] if self.online else None
        if f is None:
            x0, y0 = (int(v) for v in self._origins(np.asarray(pose[0])[None],
                                                     np.asarray(pose[1])[None])[0])
            return x0, y0, x0 + self.crop[0], y0 + self.crop[1]
        if 'VL' not in self.online:
            self.online['VL'], self.online['DL'] = f.V.cpu().numpy(), f.D.cpu().numpy()
            self.online['K'] = f.K.cpu().numpy()
        o, K = self.online, self.online['K']
        pc = (o['VL'] + jaw * o['DL']) @ np.asarray(pose[0]).T + np.asarray(pose[1])
        P = pc[:, :2] / pc[:, 2:] * [K[0, 0], K[1, 1]] + K[:2, 2]
        x0 = min(max(int(P[:, 0].min()) - 4, 0), self.W - 1)
        y0 = min(max(int(P[:, 1].min()) - 4, 0), self.H - 1)
        x1 = max(min(int(P[:, 0].max()) + 5, self.W), x0 + 1)
        y1 = max(min(int(P[:, 1].max()) + 5, self.H), y0 + 1)
        return x0, y0, x1, y1

    def _online_step(self, crop, pose, origin, jaw, learn=True):
        """Fit this video frame's gain from the face's region of it (`crop`, uint8 on the GPU,
        at `origin`) and upload it. `jaw`: her jaw opening (None: unknown, fitted as closed);
        `learn`: the under-lip correction may learn (her face confidently seen with a known jaw
        opening). Returns the gain (RG, RG, 3) on the GPU."""
        import time
        o = self.online
        t0 = time.perf_counter()
        x0, y0 = origin
        g = o['fit'].step(crop, pose[0], pose[1], jaw=0.0 if jaw is None else jaw, off=(x0, y0),
                          learn=o['underlip'] and learn)
        self.last_gain = g.cpu().numpy()
        G = np.ascontiguousarray(self.last_gain[::-1], 'f4')
        o['tex']['onlineGain'].write(G.tobytes())
        if o['fit'].n_fine != o['n_fine']:            # the under-lip correction moved
            o['n_fine'] = o['fit'].n_fine
            C = np.ascontiguousarray(o['fit'].correction()[::-1], 'f4')
            o['tex']['onlineFix'].write(C.tobytes())
        o['frames'] += 1
        o['ms'].append((time.perf_counter() - t0) * 1000.0)
        return g

    def _adapt_attr(self, p):
        """The in_lnrm attribute of `p` (zeros off the face, where adaptOn is 0)."""
        if not self.adapt:
            return []
        if 'lnrm_buf' not in p:
            n = p.get('lnrm')
            if n is None:
                n = np.zeros((len(p['V']), 3), np.float32)
            p['lnrm_buf'] = self.ctx.buffer(np.ascontiguousarray(n, 'f4').tobytes())
        return [(p['lnrm_buf'], '3f', 'in_lnrm')]

    def _reframe(self, r, face_verts):
        """Put a differently-proportioned head where the reference head was.

        `rvec`/`tvec` are one fixed pose, measured on the rig the config was captured
        with. Another avatar's mesh sits at its own scale and origin, so the same pose
        frames it differently — a few percent for a sibling of that rig, arbitrarily far
        off for anything else. `render.frameRef` records the reference head's own neutral
        bbox so the pose can be carried across: angular size is height/z, so scaling the
        whole camera-space position by the height ratio holds the framing while the
        re-centring holds the position. A mesh matching the reference is left untouched,
        so the rig the config was captured on renders bit-identically to before."""
        ref = r.get('frameRef')
        if not ref:
            return
        lo, hi = face_verts.min(0), face_verts.max(0)
        centre = ((lo + hi) / 2.0).astype(np.float64)
        s = float(hi[1] - lo[1]) / float(ref['height'])
        ref_centre = np.asarray(ref['center'], np.float64)
        if abs(s - 1.0) < 1e-6 and float(np.abs(centre - ref_centre).max()) < 1e-6:
            return
        R = self.cv2.Rodrigues(self.rvec)[0]
        ref_cam = R @ ref_centre + self.tvec
        self.tvec = (s * ref_cam - R @ centre).astype(np.float32)
        self.frame_scale = s

    def _apply_offsets(self, offsets, channel_names):
        """`Scenes.<s>.Face.OffsetBlendshapes`: morph weights the engine holds constantly
        on top of the per-frame ones (mouthClose, the teeth placement). A target that no
        channel drives is baked into the base vertices once. One that a channel does drive
        is added to that channel's weight every frame, since the offset sits on top of it.
        A name that is not a morph target on this mesh is reported, not guessed at."""
        self.offsets_applied, self.offsets_missing = {}, []
        self.offset_cols = np.zeros(len(channel_names), np.float32)
        if not offsets:
            return
        _, _, _, _, all_names, _, _ = load_prim(self.gltf, FACE_MATS, channel_names)
        for name, v in offsets.items():
            v = float(v)
            if name in channel_names:
                self.offset_cols[channel_names.index(name)] += v
                self.offsets_applied[name] = v
            elif name in all_names:
                self.offsets_applied[name] = v
            else:
                self.offsets_missing.append(name)
        baked = {n: v for n, v in self.offsets_applied.items() if n not in channel_names}
        if not baked:
            return
        for p in self.prims + ([self.blur['prim']] if self.blur else []):
            _, _, _, M, names, _, _ = load_prim(self.gltf, p['mats'], channel_names, p['mesh'])
            n2i = {n: i for i, n in enumerate(names)}
            for n, v in baked.items():
                if n in n2i:
                    p['V'] = (p['V'] + v * M[n2i[n]]).astype(np.float32)

    def _init_blur(self, Ws, Hs):
        moderngl, b = self.moderngl, self.blur
        prog = self.ctx.program(vertex_shader=VERT_BLUR_GLSL, fragment_shader=FRAG_BLUR_GLSL)
        p = b['prim']
        self._upload_geometry(p)
        p['vao'] = self.ctx.vertex_array(prog, [(p['vbo'], '3f', 'in_pos')],
                                         index_buffer=p['ibo'], index_element_size=4)
        # the transmission render target: the opaque pass, LINEAR, at the output size, with
        # a mip chain (three.js: HalfFloat, LinearMipmapLinear, clamp to edge). Under --video
        # it covers the face's box only; its texels are still output pixels, so the blur's
        # mip level (from the output width, tsmWidth) samples the same footprint.
        cap = self.ctx.texture((Ws, Hs), 4, dtype='f2')
        cap.filter = (moderngl.NEAREST, moderngl.NEAREST)
        b['cap_fbo'] = self.ctx.framebuffer(color_attachments=[cap],
                                            depth_attachment=self.ctx.depth_renderbuffer((Ws, Hs)))
        b['cap'] = cap
        if self.SS > 1:
            tsm = self.ctx.texture((self.RW, self.RH), 4, dtype='f2')
            b['tsm_fbo'] = self.ctx.framebuffer(color_attachments=[tsm])
        else:
            tsm = cap
        tsm.repeat_x = tsm.repeat_y = False
        b['tsm'] = tsm
        prog['tsm'].value = 10
        prog['tsmWidth'].value = float(self.W)
        prog['roughness'].value = float(b['roughness'])
        prog['ior'].value = float(b['ior'])
        prog['transmission'].value = float(b['transmission'])
        prog['opacity'].value = float(b['opacity'])
        prog['fbSize'].value = (float(Ws), float(Hs))
        b['prog'] = prog

    def _morph(self, p, prog, weights):
        """This primitive's morph deltas and weights, for `prog`'s vertex shader."""
        p['mtex'].use(MORPH_UNIT)
        nm = len(p['cols'])
        prog['morphN'].value = nm
        if 'appearanceOpening' in prog:
            prog['appearanceOpening'].value=self.appearance_opening
            offsets=np.zeros(MORPH_MAX,'f4');offsets[:nm]=self.offset_cols[p['cols']]
            prog['appearanceOffsets'].write(offsets.tobytes())
        if nm:
            w = np.zeros(MORPH_MAX, 'f4')
            w[:nm] = weights[p['cols']]
            prog['morphW'].write(w.tobytes())

    def _draw(self, p, prog, weights, teeth, lin, mask=False):
        moderngl = self.moderngl
        self._morph(p, prog, weights)
        p['tex'].use(0); prog['tex'].value = 0
        prog['linOut'].value = int(lin)
        prog['maskOn'].value = int(mask)
        if self.adapt:
            prog['adaptOn'].value = int(p['role'] in ('opaque', 'skin'))
        if self.online:
            prog['onlineOn'].value = int(p['role'] in ('opaque', 'skin'))
        wm_on = self.wm is not None and p['role'] in ('opaque', 'skin')
        prog['wmOn'].value = int(wm_on)
        if wm_on:
            vals = [float(weights[m['col']]) for m in self.wm['maps']]
            prog['wmVal'].write(np.array(vals + [0.0] * (WM_MAX_MAPS - len(vals)),
                                         'f4').tobytes())
        if not self.lit:
            if 'appearanceRole' in prog:
                prog['appearanceRole'].value={'mouth':1,'bag':2}.get(p['role'],0)
                palette=self.appearance_palette
                names=('teeth','tissue','cavity')
                prog['appearanceValid'].value=tuple(float(self.appearance_weights.get(name,1.)) if name in palette else 0. for name in names)
                for name,key in zip(names,('appearanceTeeth','appearanceTissue','appearanceCavity')):
                    prog[key].value=tuple(palette.get(name,(0.,0.,0.)))
                if palette and p['role'] in ('mouth','bag') and 'appearance_reference' not in p:
                    from .mouth_material import material_reference
                    p['appearance_reference']=material_reference(p['T'],p['role'])
                prog['appearanceReference'].value=p.get('appearance_reference',(.65,.35,.08))
                prog['appearanceContrast'].value=self.appearance_contrast
                prog['appearanceMix'].value=self.appearance_mix
            prog['mouthShadeOn'].value = int(p['role'] == 'mouth' and (self.mouth_highlight_gain != (1., 1., 1.) or self.mouth_shadow_fill != (0., 0., 0.)))
            prog['mouthHighlightGain'].value = self.mouth_highlight_gain
            prog['mouthShadowFill'].value = self.mouth_shadow_fill
            prog['texSize'].value = (float(p['T'].shape[1]), float(p['T'].shape[0]))
            p['vao'].render(moderngl.TRIANGLES, vertices=p['nidx'])
            return
        for unit, (k, t) in enumerate(p['lit_tex'].items(), start=6):      # 1-5 are WM
            if t is not None:
                t.use(unit); prog[k].value = unit
        for k, v in p['lit_uni'].items():
            prog[k].value = v
        if p is self.lit['teeth_prim']:              # material.color is replaced by the tint
            prog['baseFactor'].value = tuple(float(x) for x in teeth[::-1])       # BGR
        p['lit_vao'].render(moderngl.TRIANGLES, vertices=p['nidx'])

    def _draw_occluder(self, weights):
        """MouthBagOccluder: double-sided, depth only (three.js colorWrite false)."""
        moderngl, o = self.moderngl, self.occluder
        self._morph(o, o['prog'], weights)
        self.ctx.disable(moderngl.CULL_FACE)
        self.ctx.enable(moderngl.BLEND)
        self.ctx.blend_func = moderngl.ZERO, moderngl.ONE         # colour untouched
        o['vao'].render(moderngl.TRIANGLES, vertices=o['nidx'])
        self.ctx.disable(moderngl.BLEND)
        self.ctx.enable(moderngl.CULL_FACE)

    def submit(self, weights, pose=None, index=0, tag=None, frame=None, new_video_frame=True,
               ac=None, by_pose=False, jaw=None, visible=True):
        """Draw one frame, in three.js's order: the opaque list, then (with a BlurMat) the
        transmission capture of that list and the transmissive object, then the transparent
        list (the skin, when the face has a mask). Its pixels are read back asynchronously;
        `collect` returns them, oldest first. `pose` = (R, t) replaces the configured pose
        (--video, with `index` the frame, for the face box, and `frame` the video frame the
        box is laid over); `tag` comes back with the frame. `new_video_frame` False (an output
        frame showing the same video frame as the last) keeps the adaptive colour where it
        was: the client steps it once per video frame. `by_pose` (stream mode): the face box's
        origin comes from `pose` and the adaptive colour from `ac`, not from the tracking at
        `index`, so a pose from any source works. `jaw` is her own jawOpen in the video frame,
        for --online-light; None (unknown) fits as closed and learns no under-lip correction.
        `visible` False (live tracking found no confident face): no avatar, the frame as it is."""
        cv2, moderngl = self.cv2, self.moderngl
        if len(self.inflight) == self.NRING:
            raise RuntimeError('submit: ring full, collect first')
        slot = self.ring[next(i for i in range(self.NRING)
                              if all(self.ring[i] is not s for s in self.inflight))]
        # the channel values, before the offsets, are what the teeth tint reads
        teeth = teeth_colour(self.lit, weights) if self.lit else None
        weights = np.asarray(weights, np.float32) + self.offset_cols
        if pose is None:
            R, tv = cv2.Rodrigues(self.rvec)[0].astype(np.float32), self.tvec
        else:
            R, tv = np.asarray(pose[0], np.float32), np.asarray(pose[1], np.float32)
        if not self.video:
            origin = (0, 0)
        elif by_pose:                           # the pose as given (float64), as planned
            origin = tuple(int(x) for x in self._origins(np.asarray(pose[0])[None],
                                                         np.asarray(pose[1])[None])[0])
        else:
            origin = tuple(int(x) for x in self.origins[index])
        if self.video:
            self._set_origin(origin)
        prog = self.lit['prog'] if self.lit else self.prog
        progs = [prog] + ([self.blur['prog']] if self.blur else []) \
            + ([self.occluder['prog']] if self.occluder else [])
        for pr in progs:
            pr['R'].write(np.ascontiguousarray(R.T).tobytes())     # GLSL mat3 is column-major
            pr['tv'].value = tuple(float(x) for x in tv)
        show = visible
        if (self.online or self.live) and frame is not None and pose is not None:
            if new_video_frame or not hasattr(self, '_show'):   # once per video frame, before drawing
                self._show = self._live_frame(frame, pose, origin, jaw, visible, weights)
            show = self._show
            if self.live is not None:
                self.live['hidden'] += not show
                if show and self.live['warp'] is not None:
                    self._jaw_warp(frame, pose, origin, jaw, weights)
        self.avatar_drawn = getattr(self, 'avatar_drawn', False) or show
        if self.adapt:                          # once per video frame, in order (the ease)
            if new_video_frame or 'last' not in self.adapt:
                g = self.adapt['gain']
                self.adapt['last'] = g.step_ac(ac, R) if by_pose else g.step(index, R)
            a, B, w = self.adapt['last']
            prog['adaptA'].value = tuple(float(x) for x in a)
            prog['adaptB'].write(np.ascontiguousarray(B.T, 'f4').tobytes())   # column-major
            prog['adaptW'].value = tuple(float(x) for x in w)
        # the transparent list: the skin when the face has a mask; under --face-only the lips
        # too, as mesh_tracking_rendering.py masks every face-texture primitive
        see_through = ('skin', 'opaque') if self.face_only else ('skin',)
        late = [p for p in self.prims if self.skin_transparent and p['role'] in see_through]
        opaque = [p for p in self.prims if not any(p is q for q in late)]
        # three.js NormalBlending: straight colour, alpha accumulated as coverage
        blend = (moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA,
                 moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA)

        slot['query'].__enter__()
        self.ctx.enable(moderngl.CULL_FACE)
        b = self.blur
        if b and show:
            # renderTransmissionPass: the opaque list into the (linear) transmission target
            b['cap_fbo'].use(); self.ctx.enable(moderngl.DEPTH_TEST)
            bg = float(np.where(self.bg <= 0.04045, self.bg / 12.92,
                                ((self.bg + 0.055) / 1.055) ** 2.4))
            b['cap_fbo'].clear(bg, bg, bg, 1.0, depth=1.0)
            if self.occluder:
                self._draw_occluder(weights)
            for p in opaque:
                self._draw(p, prog, weights, teeth, lin=True)
            if self.SS > 1:                     # to the output size, like the drawing buffer
                b['tsm_fbo'].use(); self.ctx.disable(moderngl.DEPTH_TEST)
                b['cap'].use(0); self.down['src'].value = 0
                self.quad.render(moderngl.TRIANGLES, vertices=3)
            b['tsm'].build_mipmaps()
            b['tsm'].filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)

        self.fbo.use(); self.ctx.enable(moderngl.DEPTH_TEST)
        if self.video:                          # nothing drawn = alpha 0 = the video
            self.fbo.clear(0.0, 0.0, 0.0, 0.0, depth=1.0)
        else:
            self.fbo.clear(self.bg, self.bg, self.bg, 1.0, depth=1.0)
        if self.occluder and show:
            self._draw_occluder(weights)
        for p in (opaque if show else []):
            self._draw(p, prog, weights, teeth, lin=False)
        if b and show:                          # the transmissive list
            self.ctx.enable(moderngl.BLEND)
            self.ctx.blend_func = blend
            b['tsm'].use(10)
            self._morph(b['prim'], b['prog'], weights)
            b['prim']['vao'].render(moderngl.TRIANGLES, vertices=b['prim']['nidx'])
            self.ctx.disable(moderngl.BLEND)
        if late and show:                       # the transparent list
            if self.video:
                self.ctx.enable(moderngl.BLEND)
                self.ctx.blend_func = blend
            for p in late:
                self._draw(p, prog, weights, teeth, lin=False, mask=bool(self.video))
            self.ctx.disable(moderngl.BLEND)
        self.ctx.disable(moderngl.CULL_FACE)
        if self.video:
            x0, y0 = origin
            self.bgtex.write(np.ascontiguousarray(frame[y0:y0 + self.RH, x0:x0 + self.RW]))
            self.bgtex.use(BG_UNIT)
        if self.SS > 1 or self.video:
            self.small.use(); self.ctx.disable(moderngl.DEPTH_TEST)
            self.sstex.use(0); self.down['src'].value = 0
            self.quad.render(moderngl.TRIANGLES, vertices=3)
            src = self.small
        else:
            src = self.fbo
        src.read_into(slot['pbo'], components=3)
        slot['query'].__exit__(None, None, None)
        slot['meta'] = (origin, tag)
        self.inflight.append(slot)

    def collect(self):
        """The oldest submitted frame: (image, origin, tag), BGR, top row first. Under --video
        the image is the face box already laid over the video; `paste` puts it in the frame."""
        slot = self.inflight.pop(0)
        buf = slot['pbo'].read()
        self.gpu_ns.append(slot['query'].elapsed)
        img = self.cv2.flip(np.frombuffer(buf, np.uint8).reshape(self.RH, self.RW, 3), 0)
        origin, tag = slot['meta']
        return img, origin, tag


def _gl_context(moderngl):
    """(context, backend name). EGL first: the GPU without any display or desktop session
    (works over SSH, headless). Where glcontext has no EGL backend (Windows), the platform's
    default standalone context (WGL there), which needs no window either."""
    try:
        return moderngl.create_standalone_context(backend='egl'), 'egl'
    except Exception as e:
        egl_err = e
    try:
        return moderngl.create_standalone_context(), 'default (no EGL here)'
    except Exception as e:
        raise SystemExit(f'no OpenGL context: EGL failed ({egl_err}), and so did the '
                         f'default backend ({e})')


def paste(frame, box, origin):
    """Put the composited face box back into its video frame, in place."""
    x0, y0 = origin
    frame[y0:y0 + box.shape[0], x0:x0 + box.shape[1]] = box
    return frame
