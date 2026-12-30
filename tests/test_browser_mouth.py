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
    def test_source_opening_is_roll_invariant_and_clip_repeats_do_not_relearn(self):
        module=Path(__file__).resolve().parents[1]/'live_dub/web/browser-mouth.js'
        script="""
import fs from 'node:fs';
const {OpeningProfile}=await import('data:text/javascript;base64,'+Buffer.from(fs.readFileSync(process.argv[1])).toString('base64'));
const p=Array.from({length:468},()=>({x:.5,y:.5}));p[61]={x:.4,y:.5};p[291]={x:.6,y:.5};p[13]={x:.5,y:.48};p[14]={x:.5,y:.54};p[33]={x:.3,y:.4};p[263]={x:.7,y:.4};p[1]={x:.5,y:.45};
const profile=new OpeningProfile(),image={width:1920,height:1080};profile.observe({count:1,points:p,image,sourceTime:1,observationTime:1,repeatable:true});profile.observe({count:1,points:p,image,sourceTime:1,observationTime:2,repeatable:true});
const angle=.2,rolled=p.map(v=>{const x=(v.x-.5)*1920,y=(v.y-.5)*1080;return {x:(Math.cos(angle)*x-Math.sin(angle)*y)/1920+.5,y:(Math.sin(angle)*x+Math.cos(angle)*y)/1080+.5};});
profile.observe({count:1,points:rolled,image,sourceTime:2,observationTime:3,repeatable:true});console.log(JSON.stringify(profile.source));
"""
        result=subprocess.run(['node','--input-type=module','-e',script,str(module)],text=True,capture_output=True,timeout=10,check=True)
        values=json.loads(result.stdout)
        self.assertEqual(len(values),2)
        self.assertAlmostEqual(values[0],values[1],places=10)

    def test_region_palette_and_opening_profile_are_bounded(self):
        module=Path(__file__).resolve().parents[1]/'live_dub/web/browser-mouth.js'
        script="""
import fs from 'node:fs';
const {interiorPalette,OpeningProfile}=await import('data:text/javascript;base64,'+Buffer.from(fs.readFileSync(process.argv[1])).toString('base64'));
const pixels=new Uint8Array([180,175,170,255,125,60,55,255,30,15,12,255,255,255,255,255]),coverage=new Uint8Array([0,0,0,255,0,0,0,255,0,0,0,255,0,0,0,0]);
const palette=interiorPalette(pixels,coverage,'mouth');
const bag=interiorPalette(pixels,new Uint8Array(pixels.length),'bag');
const brownTeeth=interiorPalette(new Uint8Array([150,90,60,255,125,60,55,255]),new Uint8Array([0,0,0,255,0,0,0,255]),'mouth',{width:2,teethUMax:.245});
const profile=new OpeningProfile();profile.source=Array(40).fill(.35);profile.neutral=Array(8).fill(.03);profile.driver=Array(40).fill(.16);
const start=profile.fit(0);profile.fit(.1);const ramp=profile.autoScale;for(let i=2;i<80;i++)profile.fit(i*.1);
const fitted=profile.summary(),manual=profile.fit(8,{enabled:false,trim:.7});profile.driverChanged();const changed=profile.summary();profile.reset();
console.log(JSON.stringify({mask:Array.from(palette.mask),bag:Array.from(bag.mask),brownTeeth:Array.from(brownTeeth.mask),reference:palette.reference,start,ramp,fitted,manual,changed,reset:profile.summary()}));
"""
        result=subprocess.run(['node','--input-type=module','-e',script,str(module)],text=True,capture_output=True,timeout=10,check=True)
        d=json.loads(result.stdout)
        self.assertEqual(d['mask'],[255,0,0,255,0,255,0,255,0,0,255,255,255,0,0,255])
        self.assertEqual(d['bag'],[0,0,255,255]*4,'Clamped/degenerate bag UVs must still receive cavity colour')
        self.assertEqual(d['brownTeeth'],[255,0,0,255,0,255,0,255],'Baked brown teeth must use atlas semantics')
        self.assertEqual(d['start'],1)
        self.assertLessEqual(d['ramp'],1.021,'Opening fit must ramp instead of jumping')
        self.assertTrue(d['fitted']['ready'])
        self.assertAlmostEqual(d['fitted']['effectiveScale'],2.)
        self.assertAlmostEqual(d['manual'],.7)
        self.assertEqual(d['changed']['sourceSamples'],40)
        self.assertEqual(d['changed']['driverSamples'],0)
        self.assertEqual(d['reset']['effectiveScale'],1)

    def test_palette_preserves_shadowed_tooth_surfaces(self):
        module=Path(__file__).resolve().parents[1]/'live_dub/web/browser-mouth.js'
        script="""
import fs from 'node:fs';
const {interiorPalette}=await import('data:text/javascript;base64,'+Buffer.from(fs.readFileSync(process.argv[1])).toString('base64'));
const pixels=new Uint8Array([180,175,170,255,160,155,150,255,10,7,5,255]);
const coverage=new Uint8Array([0,0,0,255,0,0,0,255,0,0,0,255]);
const p=interiorPalette(pixels,coverage,'mouth',{width:1,teethUMax:1});
console.log(JSON.stringify(Array.from(p.mask)));
"""
        result=subprocess.run(['node','--input-type=module','-e',script,str(module)],text=True,capture_output=True,timeout=10,check=True)
        mask=json.loads(result.stdout)
        self.assertEqual(mask[0:3],[255,0,0])
        self.assertEqual(mask[3],255)
        self.assertLess(mask[11],40,'Deeply shadowed tooth pixels must not become flat bright colour')

    def test_inverse_gpu_mesh_round_trips_the_forward_mapping(self):
        module=Path(__file__).resolve().parents[1]/'live_dub/web/browser-mouth.js'
        script="""
import fs from 'node:fs';
const {BrowserMouth,triangulate}=await import('data:text/javascript;base64,'+Buffer.from(fs.readFileSync(process.argv[1])).toString('base64'));
let seed=83;const random=()=>{seed=(seed*1664525+1013904223)>>>0;return seed/4294967296;};
const reference=Array.from({length:471},()=>[40+420*random(),40+420*random()]);
const neutral=reference.map(([x,y])=>[x+10*Math.sin(y/80),y+8*Math.sin(x/70)]),triangles=triangulate(reference);
const mouth=Object.create(BrowserMouth.prototype);mouth.neutral=neutral;mouth.rig={reference,triangles};mouth.width=mouth.height=512;
globalThis.GPUBufferUsage={VERTEX:1,INDEX:2,UNIFORM:4};let vertices,indices;
const pass={setPipeline(){},setBindGroup(){},setVertexBuffer(slot,data){vertices=data;},setIndexBuffer(data){indices=data;},drawIndexed(){},end(){}};
mouth.device={createBindGroup(){return {};},createCommandEncoder(){return {beginRenderPass(){return pass;},finish(){return {};}};},queue:{submit(){}}};
mouth.mapPipeline={getBindGroupLayout(){return {};}};mouth.buffer=data=>data;mouth.texture=()=>({createView(){return {};}});mouth.rebuildBackground=()=>{};mouth.buildInverse();
let maximum=0;
for(let i=0;i<triangles.length;i+=39){
 const ids=triangles.slice(i,i+3);if(ids.length<3)continue;
 const q=[0,1].map(d=>ids.reduce((s,id)=>s+neutral[id][d],0)/3),want=[0,1].map(d=>ids.reduce((s,id)=>s+reference[id][d],0)/3);
 for(let k=0;k<indices.length;k+=3){const ids=Array.from(indices.slice(k,k+3)),a=ids.map(id=>Array.from(vertices.slice(id*4,id*4+4))),u=a[1][0]-a[0][0],v=a[1][1]-a[0][1],w=a[2][0]-a[0][0],z=a[2][1]-a[0][1],det=u*z-v*w;if(Math.abs(det)<1e-6)continue;
 const b=((q[0]-a[0][0])*z-(q[1]-a[0][1])*w)/det,c=(u*(q[1]-a[0][1])-v*(q[0]-a[0][0]))/det;
 if(b>=-1e-5&&c>=-1e-5&&b+c<=1.00001){const result=[2,3].map(d=>a[0][d]*(1-b-c)+a[1][d]*b+a[2][d]*c);maximum=Math.max(maximum,Math.hypot(result[0]-want[0],result[1]-want[1]));break;}
 }
}
console.log(JSON.stringify({maximum}));
"""
        result=subprocess.run(['node','--input-type=module','-e',script,str(module)],text=True,capture_output=True,timeout=15,check=True)
        self.assertLess(json.loads(result.stdout)['maximum'],.001)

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
