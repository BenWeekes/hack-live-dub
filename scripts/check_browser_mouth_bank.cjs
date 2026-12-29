// Explicit, bounded browser experiment. Learns earlier source frames only; no provider calls.
'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict');
if(process.env.LIVE_DUB_BROWSER_TESTS!=='1'||!fs.readFileSync('/proc/self/cgroup','utf8').includes('mouth-live.slice'))throw Error('Opt in under mouth-live.slice');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const out='.run/browser-mouth-bank',modes=['palette','nearest','blend','personal'];for(const mode of modes)fs.mkdirSync(out+'/'+mode,{recursive:true});
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME_BINARY,headless:true,args:['--no-sandbox','--disable-dev-shm-usage','--enable-unsafe-swiftshader','--use-angle=swiftshader','--enable-unsafe-webgpu','--enable-features=Vulkan','--use-vulkan=swiftshader','--disable-vulkan-surface']});
 try{
 const context=await browser.newContext();await context.route('http://127.0.0.1:8878/**',r=>r.continue({headers:{...r.request().headers(),'X-Live-Dub-User':'local-review-verification'}}));
 const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));page.on('console',m=>{if(m.text().startsWith('[bank]'))console.log(m.text());});
 await page.exposeFunction('saveBankFrame',({mode,index,output,source})=>{fs.writeFileSync(`${out}/${mode}/${String(index).padStart(4,'0')}.png`,Buffer.from(output.split(',')[1],'base64'));if(source)fs.writeFileSync(`${out}/source-${index}.png`,Buffer.from(source.split(',')[1],'base64'));});
 await page.goto('http://127.0.0.1:8878/browser-test.html');await page.waitForFunction(()=>window.liveDubBrowserReport);
 assert(await page.$eval('#video',v=>v.paused&&!v.src));
 const result=await page.evaluate(async({clips,modes})=>{
  const {BrowserMouth,loadMouthAssets,sourceSupport}=await import('./browser-mouth.js'),{MouthBank,prepareBankGPU,patchPoints}=await import('./browser-mouth-bank.js'),{MouthMaterials}=await import('./browser-materials.js');
  const abort=new AbortController(),assets=await loadMouthAssets(abort.signal,true),adapter=await navigator.gpu.requestAdapter(),device=await adapter.requestDevice(),canvas=document.createElement('canvas'),context=canvas.getContext('webgpu');
  const gpuErrors=[];device.addEventListener('uncapturederror',e=>gpuErrors.push(e.error.message));
  context.configure({device,format:navigator.gpu.getPreferredCanvasFormat(),alphaMode:'opaque',usage:GPUTextureUsage.RENDER_ATTACHMENT|GPUTextureUsage.COPY_SRC});
  const mouth=await BrowserMouth.create(device,context,canvas,assets,abort.signal),bank=mouth.bank=new MouthBank();bank.makePoints=patchPoints;await prepareBankGPU(bank,mouth);
  mouth.reference=assets.languages.fr.motion;const materials=new MouthMaterials(),history={current:new Uint8ClampedArray(128*128*4),reference:null,updates:0,entries:[]};
  const video=document.createElement('video');video.muted=true;video.src=URL.createObjectURL(new Blob([assets.media],{type:'video/mp4'}));await new Promise((r,j)=>{video.onloadeddata=r;video.onerror=j;});
  const native=new OffscreenCanvas(video.videoWidth,video.videoHeight),nc=native.getContext('2d'),small=new OffscreenCanvas(1280,720),sc=small.getContext('2d');
  const worker=new Worker('./browser-tracker.js');let stamp=0;
  const call=(data,transfers=[])=>new Promise((r,j)=>{const timer=setTimeout(()=>j(Error('Tracker timeout')),45000);worker.onmessage=e=>{clearTimeout(timer);e.data.type.endsWith('error')?j(Error(e.data.error)):r(e.data);};worker.onerror=()=>j(Error('Tracker failed'));worker.postMessage(data,transfers);});
  await call({type:'init',delegate:'CPU',mode:'face-640',model:new URL('browser-assets/face_landmarker.task',location.href).href});
  const track=async t=>{if(Math.abs(video.currentTime-t)>.00001){const ready=new Promise(r=>video.onseeked=r);video.currentTime=t;await ready;}nc.drawImage(video,0,0);const image=await createImageBitmap(native);return call({type:'frame',image,timestamp:stamp+=34,sourceTime:t,observationTime:t,sceneEpoch:0},[image]);};
  const resize=async data=>{sc.drawImage(data.image,0,0,1280,720);data.image.close();data.image=await createImageBitmap(small);};
  let samples=0,last=null,lastAdmission=-Infinity;
  for(let frame=0;frame<180&&samples<8;frame++){
   const t=frame/30,data=await track(t),p=data.points;
   if(p){const width=Math.hypot(p[61].x-p[291].x,p[61].y-p[291].y),gap=Math.hypot(p[13].x-p[14].x,p[13].y-p[14].y)/width,frontal=(p[1].x-p[33].x)/(p[263].x-p[33].x),motion=last?Math.max(...[33,133,362,263,168,6,197,195,5,4,1,98,327].map(i=>Math.hypot(p[i].x-last[i].x,p[i].y-last[i].y))):Infinity;last=p;
    if(width>=.035&&gap<.075&&frontal>=.3&&frontal<=.7&&motion<=.012&&t-lastAdmission>=.1){data.calibrationAccepted=true;samples++;lastAdmission=t;bank.lighting(data);materials.observe(data,{calibrationAccepted:true});await resize(data);mouth.draw(data,{samples,history,materials,collectBank:false});await device.queue.onSubmittedWorkDone();}
   }data.image.close();
  }
  if(samples!==8)throw Error('Neutral calibration failed');console.info('[bank] calibrated');
  // Training stops before the held-out segment. No clip loop or future observations.
  bank.lastAttempt=-Infinity;bank.lastLight=-Infinity;
  for(let t=0;t<=11;t+=.25){const data=await track(t);bank.observe(data,{repeatable:true});materials.observe(data,{repeatable:true});mouth.updateOpening(data,{repeatable:true});data.image.close();}
  bank.frozen=true;const learned=bank.summary(),fixedOpening=Math.max(.5,Math.min(1.5,mouth.opening.autoScale));console.info('[bank] learned '+JSON.stringify(learned));
  if(!bank.entries.length)throw Error('No real mouth images admitted');
  const state=new Map(modes.map(mode=>[mode,{weights:new Map(),lastBlend:null}])),counts={},frames=[],times=clips?Array.from({length:120},(_,i)=>12+i/30):[12,12.633333,14.766667,15.433333];
  for(let index=0;index<times.length;index++){
   const t=times[index],data=await track(t);bank.lighting(data);await resize(data);const row={time:t,mouthCenter:[(data.points[13].x+data.points[14].x)*640,(data.points[13].y+data.points[14].y)*360],targets:{},rendered:{}};
   for(const mode of modes){
    bank.weights=state.get(mode).weights;bank.lastBlend=state.get(mode).lastBlend;const before=bank.rendered,pending=mouth.snapshot();
    mouth.draw(data,{samples,history,materials,appearanceMode:mode,collectBank:false,fitOpening:false,openingTrim:fixedOpening});await device.queue.onSubmittedWorkDone();const picture=await pending;
    state.set(mode,{weights:new Map(bank.weights),lastBlend:bank.lastBlend});row.targets[mode]={...bank.lastTarget};row.rendered[mode]=bank.rendered>before;counts[mode]=(counts[mode]??0)+(bank.rendered>before?1:0);
    if(!picture.generated)throw Error('Held-out generated mesh refused');
    await window.saveBankFrame({mode,index,output:picture.output,source:!clips&&mode==='palette'?picture.source:null});
    if(!clips&&mode!=='palette'){
     // The background must remain the exact decoded source beyond current face support.
     const read=async url=>{const image=new Image();image.src=url;await image.decode();const c=new OffscreenCanvas(image.width,image.height),ctx=c.getContext('2d');ctx.drawImage(image,0,0);return ctx.getImageData(0,0,image.width,image.height).data;};
     const a=await read(picture.source),b=await read(picture.output),poly=sourceSupport(data.points.map(p=>[p.x*1280,p.y*720]));let outside=0;
     const inside=(x,y)=>{let yes=false;for(let i=0,j=poly.length-1;i<poly.length;j=i++){const p=poly[i],q=poly[j];if((p[1]>y)!==(q[1]>y)&&x<(q[0]-p[0])*(y-p[1])/(q[1]-p[1])+p[0])yes=!yes;}return yes;};
     for(let y=0;y<720;y++)for(let x=0;x<1280;x++)if(!inside(x+.5,y+.5)){const i=(y*1280+x)*4;if([0,1,2].some(k=>a[i+k]!==b[i+k]))outside++;}
     if(outside)throw Error(mode+' changed '+outside+' background pixels');
    }
   }
   frames.push(row);data.image.close();if(index%15===0)console.info('[bank] frame '+index+'/'+times.length);
  }
  if(bank.accepted!==learned.accepted)throw Error('Frozen bank learned evaluation frames');
  const summary=bank.summary();mouth.clear();if(bank.entries.length)throw Error('Clear retained real imagery');mouth.close();worker.terminate();device.destroy();URL.revokeObjectURL(video.src);video.remove();
  return {trainingEnd:11,heldOut:[12,16],fps:30,resolution:[1280,720],frames,counts,learned,summary,fixedOpening,gpuErrors,sourceArticulationUsedAsDriver:false};
 },{clips:process.env.LIVE_DUB_BANK_CLIPS==='1',modes});
 fs.writeFileSync(out+'/report.json',JSON.stringify(result,null,2));assert.deepEqual(errors,[]);assert.deepEqual(result.gpuErrors,[]);for(const mode of modes.slice(1))assert(result.counts[mode]>0,mode+' did not render source imagery');console.log(JSON.stringify({counts:result.counts,learned:result.learned.stored,gpuErrors:result.gpuErrors}));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
