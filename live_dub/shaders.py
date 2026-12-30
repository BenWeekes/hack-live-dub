"""GLSL for the renderer: morph, unlit / lit face, wrinkle maps, face mask, BlurMat, depth only."""

from .lighting import MAX_DIR_LIGHTS, MAX_HEMI_LIGHTS
from .wrinkles import WM_MAX_MAPS


# ===========================================================================================
# Shaders
# ===========================================================================================
#
# Every texture is uploaded as cv2 reads it, BGR, and the framebuffer is read back as BGR,
# so every colour the shaders see (textures, material factors, light colours) is in BGR
# order. Only the normal map is converted to RGB, since its channels are XYZ, not colour.

# Morph targets on the GPU: the deltas of the channels a primitive is driven by sit in a float
# texture (one row per channel, one texel per vertex, read by gl_VertexID, which is the index
# value under indexed drawing), and the per-frame weights are a uniform array.
MORPH_MAX = 64
MORPH_GLSL = '''
uniform sampler2D morphTex; uniform int morphN; uniform float morphW[''' + str(MORPH_MAX) + '''];
#ifdef APPEARANCE_LAB
uniform float appearanceOpening;
uniform float appearanceOffsets[''' + str(MORPH_MAX) + '''];
#endif
vec3 morphed(vec3 p) {
    for (int k = 0; k < morphN; ++k) {
#ifdef APPEARANCE_LAB
        if (appearanceOpening == 1.0) {
            p += morphW[k] * texelFetch(morphTex, ivec2(gl_VertexID, k), 0).xyz;
        } else {
            vec3 d = texelFetch(morphTex, ivec2(gl_VertexID, k), 0).xyz;
            vec3 delta = morphW[k] * d;
            delta.y += (appearanceOpening - 1.0) * (morphW[k] - appearanceOffsets[k]) * d.y;
            p += delta;
        }
#else
        p += morphW[k] * texelFetch(morphTex, ivec2(gl_VertexID, k), 0).xyz;
#endif
    }
    return p;
}
'''

VERT_GLSL = '''
#version 330
uniform mat3 R; uniform vec3 tv;
uniform float fx, fy, cx, cy, W, H, near, far;
in vec3 in_pos; in vec2 in_uv; out vec2 v_uv;
#ifdef LIT
in vec3 in_nrm; out vec3 v_pos; out vec3 v_nrm;
#endif
#ifdef ADAPT
in vec3 in_lnrm; out vec3 v_lnrm;            // adaptive colour: smoothed object-space normal
#endif
''' + MORPH_GLSL + '''
void main() {
    vec3 cam = R * morphed(in_pos) + tv;     // OpenCV camera frame, +Z forward
    float Z = max(cam.z, 1e-6);
    float px = fx * cam.x + cx * Z;          // pixel coords as cv2.projectPoints
    float py = fy * cam.y + cy * Z;
    float xc = 2.0 * px / W - Z;
    float yc = Z - 2.0 * py / H;             // image Y down, NDC Y up
    float zc = ((far + near) / (far - near)) * Z - (2.0 * far * near) / (far - near);
    gl_Position = vec4(xc, yc, zc, Z);       // w = Z keeps UV perspective-correct
    v_uv = in_uv;
#ifdef ADAPT
    v_lnrm = in_lnrm;
#endif
#ifdef LIT
    v_pos = cam;                             // shading happens in this camera frame
    v_nrm = R * in_nrm;                      // the bind normal: the engine's morph targets
#endif                                       // carry no NORMAL, so three.js never morphs it
}'''

