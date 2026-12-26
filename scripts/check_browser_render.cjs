// Opt-in functional checks. The browser bundle must already be served on loopback.
// Supply PLAYWRIGHT_MODULE and CHROME_BINARY for an existing local installation.
'use strict';
if(process.env.LIVE_DUB_BROWSER_TESTS!=='1')throw Error('Opt in with LIVE_DUB_BROWSER_TESTS=1');
const fs=require('node:fs'),path=require('node:path');
if(!fs.readFileSync('/proc/self/cgroup','utf8').includes('mouth-live.slice'))throw Error('Run Chrome inside mouth-live.slice');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const url=process.argv[2]||'http://127.0.0.1:8891/browser-lab.html';
if(!['127.0.0.1','localhost'].includes(new URL(url).hostname))throw Error('Keep the asset bundle on loopback');
const out=path.resolve(process.argv[3]||'.run/browser-render-lab');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME_BINARY||undefined,headless:true,args:['--no-sandbox','--disable-dev-shm-usage','--enable-unsafe-swiftshader','--use-angle=swiftshader','--use-gl=angle']});
 try{
  const page=await browser.newPage({viewport:{width:1280,height:960}}),errors=[],requests=[];
  page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>requests.push(r.url()));
  await page.goto(url);assert(await page.$eval('#source',v=>!v.src&&v.paused));
  assert(requests.every(r=>!r.endsWith('bundle.json')&&!r.endsWith('.mp4')));
  await page.click('#start');await page.waitForFunction(()=>window.activeRig?.frame>0,null,{timeout:60000});
  await page.$eval('#source',v=>v.pause());
  for(const frame of [0,166,443]){
   const png=await page.evaluate(i=>{window.activeRig.render(i);return document.querySelector('#rig').toDataURL('image/png').split(',')[1]},frame);
   fs.writeFileSync(path.join(out,`browser-${frame}.png`),Buffer.from(png,'base64'));
  }
  const bundleHash=await page.evaluate(()=>fetch('bundle-sha256.json').then(r=>r.json()).then(x=>x.sha256));
  await page.evaluate(()=>{window.probeTracks=window.activeRig.capture().getTracks();window.resourceProbe={gl:window.activeRig.gl,resources:window.activeRig.resources.slice(),program:window.activeRig.program}});
  await page.screenshot({path:path.join(out,'browser-page.png')});await page.click('#stop');
  assert(await page.evaluate(()=>window.activeRig===null&&window.probeTracks.every(t=>t.readyState==='ended')));
  assert(await page.evaluate(()=>{const {gl,resources,program}=window.resourceProbe;const pixels=new Uint8Array(512*512*4);gl.readPixels(0,0,512,512,gl.RGBA,gl.UNSIGNED_BYTE,pixels);return !gl.isProgram(program)&&resources.every(([type,x])=>type==='vao'?!gl.isVertexArray(x):type==='texture'?!gl.isTexture(x):!gl.isBuffer(x))&&pixels.every((v,i)=>i%4===3||v===0)}));
  await page.route('**/bundle.json',route=>route.fulfill({contentType:'application/json',body:'{}'}));
  await page.click('#start');await page.waitForFunction(()=>document.querySelector('#status').textContent==='Bundle integrity mismatch');
  assert(await page.evaluate(()=>!window.activeRig&&!document.querySelector('#source').src));await page.unroute('**/bundle.json');
  await page.route('**/source-fr.mp4',route=>route.fulfill({contentType:'video/mp4',body:'tampered media'}));
  await page.click('#start');await page.waitForFunction(()=>document.querySelector('#status').textContent==='Replay media integrity mismatch');
  assert(await page.evaluate(()=>!window.activeRig&&!document.querySelector('#source').src));await page.unroute('**/source-fr.mp4');
  let held=null,seen;const waiting=new Promise(resolve=>{seen=resolve});await page.route('**/bundle.json',route=>{held=route;seen()});
  await page.click('#start');await waiting;
  await page.click('#stop');await held.continue().catch(()=>{});await page.waitForTimeout(1000);await page.unroute('**/bundle.json');
  assert(await page.evaluate(()=>!window.activeRig&&!document.querySelector('#source').src));
  await page.click('#start');await page.waitForFunction(()=>window.activeRig?.frame>0,null,{timeout:60000});
  const hidden=await page.evaluate(()=>{
   const tracks=window.activeRig.capture().getTracks();
   Object.defineProperty(document,'hidden',{configurable:true,value:true});
   document.dispatchEvent(new Event('visibilitychange'));delete document.hidden;
   return window.activeRig===null&&tracks.every(t=>t.readyState==='ended');
  });assert(hidden);
  await page.click('#start');await page.waitForFunction(()=>window.activeRig?.frame>0,null,{timeout:60000});
  await page.evaluate(()=>{window.contextTracks=window.activeRig.capture().getTracks();window.activeRig.gl.getExtension('WEBGL_lose_context').loseContext()});
  await page.waitForFunction(()=>window.activeRig===null);
  assert(await page.evaluate(()=>window.contextTracks.every(t=>t.readyState==='ended')));
  assert.equal(errors.length,0);
  assert(requests.every(r=>r.startsWith(new URL(url).origin)||r.startsWith('blob:'+new URL(url).origin)));
  const result={passive:true,bundle_and_media_integrity_verified:true,three_parity_exports:true,capture_track_cleanup:true,page_errors:errors,
    bundle_sha256:bundleHash,gpu_objects_deleted:true,stopped_canvas_blank:true,
    simulated_hidden_handler_cleanup:hidden,actual_hidden_tab_transition:'not established in headless Chrome',context_loss_cleanup:true,
    tampered_bundle_rejected:true,tampered_media_rejected:true,stop_during_fetch:true,restart_after_stop:true,
    scope:'SwiftShader/headless shared-host functional evidence, not real-client performance or RTC sync'};
  fs.writeFileSync(path.join(out,'browser-check.json'),JSON.stringify(result,null,2));console.log(JSON.stringify(result));
 }finally{await browser.close()}
})().catch(error=>{console.error(error.message);process.exitCode=1});
