// Matched source-time regression against an earlier commit in this repository.
// All images stay under ignored runtime storage; no trained weights or provider calls.
'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),{execFileSync}=require('node:child_process');
if(process.env.LIVE_DUB_BROWSER_TESTS!=='1'||!fs.readFileSync('/proc/self/cgroup','utf8').includes('mouth-live.slice'))throw Error('Opt in under mouth-live.slice');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const styleCheck=process.env.LIVE_DUB_MOUTH_STYLE_TEST==='1',baseline=styleCheck?'0fc648c':'5a2bf00';
const old=name=>execFileSync('git',['show',baseline+':live_dub/web/'+name]).toString('base64');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME_BINARY,headless:true,args:['--no-sandbox','--disable-dev-shm-usage','--enable-unsafe-swiftshader','--use-angle=swiftshader','--enable-unsafe-webgpu','--enable-features=Vulkan','--use-vulkan=swiftshader','--disable-vulkan-surface']});
 try{
  const url=process.argv[2]||'http://127.0.0.1:8878/browser-test.html',options={};
  if(process.env.LIVE_DUB_TEST_USERNAME)options.httpCredentials={username:process.env.LIVE_DUB_TEST_USERNAME,password:process.env.LIVE_DUB_TEST_PASSWORD};
  const context=await browser.newContext(options);
  if(new URL(url).hostname==='127.0.0.1')await context.route(new URL(url).origin+'/**',r=>r.continue({headers:{...r.request().headers(),'X-Live-Dub-User':'local-review-verification'}}));
  const page=await context.newPage();page.on('console',m=>{if(m.text().startsWith('[quality]'))console.log(m.text());});await page.goto(url);
  const result=await page.evaluate(async({oldMouth,oldMaterials,afterOnly,styleCheck})=>{
   const current=await import('./browser-mouth.js'),currentMaterials=await import('./browser-materials.js');
   const before=await import('data:text/javascript;base64,'+oldMouth),beforeMaterials=await import('data:text/javascript;base64,'+oldMaterials);
   const abort=new AbortController(),assets=await current.loadMouthAssets(abort.signal,true);
   const video=document.createElement('video');video.muted=true;video.src=URL.createObjectURL(new Blob([assets.media],{type:'video/mp4'}));await new Promise((resolve,reject)=>{video.onloadeddata=resolve;video.onerror=reject;});
   const seek=async t=>{if(Math.abs(video.currentTime-t)<.00001&&video.readyState>=2)return;const ready=new Promise(resolve=>video.onseeked=resolve);video.currentTime=t;await ready;if(video.readyState<2)await new Promise(resolve=>video.onloadeddata=resolve);};
   const sourceCanvas=new OffscreenCanvas(video.videoWidth,video.videoHeight),sourceContext=sourceCanvas.getContext('2d');
   const image=async t=>{await seek(t);sourceContext.drawImage(video,0,0);return createImageBitmap(sourceCanvas);};
   const rows=[];
   const passes=[['before',before,beforeMaterials,styleCheck?'face-640':'full-640'],['after',current,currentMaterials,'face-640']];
   for(const [phase,code,materialCode,mode] of (afterOnly?passes.slice(-1):passes)){
    console.info('[quality] '+phase+' started');
    const canvas=document.createElement('canvas'),adapter=await navigator.gpu.requestAdapter(),device=await adapter.requestDevice(),context=canvas.getContext('webgpu');
    context.configure({device,format:navigator.gpu.getPreferredCanvasFormat(),alphaMode:'opaque',usage:GPUTextureUsage.RENDER_ATTACHMENT|GPUTextureUsage.COPY_SRC});
    const mouth=await code.BrowserMouth.create(device,context,canvas,assets,abort.signal),materials=new materialCode.MouthMaterials();
    const history={current:new Uint8ClampedArray(128*128*4),reference:null,updates:0,entries:[]};
    const worker=new Worker('./browser-tracker.js');let stamp=0,observationTime=0;
    const call=(data,transfers=[])=>new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('Worker timeout')),45000);worker.onmessage=e=>{clearTimeout(timer);e.data.type.endsWith('error')?reject(Error(e.data.error)):resolve(e.data);};worker.onerror=()=>reject(Error('Worker failed'));worker.postMessage(data,transfers);});
    await call({type:'init',delegate:'CPU',mode,model:new URL('browser-assets/face_landmarker.task',location.href).href});
    const track=async t=>{const frame=await image(t),data=await call({type:'frame',image:frame,timestamp:stamp+=34,sourceTime:t,observationTime:observationTime+=.55,sceneEpoch:0},[frame]);return data;};
    let samples=0,last=null,lastAdmission=-Infinity;
    for(let frame=0;frame<180&&samples<8;frame++){
     const t=frame/30,data=await track(t),p=data.points;
     if(p){const width=Math.hypot(p[61].x-p[291].x,p[61].y-p[291].y),gap=Math.hypot(p[13].x-p[14].x,p[13].y-p[14].y)/width,frontal=(p[1].x-p[33].x)/(p[263].x-p[33].x);
      const movement=last?Math.max(...[33,133,362,263,168,6,197,195,5,4,1,98,327].map(i=>Math.hypot(p[i].x-last[i].x,p[i].y-last[i].y))):Infinity;last=p;
      if(width>=.035&&gap<.075&&frontal>=.3&&frontal<=.7&&movement<=.012&&t-lastAdmission>=.1){data.calibrationAccepted=true;samples++;lastAdmission=t;materials.observe(data,{calibrationAccepted:true});mouth.draw(data,{samples,history,materials});await device.queue.onSubmittedWorkDone();}
     }data.image.close();
    }
    if(samples<8)throw Error(phase+' did not calibrate');console.info('[quality] '+phase+' calibrated');
    // Independent source observations across the clip, including open-mouth speech.
    for(let loop=0;loop<(styleCheck?2:1);loop++)for(let t=0;t<20.8;t+=.5){const data=await track(t);materials.observe(data,{repeatable:true});if(styleCheck)mouth.updateOpening?.(data,{repeatable:true});data.image.close();}
    console.info('[quality] '+phase+' sampled source colours');const frames=[];let toothPixelCheck=null;
    for(const t of [1,12.633333,14.766667]){
     const data=await track(t),picture=mouth.snapshot();mouth.draw(data,{samples,history,materials,fitOpening:!styleCheck});await device.queue.onSubmittedWorkDone();const snapshot=await picture;
     snapshot.support=current.sourceSupport(data.points.map(p=>[p.x*data.image.width,p.y*data.image.height]));snapshot.points=data.points;frames.push(snapshot);
     if(styleCheck&&phase==='after'){
      const render=async options=>{const pending=mouth.snapshot();mouth.draw(data,{samples,history,materials,...options});await device.queue.onSubmittedWorkDone();return pending;};
      const mask=await render({fitOpening:false,materialDiagnostic:true});snapshot.materialMask=mask.output;
      const fitted=await render({fitOpening:true});snapshot.fittedOutput=fitted.output;snapshot.fittedOpening=fitted.opening;
      const fittedMask=await render({fitOpening:true,materialDiagnostic:true});snapshot.fittedMask=fittedMask.output;
      const legacyFitted=await render({fitOpening:true,colourMatch:0});snapshot.legacyFitted=legacyFitted.output;
      if(t===12.633333){
       const low=await render({fitOpening:false,openingTrim:.7,materialDiagnostic:true}),high=await render({fitOpening:false,openingTrim:1.3,materialDiagnostic:true});
       snapshot.openingPixelCheck={low:low.opening,high:high.opening};
       const extent=async picture=>{const img=new Image();img.src=picture.output;await img.decode();const c=new OffscreenCanvas(img.width,img.height),ctx=c.getContext('2d');ctx.drawImage(img,0,0);const a=ctx.getImageData(0,0,img.width,img.height).data;let top=img.height,bottom=0,count=0;for(let y=0;y<img.height;y++)for(let x=0;x<img.width;x++){const i=(y*img.width+x)*4;if([0,1,2].some(k=>a[i+k]>250&&[0,1,2].filter(j=>j!==k).every(j=>a[i+j]<5))){top=Math.min(top,y);bottom=Math.max(bottom,y);count++;}}return {height:bottom-top+1,count};};
       snapshot.openingPixelCheck.lowPixels=await extent(low);snapshot.openingPixelCheck.highPixels=await extent(high);
      }
     }
     if(phase==='after'&&t===12.633333){
      const pictures=[];
      for(const shade of [.8,.5]){const pending=mouth.snapshot();mouth.draw(data,{samples,history,materials:{applied:()=>({lip:[0,0,0],tooth:[shade,shade,shade],toothValid:true,cavity:[.035,.018,.012],tissue:[1,1,1]})}});await device.queue.onSubmittedWorkDone();pictures.push(await pending);}
      const pixels=async picture=>{const img=new Image();img.src=picture.output;await img.decode();const c=new OffscreenCanvas(img.width,img.height),ctx=c.getContext('2d');ctx.drawImage(img,0,0);return ctx.getImageData(0,0,img.width,img.height).data;};
      const [a,b]=await Promise.all(pictures.map(pixels));let changed=0;for(let i=0;i<a.length;i+=4)if(Math.max(...[0,1,2].map(c=>Math.abs(a[i+c]-b[i+c])))>2)changed++;toothPixelCheck={changedPixels:changed,fixture:'Identical real mesh/source with two explicit neutral tooth-base targets; not a source-colour quality score'};
     }
     data.image.close();
    }
    const colourChecks=[];
    if(styleCheck&&phase==='after')for(const t of [7.666667,15.433333]){
     const data=await track(t),render=async options=>{const pending=mouth.snapshot();mouth.draw(data,{samples,history,materials,fitOpening:true,...options});await device.queue.onSubmittedWorkDone();return pending;};
     const normal=await render({}),mask=await render({materialDiagnostic:true}),legacy=await render({colourMatch:0});
     colourChecks.push({sourceTime:t,normal:normal.output,mask:mask.output,legacy:legacy.output});data.image.close();
    }
    rows.push({phase,mode,materials:materials.summary(),renderer:mouth.summary(),toothPixelCheck,frames,colourChecks});worker.terminate();mouth.close();context.unconfigure();device.destroy();console.info('[quality] '+phase+' complete');
   }
   URL.revokeObjectURL(video.src);video.removeAttribute('src');video.load();return rows;
  },{oldMouth:old('browser-mouth.js'),oldMaterials:old('browser-materials.js'),afterOnly:process.env.LIVE_DUB_QUALITY_AFTER_ONLY==='1',styleCheck});
  const root=styleCheck?'.run/browser-mouth-style':'.run/browser-face-quality';fs.mkdirSync(root,{recursive:true});
  for(const row of result){for(const [i,frame] of row.frames.entries())for(const name of ['source','output','materialMask','fittedOutput','fittedMask','legacyFitted']){if(!frame[name])continue;fs.writeFileSync(`${root}/${row.phase}-${i}-${name}.png`,Buffer.from(frame[name].split(',')[1],'base64'));delete frame[name];}for(const [i,check] of (row.colourChecks??[]).entries())for(const key of ['normal','mask','legacy']){fs.writeFileSync(`${root}/colour-${i}-${key}.png`,Buffer.from(check[key].split(',')[1],'base64'));delete check[key];}fs.writeFileSync(`${root}/${row.phase}.json`,JSON.stringify(row,null,2));}
  const after=result.find(r=>r.phase==='after');assert(after.materials.best.teeth,'No genuine source tooth observation');
  assert(after.toothPixelCheck.changedPixels>5,'Actual generated tooth pixels did not respond to colour');
  assert(result.every(row=>row.frames.every(f=>f.generated)),'A requested frame was not generated');
  if(styleCheck){const check=after.frames.find(f=>f.openingPixelCheck)?.openingPixelCheck;assert(check.high.rendered>check.low.rendered,'Opening control did not change projected gap');assert(check.highPixels.height>check.lowPixels.height,'Opening control did not change rendered interior pixels');assert(after.renderer.opening.ready,'Natural opening profile did not learn');}
  console.log(JSON.stringify(result.map(({frames,...row})=>({...row,frames:frames.map(f=>({sourceTime:f.sourceTime,generated:f.generated}))}))));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
