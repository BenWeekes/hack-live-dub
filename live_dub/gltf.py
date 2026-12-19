"""glTF bundles: finding the head mesh, its primitives, morph targets and materials."""
import base64
import json
import struct
from pathlib import Path
from urllib.parse import unquote

import numpy as np

from .constants import BUNDLE_ROOT


# ===========================================================================================
# glTF
# ===========================================================================================

def _read_accessor(gltf, blob, idx, ncomp):
    a = gltf['accessors'][idx]
    bv = gltf['bufferViews'][a['bufferView']]
    off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    stride = bv.get('byteStride', ncomp * 4)
    out = np.zeros((a['count'], ncomp), np.float32)
    for i in range(a['count']):
        out[i] = struct.unpack_from('<' + 'f' * ncomp, blob, off + i * stride)
    return out


def known_avatars(root=None):
    """The avatars on offer: every bundle folder under assets/, by folder name."""
    root = Path(root or BUNDLE_ROOT)
    return sorted(p.name for p in root.iterdir() if p.is_dir() and any(p.glob('*.gltf')))


def find_bundle_gltf(bundle):
    """The one .gltf in an avatar bundle.

    A bundle is flat and self-naming, so a second .gltf is an ambiguity to report rather
    than something to pick a default from."""
    bundle = Path(bundle)
    if not bundle.is_dir():
        raise SystemExit(f'not a directory: {bundle}')
    hits = sorted(bundle.glob('*.gltf'))
    if not hits:
        nested = sorted(p.name for p in bundle.iterdir()
                        if p.is_dir() and any(p.glob('*.gltf')))
        raise SystemExit(f'no .gltf in {bundle} -- an avatar bundle is a flat folder '
                         'holding one .gltf, its buffer and its textures'
                         + (f'\n  that folder holds the bundles {nested}; name one with '
                            '--avatar' if nested else ''))
    if len(hits) > 1:
        raise SystemExit(f'{bundle}: {len(hits)} .gltf files, expected one: '
                         + ', '.join(h.name for h in hits))
    return hits[0]


def _buffer_bytes(gltf, gltf_path):
    """The buffer the accessors read from, named by the glTF rather than assumed."""
    if len(gltf['buffers']) != 1:
        raise SystemExit(f'{gltf_path.name}: {len(gltf["buffers"])} buffers, expected one')
    uri = gltf['buffers'][0].get('uri')
    if uri is None:
        raise SystemExit(f'{gltf_path.name}: buffer has no uri -- .glb is not supported, '
                         'export the buffer alongside the .gltf')
    if uri.startswith('data:'):
        return base64.b64decode(uri.split(',', 1)[1])
    return open(gltf_path.parent / unquote(uri), 'rb').read()


def head_mesh_index(gltf, channel_names):
    """The mesh carrying the lip morph targets, found by name.

    Which mesh index holds the head is an accident of the export — it is 2 in the rigs
    seen so far, and another avatar's bundle need not agree. Picking it by index would
    render a motionless face rather than fail, so pick the mesh that actually exposes the
    channels about to be driven."""
    want = set(channel_names)
    # ties (the A2C.4 names exist on several meshes of one export) go to the mesh with the
    # most targets: the full head, with its teeth / mouth-bag primitives
    hits = [(len(want & set(m.get('extras', {}).get('targetNames', []))),
             len(m.get('extras', {}).get('targetNames', [])), -i)
            for i, m in enumerate(gltf['meshes'])]
    best, _, neg_idx = max(hits)
    if not best:
        raise SystemExit('no mesh in this bundle exposes any of the channels being '
                         f'driven ({sorted(want)[:3]}, ...) -- its morph targets are '
                         'named something else, so nothing would move')
    return -neg_idx


def mesh_with_material(gltf_path, name):
    """Index of the first mesh with a primitive using material `name`, or None."""
    gltf = json.load(open(gltf_path))
    for i, m in enumerate(gltf['meshes']):
        if any(p.get('material') is not None and gltf['materials'][p['material']]['name'] == name
               for p in m['primitives']):
            return i
    return None


