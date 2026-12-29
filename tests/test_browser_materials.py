"""Source colour-region classification and material limits without neural assets."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which('node'), 'Node required')
class MouthMaterialChecks(unittest.TestCase):
    def test_visible_regions_closed_mouth_and_bounded_materials(self):
        module = Path(__file__).resolve().parents[1] / 'live_dub/web/browser-materials.js'
        script = r"""
import fs from 'node:fs';
const {classifyMouth,MouthMaterials}=await import('data:text/javascript;base64,'+Buffer.from(fs.readFileSync(process.argv[1])).toString('base64'));
const box=(x,y,w,h)=>[{x,y},{x:x+w,y},{x:x+w,y:y+h},{x,y:y+h}];
const pixels=new Uint8ClampedArray(64*48*4);
for(let y=0;y<48;y++)for(let x=0;x<64;x++){
 let c=[145,70,65];
 if(x>=12&&x<52&&y>=14&&y<34)c=y<20?[210,205,195]:y<27?[35,25,20]:[125,60,55];
 pixels.set([...c,255],(y*64+x)*4);
}
const open=classifyMouth(pixels,64,48,box(4,4,56,40),box(12,14,40,20));
const closed=classifyMouth(pixels,64,48,box(4,4,56,40),box(12,24,40,1));
for(let y=14;y<34;y++)for(let x=12;x<52;x++)pixels.set([...(y>=28?[145,110,100]:[35,25,20]),255],(y*64+x)*4);
const warmLower=classifyMouth(pixels,64,48,box(4,4,56,40),box(12,14,40,20));
const learner=new MouthMaterials();learner.means={lip:[255,0,255],teeth:[255,255,255],cavity:[255,255,255],tissue:[255,0,255]};learner.baselines=[[100,100,100]];
console.log(JSON.stringify({open:open.regions,closed:closed.regions,warmLower:warmLower.regions,tones:learner.tones()}));
"""
        result = subprocess.run(['node', '--input-type=module', '-e', script, str(module)],
                                text=True, capture_output=True, timeout=10, check=True)
        data = json.loads(result.stdout)
        self.assertEqual(set(data['open']), {'lip', 'teeth', 'cavity', 'tissue'})
        self.assertEqual(data['open']['teeth']['rgb'], [210, 205, 195])
        self.assertEqual(data['open']['cavity']['rgb'], [35, 25, 20])
        self.assertEqual(set(data['closed']), {'lip'})
        self.assertEqual(data['warmLower']['teeth']['rgb'], [145, 110, 100])
        self.assertNotIn('tissue', data['warmLower'], 'Tooth pixels must not also train oral-tissue colour')
        self.assertTrue(all(abs(v) <= 10/255 for v in data['tones']['lip']))
        self.assertTrue(all(32/255 <= v <= 245/255 for v in data['tones']['tooth']))
        self.assertTrue(data['tones']['toothValid'])
        self.assertTrue(all(.004 <= v <= .055 for v in data['tones']['cavity']))
        self.assertTrue(all(.88 <= v <= 1.12 for v in data['tones']['tissue']))
