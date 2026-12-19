"""The teeth tint (a2c/teeth.ts): which primitive it goes on, and its colour per frame."""
import json
import math
import re


def teeth_primitive(prims, t, gltf, notes):
    """The primitive `Speech.TeethMeshName` names. three.js names an unnamed glTF mesh's
    primitives mesh_<m>, mesh_<m>_1, mesh_<m>_2, ..., so the name is read as (mesh m,
    primitive k) and resolved to its material; MouthMat when it does not resolve."""
    mouth = next((p for p in prims if p['role'] == 'mouth'), None)
    if mouth is None:                       # --face-only: no teeth drawn, no tint
        return None
    name = t.get('TeethMeshName')
    mt = re.fullmatch(r'mesh_(\d+)(?:_(\d+))?', str(name or ''))
    if not mt:
        if name:
            notes.append(f'TeethMeshName {name!r} is not mesh_<m>[_<k>]; tint on MouthMat')
        return mouth
    g = json.load(open(gltf))
    mi, ki = int(mt.group(1)), int(mt.group(2) or 0)
    try:
        mat = g['materials'][g['meshes'][mi]['primitives'][ki]['material']]['name']
    except (IndexError, KeyError):
        notes.append(f'TeethMeshName {name!r} names no primitive in this bundle; '
                          'tint on MouthMat')
        return mouth
    hit = next((p for p in prims if mat in p['mats']), None)
    if hit is None:
        notes.append(f'TeethMeshName {name!r} is material {mat!r}, which is not drawn '
                          'here; tint on MouthMat')
        return mouth
    notes.append(f'teeth tint on {name} ({mat}), from Speech.TeethMeshName')
    return hit


def teeth_colour(lit, weights):
    """TeethColorClose -> TeethColorOpen by a logistic of the mouth-open distance.

    As the engine, the colour only moves when the extent has changed by more than
    TeethUpdateMouthOpenDiff since it last did. A weight on a channel this pipeline
    does not produce (smileLipsBottomDown) contributes nothing."""
    t = lit['teeth']
    d = sum(float(weights[c]) * k for c, k in lit['open_cols'])
    x = (t['MouthColourSlope'] * (d - t['MeanMouthOpenDist'])
         / (t['MaxMouthOpenDist'] - t['MinMouthOpenDist']))
    ext = 1.0 / (1.0 + math.exp(-x))
    if lit['extent'] is None or abs(ext - lit['extent']) > t['TeethUpdateMouthOpenDiff']:
        lit['extent'] = ext
    e = lit['extent']
    return [c + (o - c) * e for c, o in zip(t['TeethColorClose'], t['TeethColorOpen'])]