def load_prim(gltf_path, material_names, channel_names, mesh_index=None):
    """Vertices, triangles, UVs, morph deltas, target names, texture uri and normals (None
    if any primitive has none) for the primitives of the head mesh (or mesh `mesh_index`)
    using any of `material_names`; None if no primitive uses them."""
    gltf_path = Path(gltf_path)
    gltf = json.load(open(gltf_path))
    blob = _buffer_bytes(gltf, gltf_path)
    mats, texs, imgs = gltf['materials'], gltf['textures'], gltf['images']
    mesh = gltf['meshes'][head_mesh_index(gltf, channel_names) if mesh_index is None
                          else mesh_index]
    names = mesh.get('extras', {}).get('targetNames', [])
    V, F, U, D, N = [], [], [], [], []
    voff, ntar, tex = 0, None, None
    for prim in mesh['primitives']:
        mi = prim.get('material')
        if mi is None or mats[mi]['name'] not in material_names:
            continue
        ti = mats[mi].get('pbrMetallicRoughness', {}).get('baseColorTexture', {}).get('index')
        if ti is not None:
            tex = imgs[texs[ti]['source']].get('uri')
        verts = _read_accessor(gltf, blob, prim['attributes']['POSITION'], 3)
        uvs = _read_accessor(gltf, blob, prim['attributes']['TEXCOORD_0'], 2)
        na = prim['attributes'].get('NORMAL')
        N.append(None if na is None else _read_accessor(gltf, blob, na, 3))
        ia = gltf['accessors'][prim['indices']]
        ib = gltf['bufferViews'][ia['bufferView']]
        ioff = ib.get('byteOffset', 0) + ia.get('byteOffset', 0)
        ch = 'H' if ia['componentType'] == 5123 else 'I'
        faces = np.array(struct.unpack_from('<' + ch * ia['count'], blob, ioff),
                         np.int32).reshape(-1, 3)
        tg = prim.get('targets', [])
        if ntar is None:
            ntar = len(tg)
        d = np.zeros((len(tg), len(verts), 3), np.float32)
        for t, tt in enumerate(tg):
            if 'POSITION' in tt:
                d[t] = _read_accessor(gltf, blob, tt['POSITION'], 3)
        V.append(verts); F.append(faces + voff); U.append(uvs); D.append(d)
        voff += len(verts)
    if not V:
        return None
    verts = np.concatenate(V); faces = np.concatenate(F); uvs = np.concatenate(U)
    nrms = np.concatenate(N) if all(n is not None for n in N) else None
    morph = np.concatenate(D, axis=1) if ntar else np.zeros((0, len(verts), 3), np.float32)
    return verts, faces, uvs, morph, names[:morph.shape[0]], tex, nrms


def load_material(gltf_path, material_names, channel_names, mesh_index=None):
    """The glTF material of the first head primitive (or mesh `mesh_index`) using any of
    `material_names`, as the factors and texture uris three.js's MeshPhysicalMaterial is
    built from."""
    gltf_path = Path(gltf_path)
    gltf = json.load(open(gltf_path))
    mesh = gltf['meshes'][head_mesh_index(gltf, channel_names) if mesh_index is None
                          else mesh_index]
    md = next(gltf['materials'][p['material']] for p in mesh['primitives']
              if p.get('material') is not None
              and gltf['materials'][p['material']]['name'] in material_names)
    uri = lambda ref: (gltf['images'][gltf['textures'][ref['index']]['source']].get('uri')
                       if ref else None)
    pbr, ext = md.get('pbrMetallicRoughness', {}), md.get('extensions', {})
    spec = ext.get('KHR_materials_specular', {})
    return dict(name=md['name'],
                base=pbr.get('baseColorFactor', [1, 1, 1, 1])[:3],
                base_tex=uri(pbr.get('baseColorTexture')),
                emissive=md.get('emissiveFactor', [0, 0, 0]),
                emissive_tex=uri(md.get('emissiveTexture')),
                roughness=pbr.get('roughnessFactor', 1.0),
                metallic=pbr.get('metallicFactor', 1.0),
                mr_tex=uri(pbr.get('metallicRoughnessTexture')),
                normal_tex=uri(md.get('normalTexture')),
                normal_scale=(md.get('normalTexture') or {}).get('scale', 1.0),
                spec_color=spec.get('specularColorFactor', [1, 1, 1]),
                spec_tex=uri(spec.get('specularColorTexture')),
                spec_intensity=spec.get('specularFactor', 1.0),
                ior=ext.get('KHR_materials_ior', {}).get('ior', 1.5),
                transmission=ext.get('KHR_materials_transmission', {}).get(
                    'transmissionFactor', 0.0),
                opacity=pbr.get('baseColorFactor', [1, 1, 1, 1])[3])


# Face.Materials {name, property, value} -> the load_material key it sets. Only scalar
# properties a shader here reads; anything else is reported as not modelled.
MATERIAL_PROPS = {'roughness': 'roughness', 'metalness': 'metallic',
                  'specularIntensity': 'spec_intensity', 'ior': 'ior',
                  'transmission': 'transmission', 'opacity': 'opacity'}


def apply_material_overrides(m, overrides):
    """vba/mask.ts applyMaterials: `node.material[property] = value` for entries naming this
    material. Returns the entries that were not applied."""
    skipped = []
    for e in overrides:
        if e.get('name') != m['name']:
            continue
        k = MATERIAL_PROPS.get(e.get('property'))
        if k is None:
            skipped.append(e)
        else:
            m[k] = float(e['value'])
    return skipped
