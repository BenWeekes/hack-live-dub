"""Browser rigid/neck mapping agrees with native geometry without neural weights."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

import numpy as np
from live_dub.passive_mouth import balanced_similarity
from live_dub.face_warp import neck_controls
from scipy.spatial import Delaunay


@unittest.skipUnless(shutil.which('node'),'Node required for browser geometry check')
class BrowserMouthChecks(unittest.TestCase):
    def test_tooth_reference_ignores_unused_uv_texels(self):
        module=Path(__file__).resolve().parents[1]/'live_dub/web/browser-mouth.js'
        script="""
import fs from 'node:fs';
const {toothReference}=await import('data:text/javascript;base64,'+Buffer.from(fs.readFileSync(process.argv[1])).toString('base64'));
const pixels=new Uint8Array([128,128,128,255,255,255,255,255,255,255,255,255]);
console.log(JSON.stringify({masked:toothReference(pixels,new Uint8Array([0,0,0,255,0,0,0,0,0,0,0,0])),unmasked:toothReference(pixels)}));
"""
        result=subprocess.run(['node','--input-type=module','-e',script,str(module)],text=True,capture_output=True,timeout=10,check=True)
        data=json.loads(result.stdout)
        self.assertAlmostEqual(data['masked'],.2158605,places=6)
        self.assertEqual(data['unmasked'],1.)

    def test_rigid_and_neck_geometry_matches_native(self):
        rng=np.random.default_rng(9)
        reference=rng.uniform([50,40],[140,180],(468,2)).astype(np.float32)
        reference[33]=[60,60];reference[263]=[130,65];reference[168]=[95,75];reference[152]=[95,175]
        c,s=np.cos(.12)*1.15,np.sin(.12)*1.15
        observed=reference@np.array([[c,s],[-s,c]])+[25,-8]
        observed+=rng.normal(0,.1,observed.shape)
        native=balanced_similarity(reference,observed)
        module=Path(__file__).resolve().parents[1]/'live_dub/web/browser-mouth.js'
        script="""
import fs from 'node:fs';
const {rigidFit,extendNeck,triangulate}=await import('data:text/javascript;base64,'+Buffer.from(fs.readFileSync(process.argv[1],'utf8')).toString('base64'));
const x=JSON.parse(fs.readFileSync(0,'utf8'));
process.stdout.write(JSON.stringify({fit:rigidFit(x.reference,x.observed),neck:extendNeck(x.reference),triangles:triangulate(x.reference)}));
"""
        result=subprocess.run(['node','--input-type=module','-e',script,str(module)],input=json.dumps(dict(reference=reference.tolist(),observed=observed.tolist())),text=True,capture_output=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stderr)
        data=json.loads(result.stdout);f=data['fit']
        np.testing.assert_allclose([[f['a'],-f['b'],f['tx']],[f['b'],f['a'],f['ty']]],native,atol=1e-5)
        np.testing.assert_allclose(data['neck'],neck_controls(reference),atol=2e-5)
        actual={tuple(sorted(ids)) for ids in np.asarray(data['triangles']).reshape(-1,3)}
        expected={tuple(sorted(ids)) for ids in Delaunay(reference).simplices}
        self.assertEqual(actual,expected)
