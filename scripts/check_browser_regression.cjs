// Opt-in identical-input comparison of previous, experimental and corrected renderers.
'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),{execFileSync}=require('node:child_process');
if(process.env.LIVE_DUB_BROWSER_TESTS!=='1'||!fs.readFileSync('/proc/self/cgroup','utf8').includes('mouth-live.slice'))throw Error('Opt in under mouth-live.slice');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const root='.run/browser-regression';fs.mkdirSync(root,{recursive:true});
(async()=>{const browser=await chromium.launch({executablePath:process.env.CHROME_BINARY,headless:true,args:['--no-sandbox','--disable-dev-shm-usage','--enable-unsafe-swiftshader','--use-angle=swiftshader','--enable-unsafe-webgpu','--enable-features=Vulkan','--use-vulkan=swiftshader','--disable-vulkan-surface']});
try{const context=await browser.newContext();await context.route('http://127.0.0.1:8878/**',r=>r.continue({headers:{...r.request().headers(),'X-Live-Dub-User':'local-regression-check'}}));const page=await context.newPage();page.on('console',m=>{if(m.text().startsWith('[regression]'))console.log(m.text());});
const calibration=[];await page.exposeFunction('saveCalibration',entry=>{calibration.push(entry);fs.writeFileSync(root+'/calibration.json',JSON.stringify(calibration));});
await page.exposeFunction('saveRegression',({phase,index,picture})=>{for(const key of ['output','source'])fs.writeFileSync(`${root}/${phase}-${index}-${key}.png`,Buffer.from(picture[key].split(',')[1],'base64'));});
await page.goto('http://127.0.0.1:8878/browser-test.html');
const code=revision=>execFileSync('git',['show',revision+':live_dub/web/browser-mouth.js']).toString('base64');
const result=await page.evaluate(async({previous,experiment})=>{
 const current=await import('./browser-mouth.js'),{MouthMaterials}=await import('./browser-materials.js'),before=await import('data:text/javascript;base64,'+previous),during=await import('data:text/javascript;base64,'+experiment),abort=new AbortController(),assets=await current.loadMouthAssets(abort.signal,true);
 const adapter=await navigator.gpu.requestAdapter(),device=await adapter.requestDevice(),gpuErrors=[];device.addEventListener('uncapturederror',e=>gpuErrors.push(e.error.message));
 const mouths=[];for(const [phase,code] of [['previous',before],['experiment',during],['corrected',current]]){const canvas=document.createElement('canvas'),context=canvas.getContext('webgpu');context.configure({device,format:navigator.gpu.getPreferredCanvasFormat(),alphaMode:'opaque',usage:GPUTextureUsage.RENDER_ATTACHMENT|GPUTextureUsage.COPY_SRC});mouths.push({phase,mouth:await code.BrowserMouth.create(device,context,canvas,assets,abort.signal)});}
 const video=document.createElement('video');video.muted=true;video.src=URL.createObjectURL(new Blob([assets.media],{type:'video/mp4'}));await new Promise((r,j)=>{video.onloadeddata=r;video.onerror=j;});
 const source=new OffscreenCanvas(1280,720),ctx=source.getContext('2d'),worker=new Worker('./browser-tracker.js');let stamp=0,time=0;
 const call=(data,transfers=[])=>new Promise((r,j)=>{const timer=setTimeout(()=>j(Error('Tracker timeout')),45000);worker.onmessage=e=>{clearTimeout(timer);e.data.type.endsWith('error')?j(Error(e.data.error)):r(e.data);};worker.onerror=()=>j(Error('Worker failed'));worker.postMessage(data,transfers);});
 await call({type:'init',delegate:'CPU',mode:'face-640',model:new URL('browser-assets/face_landmarker.task',location.href).href});
 const track=async t=>{if(Math.abs(video.currentTime-t)>.00001){const ready=new Promise(r=>video.onseeked=r);video.currentTime=t;await ready;}ctx.drawImage(video,0,0,1280,720);const image=await createImageBitmap(source);return call({type:'frame',image,timestamp:stamp+=34,sourceTime:t,observationTime:time+=.55,sceneEpoch:0},[image]);};
 const history={current:new Uint8ClampedArray(128*128*4),reference:null,entries:[],updates:0},materials=new MouthMaterials();let samples=0,last=null,lastAdmission=-Infinity;
 for(let frame=0;frame<180&&samples<8;frame++){
  const t=frame/30,data=await track(t),p=data.points;
  if(p){const width=Math.hypot(p[61].x-p[291].x,p[61].y-p[291].y),gap=Math.hypot(p[13].x-p[14].x,p[13].y-p[14].y)/width,frontal=(p[1].x-p[33].x)/(p[263].x-p[33].x),motion=last?Math.max(...[33,133,362,263,168,6,197,195,5,4,1,98,327].map(i=>Math.hypot(p[i].x-last[i].x,p[i].y-last[i].y))):Infinity;last=p;
   if(width>=.035&&gap<.075&&frontal>=.3&&frontal<=.7&&motion<=.012&&t-lastAdmission>=.1){data.calibrationAccepted=true;samples++;lastAdmission=t;const blob=await source.convertToBlob({type:'image/png'}),picture=await new Promise(resolve=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.readAsDataURL(blob);});await window.saveCalibration({points:data.points,count:1,sourceTime:data.sourceTime,observationTime:data.observationTime,calibrationAccepted:true,image:picture});materials.observe(data,{calibrationAccepted:true});for(const {mouth} of mouths){mouth.draw(data,{samples,history,materials});await device.queue.onSubmittedWorkDone();}}
  }data.image.close();
 }
 if(samples!==8)throw Error('Calibration failed');console.info('[regression] Shared calibration complete');
 for(let t=0;t<20.8;t+=.5){const data=await track(t);materials.observe(data,{repeatable:true});data.image.close();}
 const frames=[];
 for(const [index,t] of [1,12.633333,14.766667,15.433333].entries()){
  const data=await track(t),row={time:t,points:data.points,support:current.sourceSupport(data.points.map(p=>[p.x*1280,p.y*720])),hashes:{},outputs:{}};
  for(const {phase,mouth} of mouths){const pending=mouth.snapshot();mouth.draw(data,{samples,history,materials,fitOpening:false,openingTrim:1.35});await device.queue.onSubmittedWorkDone();const picture=await pending;if(phase==='corrected'){const fit=mouth.lastPose.fit;row.generatedOutline=[234,93,132,58,172,136,468,469,470,365,397,288,361,323,454].map(id=>{const p=mouth.neutral[id];return [fit.a*p[0]-fit.b*p[1]+fit.tx,fit.b*p[0]+fit.a*p[1]+fit.ty];});}row.outputs[phase]=picture.output;row.hashes[phase]=JSON.stringify({neutral:mouth.neutral,pose:mouth.lastPose,opening:picture.opening});await window.saveRegression({phase,index,picture});}
  const read=async url=>{const img=new Image();img.src=url;await img.decode();const c=new OffscreenCanvas(1280,720),ctx=c.getContext('2d');ctx.drawImage(img,0,0);return ctx.getImageData(0,0,1280,720).data;};
  const previous=await read(row.outputs.previous),experiment=await read(row.outputs.experiment),corrected=await read(row.outputs.corrected);let priorChanged=0,fixChanged=0,outsideChanged=0;
  const inside=(x,y)=>{let yes=false;for(let i=0,j=row.support.length-1;i<row.support.length;j=i++){const a=row.support[i],b=row.support[j];if((a[1]>y)!==(b[1]>y)&&x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0])yes=!yes;}return yes;};
  for(let y=0;y<720;y++)for(let x=0;x<1280;x++){const i=(y*1280+x)*4;if([0,1,2].some(k=>previous[i+k]!==experiment[i+k]))priorChanged++;if([0,1,2].some(k=>experiment[i+k]!==corrected[i+k])){fixChanged++;if(!inside(x+.5,y+.5))outsideChanged++;}}
  if(row.hashes.previous!==row.hashes.experiment)throw Error('Geometry changed between previous and experimental control');
  if(priorChanged)throw Error('Latest experiment altered default pixels for identical input: '+priorChanged);
  if(outsideChanged)throw Error('Correction changed background pixels');
  delete row.outputs;delete row.hashes;row.pixelChecks={priorChanged,fixChanged,outsideChanged};frames.push(row);data.image.close();console.info('[regression] matched frame '+t);
 }
 const result={frames,tones:materials.applied(time+1),materials:materials.summary(),gpuErrors,sharedInputs:true,controlGeometryIdentical:true,reference:'cached French articulation; fixed opening ×1.35'};
 for(const {mouth} of mouths)mouth.close();worker.terminate();device.destroy();URL.revokeObjectURL(video.src);return result;
},{previous:code('9aae0fa'),experiment:code('aee5b63')});
fs.writeFileSync(root+'/report.json',JSON.stringify(result,null,2));assert.deepEqual(result.gpuErrors,[]);assert(result.frames.some(f=>f.pixelChecks.fixChanged>20));console.log(JSON.stringify({sameInputs:true,frames:result.frames.map(f=>({time:f.time,...f.pixelChecks})),gpuErrors:result.gpuErrors}));
}finally{await browser.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