# Wrinkle maps ('custom' WrinkleMaps), face only. wmBase and wmSet* hold LINEAR colour,
# decoded before upload so filtering happens in linear space as the engine's sRGB textures
# do; wmMask is raw. Returns the linear emissive colour.
WM_GLSL = '''
uniform int wmOn;
uniform sampler2D wmBase, wmSet1, wmSet2, wmSet3, wmMask;
uniform int wmCount;
uniform int wmSetIdx[''' + str(WM_MAX_MAPS) + '''];
uniform int wmSide[''' + str(WM_MAX_MAPS) + '''];
uniform vec3 wmSel[''' + str(WM_MAX_MAPS) + '''];
uniform float wmMul[''' + str(WM_MAX_MAPS) + '''], wmRes[''' + str(WM_MAX_MAPS) + '''];
uniform float wmMax[''' + str(WM_MAX_MAPS) + '''], wmVal[''' + str(WM_MAX_MAPS) + '''];
// Face.Mask (--video): the skin's alpha, laid out like the base colour texture, as
// vba-preprocess/mesh_tracking_rendering.py samples it (grayscale, same UV)
uniform int maskOn; uniform sampler2D faceMask; uniform float maskGain;   // --alpha
float face_alpha(vec2 uv) { return (maskOn == 1) ? maskGain * texture(faceMask, uv).r : 1.0; }
vec3 enc(vec3 c) {
    c = clamp(c, 0.0, 1.0);
    return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
}
vec3 dec(vec3 c) {
    return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(0.04045, c));
}
// linOut = 1: write LINEAR colour, as three.js does into its transmission render target
// (the BlurMat capture); 0: sRGB, as it does to the canvas.
uniform int linOut;
vec3 wm_emissive(vec2 v_uv, vec2 uv) {
    // trl_preprocess: W_set += min(max, side * max(mul * infl, residual) * mask)
    const float LRD = 0.04;
    float side[3] = float[3](1.0, smoothstep(0.5 - LRD, 0.5 + LRD, v_uv.x),
                             smoothstep(0.5 + LRD, 0.5 - LRD, v_uv.x));
    vec3 m = texture(wmMask, uv).rgb;
    vec3 W = vec3(0.0);
    for (int k = 0; k < wmCount; ++k)
        W[wmSetIdx[k] - 1] += min(wmMax[k], side[wmSide[k]]
            * max(wmMul[k] * wmVal[k], wmRes[k]) * dot(m, wmSel[k]));
    // trl_emissivemap_fragment: unnormalised lerp, as the engine does
    return W.x * texture(wmSet1, uv).rgb + W.y * texture(wmSet2, uv).rgb
         + W.z * texture(wmSet3, uv).rgb
         + (1.0 - (W.x + W.y + W.z)) * texture(wmBase, uv).rgb;
}
'''

# Adaptive face colour (--adaptive; client trl_adaptive_face_pars.glsl, live_dub/adaptive.py):
# exp(a + B n + mean + w0 basis0 + w1 basis1), all BGR, B already holding the head rotation.
# The maps are sampled at the plain UV with linear filtering, as the client samples them at
# vEmissiveMapUv (not with the texel centring the face texture gets here). Compiled in only
# with ADAPT defined, so a run without it builds the same programs as before.
ADAPT_GLSL = '''
#ifdef ADAPT
uniform int adaptOn;                         // 1 on the face primitives
uniform vec3 adaptA; uniform mat3 adaptB; uniform vec2 adaptW;
uniform sampler2D adaptMean, adaptBasis0, adaptBasis1;
in vec3 v_lnrm;
vec3 adapt_gain(vec2 t) {
    if (adaptOn == 0) return vec3(1.0);
    float l2 = dot(v_lnrm, v_lnrm);
    vec3 n = l2 > 1e-8 ? v_lnrm * inversesqrt(l2) : vec3(0.0);
    return exp(adaptA + adaptB * n + texture(adaptMean, t).rgb
               + adaptW.x * texture(adaptBasis0, t).rgb + adaptW.y * texture(adaptBasis1, t).rgb);
}
#endif
'''


# Online face colour (--online-light, live dubbing; live_dub/online_light.py): the face's
# linear colour times exp(the frame's fitted log gain + the under-lip correction), both laid out
# like the face texture (BGR, rows flipped as every texture here).
ONLINE_GLSL = '''
#ifdef ONLINE
uniform int onlineOn;                        // 1 on the face primitives
uniform sampler2D onlineGain, onlineFix;
vec3 online_gain(vec2 t) {
    if (onlineOn == 0) return vec3(1.0);
    return exp(texture(onlineGain, t).rgb + texture(onlineFix, t).rgb);
}
#endif
'''


def with_defines(src, *names):
    """`src` with `#define NAME` lines right after its #version line."""
    if not names:
        return src
    lines = ''.join(f'\n#define {n}' for n in names)
    return src.replace('#version 330', '#version 330' + lines, 1)


