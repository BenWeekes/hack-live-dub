"""Deterministic browser texture guards, without media capture or neural inference."""
import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which('node'), 'Node is required for browser texture checks')
class BrowserAppearanceChecks(unittest.TestCase):
    def test_registration_immutable_support_and_drift_limits(self):
        module=Path(__file__).resolve().parents[1]/'live_dub/web/browser-appearance.js'
        script="""
import fs from 'node:fs';import assert from 'node:assert/strict';
const code=fs.readFileSync(process.argv[1],'utf8');
const {eyeTransform,refineTexture,imageQuality,AppearanceHistory}=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'));
const from=[{x:2,y:3},{x:4,y:3}],to=[{x:10,y:10},{x:10,y:14}],m=eyeTransform(from,to);
for(let i=0;i<2;i++){assert.equal(m.a*from[i].x+m.c*from[i].y+m.e,to[i].x);assert.equal(m.b*from[i].x+m.d*from[i].y+m.f,to[i].y);}
assert.throws(()=>eyeTransform([from[0],from[0]],to));
const initial=new Uint8ClampedArray([100,120,130,255,90,100,110,255,110,120,130,255]),mask=new Uint8Array([1,0,1]);
let current=initial.slice();const bright=new Uint8ClampedArray(initial.map((v,i)=>i%4===3?v:255));
for(let step=0;step<100;step++){
 const result=refineTexture(initial,current,bright,mask,1);
 for(let j=0;j<current.length;j++){
  assert(Math.abs(result.pixels[j]-current[j])<=2);
  assert(Math.abs(result.pixels[j]-initial[j])<=12);
  if(!mask[Math.floor(j/4)]||j%4===3)assert.equal(result.pixels[j],initial[j]);
 }
 current=result.pixels;
}
assert(current[0]>initial[0]);assert.deepEqual([...refineTexture(initial,initial,initial,mask,1).pixels],[...initial]);
const flat=Uint8ClampedArray.from({length:4*16},(_,i)=>i%4===3?255:100);
const quality=imageQuality(flat,new Uint8Array(16).fill(1),4);assert.equal(quality.detail,0);assert.equal(quality.clipped,0);assert.equal(quality.mean,100);
const history=new AppearanceHistory();
history.observe({sourceTime:1,count:0},{calibrated:true,paused:false});assert.equal(history.entries.length,0);
history.observe({sourceTime:2,count:1},{calibrated:true,paused:true});assert.equal(history.paused,true);assert.equal(history.entries.length,0);
history.current=initial;for(let i=0;i<40;i++){history.updates=i;history.add(i,quality,0,0,'fixture');}
assert.equal(history.entries.length,24);assert.equal(history.entries[0].revision,0);assert.equal(history.entries.at(-1).revision,39);
assert(history.summary().revisions.every(r=>r.pixels===undefined));history.reset();assert.equal(history.entries.length,0);assert.equal(history.current,null);assert.equal(history.initial,null);assert.equal(history.mask,null);
"""
        result=subprocess.run(['node','--input-type=module','-e',script,str(module)],
                              capture_output=True,text=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stderr)
