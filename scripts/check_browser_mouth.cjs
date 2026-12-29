// Opt-in browser mouth functional check, software GPU; no hardware performance claim.
'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict');
if(process.env.LIVE_DUB_BROWSER_TESTS!=='1'||!fs.readFileSync('/proc/self/cgroup','utf8').includes('mouth-live.slice'))throw Error('Opt in and use mouth-live.slice');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const url=process.argv[2]||'http://127.0.0.1:8878/browser-test.html',origin=new URL(url).origin;
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME_BINARY,headless:true,args:['--no-sandbox','--disable-dev-shm-usage','--enable-unsafe-swiftshader','--use-angle=swiftshader','--enable-unsafe-webgpu','--enable-features=Vulkan','--use-vulkan=swiftshader','--disable-vulkan-surface']});let page;
 try{
  const options={viewport:{width:1400,height:1100}};
  if(process.env.LIVE_DUB_TEST_USERNAME)options.httpCredentials={username:process.env.LIVE_DUB_TEST_USERNAME,password:process.env.LIVE_DUB_TEST_PASSWORD};
  const context=await browser.newContext(options);
  if(new URL(url).hostname==='127.0.0.1')await context.route(origin+'/**',r=>r.continue({headers:{...r.request().headers(),'X-Live-Dub-User':'local-review-verification'}}));
  page=await context.newPage();const errors=[],requests=[];page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>requests.push(r.url()));
  page.on('console',m=>{if(m.type()==='error'||m.text().startsWith('[LiveDub'))console.log(m.type(),m.text().slice(0,1800));});
  await page.goto(url);await page.waitForFunction(()=>window.liveDubBrowserReport);
  assert(requests.every(u=>!u.includes('/browser-mouth/')));assert(await page.$eval('#video',v=>v.paused&&!v.src));
  await page.uncheck('#referenceAudio');await page.selectOption('#duration','60');
  await page.selectOption('#trackingMode',process.env.LIVE_DUB_TRACKING_MODE||'face-640');
  await page.selectOption('#renderWidth',process.env.LIVE_DUB_MOUTH_TEST_WIDTH||'1280');
  await page.evaluate(()=>{const v=document.querySelector('#video');v.defaultPlaybackRate=.1;v.playbackRate=.1;});
  await page.click('#start');
  await page.waitForFunction(()=>window.liveDubBrowserReport().mouth?.generatedFrames>0||!document.querySelector('#start').disabled,null,{timeout:80000});
  const before=await page.evaluate(()=>window.liveDubBrowserReport());assert(before.mouth?.generatedFrames>0,JSON.stringify(before));
  const picture=await page.evaluate(()=>window.liveDubBrowserMouthSnapshot());
  assert(picture.generated);fs.mkdirSync('.run/browser-mouth/check',{recursive:true});
  for(const key of ['output','source'])fs.writeFileSync('.run/browser-mouth/check/'+key+'.png',Buffer.from(picture[key].split(',')[1],'base64'));
  fs.writeFileSync('.run/browser-mouth/check/report.json',JSON.stringify({...before,snapshotSourceTime:picture.sourceTime},null,2));
  // A large French jaw pose, using fresh local tracking on that source image.
  await page.$eval('#video',v=>v.currentTime=14.733333);
  await page.waitForFunction(()=>window.liveDubBrowserReport().mouth.lastSourceTime>=14.733,null,{timeout:15000});
  const open=await page.evaluate(()=>window.liveDubBrowserMouthSnapshot());
  assert(open.generated,'Strong jaw pose was refused');
  for(const key of ['output','source'])fs.writeFileSync('.run/browser-mouth/check/open-'+key+'.png',Buffer.from(open[key].split(',')[1],'base64'));
  await page.$eval('#video',v=>v.currentTime=12.633333);
  await page.waitForFunction(()=>{const t=window.liveDubBrowserReport().mouth.lastSourceTime;return t>=12.63&&t<13;},null,{timeout:15000});
  const wide=await page.evaluate(()=>window.liveDubBrowserMouthSnapshot());assert(wide.generated);
  for(const key of ['output','source'])fs.writeFileSync('.run/browser-mouth/check/wide-'+key+'.png',Buffer.from(wide[key].split(',')[1],'base64'));
  const pixels=await page.evaluate(async picture=>{
    async function read(url){const image=new Image();image.src=url;await image.decode();const canvas=document.createElement('canvas');canvas.width=image.width;canvas.height=image.height;canvas.getContext('2d').drawImage(image,0,0);return {width:image.width,height:image.height,pixels:canvas.getContext('2d').getImageData(0,0,image.width,image.height).data};}
    const inside=(x,y,polygon)=>{let yes=false;for(let i=0,j=polygon.length-1;i<polygon.length;j=i++){const a=polygon[i],b=polygon[j];if((a[1]>y)!==(b[1]>y)&&x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0])yes=!yes;}return yes;};
    const a=await read(picture.source),b=await read(picture.output);let changed=0,outside=0,outsideSilhouette=0,wallChanged=0,maximum=0;
    for(let y=0;y<a.height;y++)for(let x=0;x<a.width;x++){
      const i=(y*a.width+x)*4,d=Math.max(...[0,1,2].map(c=>Math.abs(a.pixels[i+c]-b.pixels[i+c])));
      maximum=Math.max(maximum,d);if(d){changed++;if(x<a.width*.38||x>a.width*.6||y<a.height*.28||y>a.height*.66)outside++;if(!inside(x+.5,y+.5,picture.support))outsideSilhouette++;if(x>a.width*.375&&x<a.width*.43&&y>a.height*.30&&y<a.height*.50)wallChanged++;}
    }return {changed,outside,outsideSilhouette,wallChanged,maximum,fraction:changed/(a.width*a.height)};
  },wide);
  assert(pixels.changed>200&&pixels.maximum>10,'No visible generated output');assert.equal(pixels.outside,0,'Pixels outside the face region changed');assert(pixels.fraction<.1,'Unexpected frame-wide cover');
  assert.equal(pixels.outsideSilhouette,0,'Current background was warped or composited');assert.equal(pixels.wallChanged,0,'Wall picture changed');
  // Switching a reference must preserve source playback and the fitted identity.
  const src=await page.$eval('#video',v=>v.src),captures=(await page.evaluate(()=>window.liveDubBrowserReport())).mouth.calibrationTextures;
  for(const code of ['de','es','en','fr']){
    await page.selectOption('#replayLanguage',code);
    const state=await page.evaluate(()=>window.liveDubBrowserReport());
    assert.equal(state.replay.language,code);assert.equal(state.mouth.calibrationTextures,captures);assert.equal(await page.$eval('#video',v=>v.src),src);
  }
  const materials=(await page.evaluate(()=>window.liveDubBrowserReport())).materials;assert(materials.observations>1,'No later mouth colour observations');assert(materials.best.lip&&materials.best.cavity,'No source lip/interior evidence');
  await page.screenshot({path:'.run/browser-mouth/check/page.png',fullPage:true});
  await page.click('#clear');
  const cleared=await page.evaluate(()=>window.liveDubBrowserMouthSnapshot());assert.equal(cleared.generated,false);assert.equal(cleared.output,cleared.source,'Old composite survived Clear calibration');
  await page.click('#stop');assert(await page.$eval('#video',v=>v.paused&&!v.src&&!v.srcObject));
  // Default looping reaches the source end, restarts and keeps the same identity.
  await page.selectOption('#duration','loop');await page.click('#start');
  await page.waitForFunction(()=>window.liveDubBrowserReport().mouth?.generatedFrames>0,null,{timeout:80000});
  const loopCaptures=(await page.evaluate(()=>window.liveDubBrowserReport())).mouth.calibrationTextures;
  await page.$eval('#video',v=>{v.playbackRate=1;v.currentTime=v.duration-.4;});
  await page.waitForFunction(()=>window.liveDubBrowserReport().replay.loops>=1&&document.querySelector('#video').currentTime<2,null,{timeout:15000});
  assert.equal((await page.evaluate(()=>window.liveDubBrowserReport())).mouth.calibrationTextures,loopCaptures);await page.click('#stop');
  let held,seen;const waiting=new Promise(resolve=>seen=resolve);
  await page.route('**/browser-mouth/manifest.json',r=>{held=r;seen();});await page.click('#start');await waiting;await page.click('#stop');await held.abort().catch(()=>{});
  assert(await page.$eval('#video',v=>v.paused&&!v.src&&!v.srcObject));
  assert.equal(errors.length,0,errors.join('\n'));
  console.log(JSON.stringify({passive:true,generated:true,snapshotTime:picture.sourceTime,strongJawSnapshotTime:open.sourceTime,pixels,report:before.mouth,clearReturnsOriginal:true,stopDuringAssets:true,stop:true,errors}));
 }catch(e){if(page)console.error('Final report',JSON.stringify(await page.evaluate(()=>window.liveDubBrowserReport?.()).catch(()=>null)));throw e;}
 finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