FRAG_UNLIT_GLSL = '''
#version 330
uniform sampler2D tex; uniform vec2 texSize;
uniform int mouthShadeOn; uniform vec3 mouthHighlightGain, mouthShadowFill;
#ifdef APPEARANCE_LAB
uniform int appearanceRole;
uniform vec3 appearanceTeeth, appearanceTissue, appearanceCavity, appearanceValid, appearanceReference;
uniform float appearanceContrast, appearanceMix;
#endif
''' + WM_GLSL + ADAPT_GLSL + ONLINE_GLSL + '''
in vec2 v_uv; out vec4 f_col;
void main() {
    vec2 p = v_uv * (texSize - 1.0);
    vec2 uv = (p + 0.5) / texSize;
    if (wmOn == 0) {
        vec4 c = texture(tex, uv);
#ifdef APPEARANCE_LAB
        vec3 originalColour = c.rgb;
#endif
        // The live reference mouth is unlit. Soften its bright tooth highlights
        // in linear light; gently fill cavity shadows without touching captured skin/lips.
        if (mouthShadeOn == 1) {
            float highlight = smoothstep(0.35, 0.80, max(c.r, max(c.g, c.b)));
            float shadow = 1.0 - smoothstep(0.08, 0.42, max(c.r, max(c.g, c.b)));
            c.rgb = enc(dec(c.rgb) * mix(vec3(1.0), mouthHighlightGain, highlight)
                        + mouthShadowFill * shadow);
        }
#ifdef APPEARANCE_LAB
        if (appearanceRole > 0 && appearanceMix > 0.0) {
            float luma = dot(originalColour, vec3(0.0722, 0.7152, 0.2126));
            int region = appearanceRole == 2 ? 2 : (v_uv.x < 0.245 ? 0 : (luma < 0.14 ? 2 : 1));
            if (appearanceValid[region] > 0.0001) {
                vec3 target = region == 0 ? appearanceTeeth : (region == 1 ? appearanceTissue : appearanceCavity);
                float shade = pow(clamp(luma / max(0.02, appearanceReference[region]), region == 0 ? 0.08 : 0.2, 1.5), appearanceContrast);
                c.rgb = enc(mix(dec(c.rgb), target * shade, appearanceMix * appearanceValid[region]));
            }
        }
#endif
#ifdef ADAPT
        if (adaptOn == 1) {                  // the gain works on linear colour
            vec3 l = dec(c.rgb) * adapt_gain(v_uv);
            f_col = (linOut == 1) ? vec4(l, 1.0) : vec4(enc(l), face_alpha(uv));
            return;
        }
#endif
#ifdef ONLINE
        if (onlineOn == 1) {                 // the gain works on linear colour
            vec3 l = dec(c.rgb) * online_gain(v_uv);
            f_col = (linOut == 1) ? vec4(l, 1.0) : vec4(enc(l), face_alpha(uv));
            return;
        }
#endif
        f_col = (linOut == 1) ? vec4(dec(c.rgb), 1.0) : vec4(c.rgb, face_alpha(uv));
        return;
    }
    vec3 lin = wm_emissive(v_uv, uv);
#ifdef ADAPT
    lin *= adapt_gain(v_uv);                 // after the wrinkle mix, as the client
#endif
#ifdef ONLINE
    lin *= online_gain(v_uv);                // after the wrinkle mix, where adaptive colour goes
#endif
    f_col = vec4((linOut == 1) ? lin : enc(lin), face_alpha(uv));
}'''

