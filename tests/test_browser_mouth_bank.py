"""Image-bank timing and topology checks without images or model weights."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which('node'), 'Node required')
class BrowserMouthBankTests(unittest.TestCase):
    def test_topology_rejects_folds_and_selection_never_reads_future(self):
        module = Path(__file__).resolve().parents[1] / 'live_dub/web/browser-mouth-bank.js'
        script = """
import fs from 'node:fs';
const {MouthBank,patchPoints,validWarp}=await import('data:text/javascript;base64,'+Buffer.from(fs.readFileSync(process.argv[1])).toString('base64'));
const ring=(x,y)=>Array.from({length:20},(_,i)=>[-Math.cos(i*Math.PI/10)*x,-Math.sin(i*Math.PI/10)*y]);
const source=patchPoints([...ring(.4,.1),...ring(.5,.18)]),target=source.map(([x,y])=>[x*100+250,y*80+290]);
const folded=target.map(([x,y])=>[500-x,y]);
const bank=new MouthBank(),entry=(slot,time,gap)=>({slot,observationTime:time,gap,roundness:.5,yaw:0,score:10,upper:.09,lower:.1});
bank.entries=[entry(0,1,.2),entry(1,10,.2),entry(2,1,.6)];bank.lastBlend=1.99;bank.weights.set(1,1); // A seek must invalidate a formerly active future sample.
const a=bank.select({gap:.2,roundness:.5,yaw:0},2,'nearest');
const before=a.map(v=>({slot:v.entry.slot,weight:v.weight}));
const b=bank.select({gap:.2,roundness:.5,yaw:0},2.033,'blend');
const closed=bank.select({gap:0,roundness:.5,yaw:0},3,'blend');
const previous=bank.generation;bank.reset();
console.log(JSON.stringify({points:source.length,valid:validWarp(source,target),fold:validWarp(source,folded),before,blended:b.map(v=>v.entry.slot),closed:closed.map(v=>v.entry.slot),reset:bank.entries.length,generation:bank.generation>previous,summary:bank.summary()}));
"""
        result = subprocess.run(['node', '--input-type=module', '-e', script, str(module)], capture_output=True, text=True, timeout=10, check=True)
        data = json.loads(result.stdout)
        self.assertEqual(data['points'], 81)
        self.assertTrue(data['valid'])
        self.assertFalse(data['fold'])
        self.assertEqual([v['slot'] for v in data['before']], [0])
        self.assertEqual(data['blended'], [0])
        self.assertEqual(data['closed'], [])
        self.assertEqual(data['reset'], 0)
        self.assertTrue(data['generation'])
        self.assertNotIn('pixels', json.dumps(data['summary']))

    def test_photometric_gain_and_shape_cannot_run_away(self):
        module = Path(__file__).resolve().parents[1] / 'live_dub/web/browser-mouth-bank.js'
        script = """
import fs from 'node:fs';
const {MouthBank}=await import('data:text/javascript;base64,'+Buffer.from(fs.readFileSync(process.argv[1])).toString('base64'));
const bank=new MouthBank();bank.light=[250,3,128];bank.entries=[{upper:2,lower:-1}];
console.log(JSON.stringify({gain:bank.gain([20,200,128]),shape:bank.shape(),missing:bank.gain(null)}));
"""
        result = subprocess.run(['node', '--input-type=module', '-e', script, str(module)], capture_output=True, text=True, timeout=10, check=True)
        data = json.loads(result.stdout)
        self.assertEqual(data['gain'], [1.15, .85, 1])
        self.assertEqual(data['shape'], {'upper': .16, 'lower': .03})
        self.assertEqual(data['missing'], [1, 1, 1])

    def test_translated_upper_and_lower_contours_stay_independent(self):
        module = Path(__file__).resolve().parents[1] / 'live_dub/web/browser-mouth.js'
        script = """
import fs from 'node:fs';
const {BrowserMouth}=await import('data:text/javascript;base64,'+Buffer.from(fs.readFileSync(process.argv[1])).toString('base64'));
const mouth=Object.create(BrowserMouth.prototype),ids=[78,191,80,81,82,13,312,311,310,415,308,324,318,402,317,14,87,178,88,95,61,185,40,39,37,0,267,269,270,409,291,375,321,405,314,17,84,181,91,146];
const reference=Array.from({length:471},()=>[250,250]);
ids.forEach((id,i)=>{const j=i%20;reference[id]=[250-Math.cos(j*Math.PI/10)*40,290-Math.sin(j*Math.PI/10)*(i<20?1:6)];});
reference[33]=[180,200];reference[263]=[320,200];reference[1]=[250,240];
mouth.rig={reference};mouth.neutral=reference;mouth.realLipIds=ids;mouth.realLipBindings=ids.map(()=>[{primitive:0,id:0,neutral:[0,0],distance:1}]);
mouth.lipBindings=[{primitive:0,id:0},{primitive:0,id:1}];mouth.projectVertex=(p,id,values)=>[0,values[0]?(id===0?-5:15):0];mouth.mapCPU=q=>q;
const neutral=mouth.realMouthTarget([0]),active=mouth.realMouthTarget([1]);console.log(JSON.stringify({neutral:neutral.gap,active:active.gap,upper:active.rings[5][1]-neutral.rings[5][1],lower:active.rings[15][1]-neutral.rings[15][1]}));
"""
        result = subprocess.run(['node', '--input-type=module', '-e', script, str(module)], capture_output=True, text=True, timeout=10, check=True)
        data = json.loads(result.stdout)
        self.assertEqual(data['upper'], -5)
        self.assertEqual(data['lower'], 15)
        self.assertGreater(data['active'], data['neutral'] + .2)
