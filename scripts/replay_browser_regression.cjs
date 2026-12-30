// Fast, opt-in GPU replay of the locally captured regression fixture (no tracking).
'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),{execFileSync}=require('node:child_process');
if(process.env.LIVE_DUB_BROWSER_TESTS!=='1'||!fs.readFileSync('/proc/self/cgroup','utf8').includes('mouth-live.slice'))throw Error('Opt in under mouth-live.slice');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright'),root='.run/browser-regression',previous=JSON.parse(fs.readFileSync(root+'/report.json'));
const png=file=>'data:image/png;base64,'+fs.readFileSync(file).toString('base64'),calibration=JSON.parse(fs.readFileSync(root+'/calibration.json'));
assert.equal(calibration.length,8);const frames=previous.frames.map((row,i)=>({...row,image:png(root+`/previous-${i}-source.png`),before:png(root+`/previous-${i}-output.png`)}));
(async()=>{const browser=await chromium.launch({executablePath:process.env.CHROME_BINARY,headless:true,args:['--no-sandbox','--disable-dev-shm-usage','--enable-unsafe-swiftshader','--use-angle=swiftshader','--enable-unsafe-webgpu','--enable-features=Vulkan','--use-vulkan=swiftshader','--disable-vulkan-surface']});try{
const context=await browser.newContext();await context.route('http://127.0.0.1:8878/**',r=>r.continue({headers:{...r.request().headers(),'X-Live-Dub-User':'local-regression-replay'}}));const page=await context.newPage();
await page.exposeFunction('saveCorrected',({index,picture})=>fs.writeFileSync(root+`/corrected-${index}-output.png`,Buffer.from(picture.output.split(',')[1],'base64')));
await page.goto('http://127.0.0.1:8878/browser-test.html');
const old=execFileSync('git',['show','9aae0fa:live_dub/web/browser-mouth.js']).toString('base64');
const result=await page.evaluate(async({calibration,frames,tones,old})=>{
 const current=await import('./browser-mouth.js'),before=await import('data:text/javascript;base64,'+old),abort=new AbortController(),assets=await current.loadMouthAssets(abort.signal,true),adapter=await navigator.gpu.requestAdapter(),device=await adapter.requestDevice(),gpuErrors=[];device.addEventListener('uncapturederror',e=>gpuErrors.push(e.error.message));
 const mouths=[];for(const code of [before,current]){const canvas=document.createElement('canvas'),context=canvas.getContext('webgpu');context.configure({device,format:navigator.gpu.getPreferredCanvasFormat(),alphaMode:'opaque',usage:GPUTextureUsage.RENDER_ATTACHMENT|GPUTextureUsage.COPY_SRC});mouths.push(await code.BrowserMouth.create(device,context,canvas,assets,abort.signal));}
 const bitmap=async uri=>{const img=new Image();img.src=uri;await img.decode();return createImageBitmap(img);},materials={applied:()=>tones},history={current:new Uint8ClampedArray(128*128*4),reference:null,entries:[],updates:0};
 for(let i=0;i<8;i++){const item=calibration[i],image=await bitmap(item.image);for(const mouth of mouths){mouth.draw({...item,image},{samples:i+1,history,materials});await device.queue.onSubmittedWorkDone();}image.close();}
 const rows=[];for(let i=0;i<frames.length;i++){
  const row=frames[i],image=await bitmap(row.image),data={image,points:row.points,count:1,sourceTime:row.time,observationTime:100+i};const pictures=[];
  for(const mouth of mouths){const pending=mouth.snapshot();mouth.draw(data,{samples:8,history,materials,fitOpening:false,openingTrim:1.35});await device.queue.onSubmittedWorkDone();pictures.push(await pending);}
  if(pictures[0].output!==row.before)throw Error('Cached inputs did not reproduce previous renderer');
  const mouth=mouths[1],fit=mouth.lastPose.fit,outline=[234,93,132,58,172,136,468,469,470,365,397,288,361,323,454].map(id=>{const p=mouth.neutral[id];return [fit.a*p[0]-fit.b*p[1]+fit.tx,fit.b*p[0]+fit.a*p[1]+fit.ty];});
  await window.saveCorrected({index:i,picture:pictures[1]});rows.push({time:row.time,generatedOutline:outline});image.close();
 }
 mouths.forEach(m=>m.close());device.destroy();return {rows,gpuErrors,previousPixelsReproduced:true};
},{calibration,frames,tones:previous.tones,old});
assert.deepEqual(result.gpuErrors,[]);previous.frames.forEach((f,i)=>f.generatedOutline=result.rows[i].generatedOutline);previous.cachedReplay=result;fs.writeFileSync(root+'/report.json',JSON.stringify(previous,null,2));console.log(JSON.stringify(result));
}finally{await browser.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