# three.js MeshPhysicalMaterial as the engine compiles it for these meshes: Lambert diffuse
# plus GGX specular (Smith-correlated visibility, Schlick Fresnel with f90) from each
# directional light, Lambert from the hemisphere and ambient lights, plus emissive; no
# environment map, no shadows, no tone mapping, sRGB out. v_uv is (u, 1 - v), so the
# derivative tangent frame below gives the glTF bitangent (towards -v) as it stands.
FRAG_LIT_GLSL = '''
#version 330
#define PI 3.141592653589793
uniform sampler2D tex, emisTex, specTex, mrTex, nrmTex;
uniform int hasEmis, hasSpec, hasMR, hasNrm;
uniform vec3 baseFactor, emisFactor, specColor;
uniform float dielectricF0, specIntensity, roughFactor, metalFactor, normalScale;
uniform int nDir, nHemi;
uniform vec3 dirL[''' + str(MAX_DIR_LIGHTS) + '''], dirC[''' + str(MAX_DIR_LIGHTS) + '''];
uniform vec3 hemiUp[''' + str(MAX_HEMI_LIGHTS) + '''], hemiSky[''' + str(MAX_HEMI_LIGHTS) + '''];
uniform vec3 hemiGnd[''' + str(MAX_HEMI_LIGHTS) + '''];
uniform vec3 ambient;
''' + WM_GLSL + ADAPT_GLSL + ONLINE_GLSL + '''
in vec2 v_uv; in vec3 v_pos; in vec3 v_nrm; out vec4 f_col;
vec4 tx(sampler2D s) {                       // the same texel centring as the unlit path
    vec2 ts = vec2(textureSize(s, 0));
    return texture(s, (v_uv * (ts - 1.0) + 0.5) / ts);
}
mat3 getTangentFrame(vec3 eye_pos, vec3 surf_norm, vec2 uv) {
    vec3 q0 = dFdx(eye_pos), q1 = dFdy(eye_pos);
    vec2 st0 = dFdx(uv), st1 = dFdy(uv);
    vec3 N = surf_norm;
    vec3 q1perp = cross(q1, N), q0perp = cross(N, q0);
    vec3 T = q1perp * st0.x + q0perp * st1.x;
    vec3 B = q1perp * st0.y + q0perp * st1.y;
    float det = max(dot(T, T), dot(B, B));
    float scale = (det == 0.0) ? 0.0 : inversesqrt(det);
    return mat3(T * scale, B * scale, N);
}
vec3 BRDF_GGX(vec3 L, vec3 V, vec3 N, vec3 f0, float f90, float roughness) {
    float alpha = roughness * roughness;
    vec3 H = normalize(L + V);
    float dotNL = clamp(dot(N, L), 0.0, 1.0), dotNV = clamp(dot(N, V), 0.0, 1.0);
    float dotNH = clamp(dot(N, H), 0.0, 1.0), dotVH = clamp(dot(V, H), 0.0, 1.0);
    float fresnel = exp2((-5.55473 * dotVH - 6.98316) * dotVH);
    vec3 F = f0 * (1.0 - fresnel) + f90 * fresnel;
    float a2 = alpha * alpha;
    float gv = dotNL * sqrt(a2 + (1.0 - a2) * dotNV * dotNV);
    float gl = dotNV * sqrt(a2 + (1.0 - a2) * dotNL * dotNL);
    float Vis = 0.5 / max(gv + gl, 1e-6);
    float d = dotNH * dotNH * (a2 - 1.0) + 1.0;
    float D = a2 / (PI * d * d);
    return F * (Vis * D);
}
void main() {
    vec2 ts = vec2(textureSize(tex, 0));
    vec2 uv = (v_uv * (ts - 1.0) + 0.5) / ts;
    vec3 base = baseFactor * dec(texture(tex, uv).rgb);
    vec3 E = emisFactor;
    if (hasEmis == 1) {
        E *= (wmOn == 1) ? wm_emissive(v_uv, uv) : dec(tx(emisTex).rgb);
#ifdef ADAPT
        E *= adapt_gain(v_uv);               // on the emissive only, after the wrinkle mix
#endif
#ifdef ONLINE
        E *= online_gain(v_uv);              // the same place as adaptive colour
#endif
    }
    float metal = metalFactor, rough = roughFactor;
    if (hasMR == 1) { vec3 mr = tx(mrTex).rgb; rough *= mr.g; metal *= mr.r; }  // BGR: .r is B
    vec3 N0 = normalize(v_nrm), N = N0;
    if (hasNrm == 1) {
        vec3 mapN = tx(nrmTex).xyz * 2.0 - 1.0;                     // RGB, uploaded as XYZ
        mapN.xy *= normalScale;
        N = normalize(getTangentFrame(v_pos, N0, v_uv) * mapN);
    }
    vec3 dxy = max(abs(dFdx(N0)), abs(dFdy(N0)));
    rough = min(max(rough, 0.0525) + max(max(dxy.x, dxy.y), dxy.z), 1.0);
    vec3 spec = specColor;
    if (hasSpec == 1) spec *= dec(tx(specTex).rgb);
    vec3 diffuse = base * (1.0 - metal);
    vec3 f0 = mix(min(dielectricF0 * spec, vec3(1.0)) * specIntensity, base, metal);
    float f90 = mix(specIntensity, 1.0, metal);
    vec3 V = normalize(-v_pos);
    vec3 col = ambient * diffuse / PI;
    for (int i = 0; i < nDir; ++i) {
        vec3 irr = clamp(dot(N, dirL[i]), 0.0, 1.0) * dirC[i];
        col += irr * (diffuse / PI + BRDF_GGX(dirL[i], V, N, f0, f90, rough));
    }
    for (int i = 0; i < nHemi; ++i)
        col += mix(hemiGnd[i], hemiSky[i], 0.5 * dot(N, hemiUp[i]) + 0.5) * diffuse / PI;
    f_col = vec4((linOut == 1) ? col + E : enc(col + E), face_alpha(uv));
}'''

# BlurMat: three.js r158 transmission for this material (MeshPhysicalMaterial, transmission 1,
# specularIntensity 0, no thickness / KHR_materials_volume). With thickness 0 the refracted
# ray has zero length, so the sample is at the fragment's own screen position; with specular
# colour and f90 both 0 the Fresnel term F is 0 and no direct specular survives, so the
# output is exactly the transmitted light (`totalDiffuse = mix(totalDiffuse, transmitted,
# transmission)`), alpha = opacity x transmitted.a. The capture is the opaque pass in LINEAR
# colour at the output size, mipmapped (renderTransmissionPass), sampled with the same
# mipped bicubic filter (transmission_pars_fragment, by N8).
VERT_BLUR_GLSL = '''
#version 330
uniform mat3 R; uniform vec3 tv;
uniform float fx, fy, cx, cy, W, H, near, far;
in vec3 in_pos;
''' + MORPH_GLSL + '''
void main() {
    vec3 cam = R * morphed(in_pos) + tv;
    float Z = max(cam.z, 1e-6);
    float px = fx * cam.x + cx * Z;
    float py = fy * cam.y + cy * Z;
    gl_Position = vec4(2.0 * px / W - Z, Z - 2.0 * py / H,
                       ((far + near) / (far - near)) * Z - (2.0 * far * near) / (far - near), Z);
}'''

FRAG_BLUR_GLSL = '''
#version 330
uniform sampler2D tsm;            // transmissionSamplerMap
uniform float tsmWidth;           // transmissionSamplerSize.x
uniform float roughness, ior, transmission, opacity;
uniform vec2 fbSize;              // the framebuffer this pass draws into
out vec4 f_col;
float w0(float a) { return (1.0 / 6.0) * (a * (a * (-a + 3.0) - 3.0) + 1.0); }
float w1(float a) { return (1.0 / 6.0) * (a * a * (3.0 * a - 6.0) + 4.0); }
float w2(float a) { return (1.0 / 6.0) * (a * (a * (-3.0 * a + 3.0) + 3.0) + 1.0); }
float w3(float a) { return (1.0 / 6.0) * (a * a * a); }
float g0(float a) { return w0(a) + w1(a); }
float g1(float a) { return w2(a) + w3(a); }
float h0(float a) { return -1.0 + w1(a) / (w0(a) + w1(a)); }
float h1(float a) { return 1.0 + w3(a) / (w2(a) + w3(a)); }
vec4 bicubic(sampler2D tex, vec2 uv, vec4 texelSize, float lod) {
    uv = uv * texelSize.zw + 0.5;
    vec2 iuv = floor(uv), fuv = fract(uv);
    float g0x = g0(fuv.x), g1x = g1(fuv.x), h0x = h0(fuv.x), h1x = h1(fuv.x);
    float h0y = h0(fuv.y), h1y = h1(fuv.y);
    vec2 p0 = (vec2(iuv.x + h0x, iuv.y + h0y) - 0.5) * texelSize.xy;
    vec2 p1 = (vec2(iuv.x + h1x, iuv.y + h0y) - 0.5) * texelSize.xy;
    vec2 p2 = (vec2(iuv.x + h0x, iuv.y + h1y) - 0.5) * texelSize.xy;
    vec2 p3 = (vec2(iuv.x + h1x, iuv.y + h1y) - 0.5) * texelSize.xy;
    return g0(fuv.y) * (g0x * textureLod(tex, p0, lod) + g1x * textureLod(tex, p1, lod)) +
           g1(fuv.y) * (g0x * textureLod(tex, p2, lod) + g1x * textureLod(tex, p3, lod));
}
vec4 textureBicubic(sampler2D s, vec2 uv, float lod) {
    vec2 fLodSize = vec2(textureSize(s, int(lod)));
    vec2 cLodSize = vec2(textureSize(s, int(lod + 1.0)));
    vec4 fSample = bicubic(s, uv, vec4(1.0 / fLodSize, fLodSize), floor(lod));
    vec4 cSample = bicubic(s, uv, vec4(1.0 / cLodSize, cLodSize), ceil(lod));
    return mix(fSample, cSample, fract(lod));
}
vec3 enc(vec3 c) {
    c = clamp(c, 0.0, 1.0);
    return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
}
void main() {
    vec2 uv = gl_FragCoord.xy / fbSize;                   // thickness 0: no refraction offset
    float lod = log2(tsmWidth) * roughness * clamp(ior * 2.0 - 2.0, 0.0, 1.0);
    vec4 t = textureBicubic(tsm, uv, lod);
    // diffuseColor (white, no map) x attenuation 1; F = 0; base lit diffuse is not modelled
    // (it only shows for transmission < 1, which main() reports)
    vec3 rgb = t.rgb * transmission;
    float a = mix(1.0, t.a, transmission);
    f_col = vec4(enc(rgb), opacity * a);
}'''

FRAG_DEPTH_GLSL = '''
#version 330
out vec4 f_col;
void main() { f_col = vec4(0.0); }'''
