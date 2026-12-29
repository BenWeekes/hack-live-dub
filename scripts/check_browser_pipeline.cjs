// Short opt-in functional test. Device performance must be measured on the target Mac.
'use strict';
if(process.env.LIVE_DUB_BROWSER_TESTS!=='1')throw Error('Opt in with LIVE_DUB_BROWSER_TESTS=1');
const fs=require('node:fs'),assert=require('node:assert/strict');
if(!fs.readFileSync('/proc/self/cgroup','utf8').includes('mouth-live.slice'))throw Error('Run Chrome inside mouth-live.slice');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const url=process.argv[2]||'http://127.0.0.1:8878/browser-test.html',origin=new URL(url).origin;
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROME_BINARY||undefined,headless:true,
    args:['--no-sandbox','--disable-dev-shm-usage','--enable-unsafe-swiftshader','--use-angle=swiftshader',
      '--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream',
      ...(process.env.LIVE_DUB_SOFTWARE_WEBGPU==='1'?['--enable-unsafe-webgpu','--enable-features=Vulkan','--use-vulkan=swiftshader','--disable-vulkan-surface']:[])]});
  let page;
  try{
    const options={viewport:{width:1400,height:1000}};
    if(process.env.LIVE_DUB_TEST_USERNAME)options.httpCredentials={username:process.env.LIVE_DUB_TEST_USERNAME,password:process.env.LIVE_DUB_TEST_PASSWORD};
    const context=await browser.newContext(options);
    if(new URL(url).hostname==='127.0.0.1')await context.route(origin+'/**',route=>route.continue({headers:{...route.request().headers(),'X-Live-Dub-User':'local-review-verification'}}));
    page=await context.newPage();const errors=[],requests=[];
    page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>requests.push(r.url()));
    page.on('console',m=>{if(m.type()==='error'||m.text().startsWith('[LiveDub'))console.log('Browser:',m.text().slice(0,350));});
    await page.goto(url);await page.waitForFunction(()=>window.liveDubBrowserReport);
    await page.uncheck('#mouthEnabled');
    assert(await page.$eval('#video',v=>v.paused&&!v.src&&!v.srcObject));
    assert(requests.every(u=>new URL(u).origin===origin&&!u.endsWith('.task')&&!u.endsWith('.mp4')));
    await page.selectOption('#trackingMode','full-640');await page.selectOption('#duration','15');await page.click('#start');
    await page.waitForFunction(()=>window.liveDubBrowserReport().metrics.trackingResults>2,null,{timeout:60000});
    if(process.env.LIVE_DUB_FULL_CLIP==='1')await page.waitForFunction(()=>!document.querySelector('#start').disabled,null,{timeout:25000});
    else await page.click('#stop');
    const report=await page.evaluate(()=>window.liveDubBrowserReport());
    assert(report.metrics.frames>0);assert(report.metrics.trackingResults>2);assert(report.metrics.faceMissing<report.metrics.trackingResults);
    assert.equal(report.stages.rig.status,'not tested');assert.equal(report.stages.composite.status,'not tested');
    if(process.env.LIVE_DUB_APPEARANCE_INITIAL_TEST==='1'){
      assert(report.appearance.storedRevisions>=1,JSON.stringify(report.appearance));
      assert.equal(report.appearance.baselineOrigin,'admitted calibration sample');
      assert.equal(report.appearance.runState,'stopped');
      assert(await page.locator('#appearanceInitial').evaluate(c=>c.getContext('2d').getImageData(0,0,128,128).data.some((v,i)=>i%4!==3&&v>0)));
    }
    if(process.env.LIVE_DUB_SOFTWARE_WEBGPU==='1')assert.equal(report.stages.render.status,'measured',report.stages.render.detail);
    assert(await page.$eval('#video',v=>v.paused&&!v.src&&!v.srcObject));
    fs.mkdirSync('.run/browser-pipeline',{recursive:true});fs.writeFileSync('.run/browser-pipeline/headless-report.json',JSON.stringify(report,null,2));
    // Stop while the tracking model is downloading. Late completion must not start media.
    let held,seen;const waiting=new Promise(resolve=>seen=resolve);
    await page.route('**/browser-assets/face_landmarker.task',route=>{held=route;seen();});
    await page.click('#start');await waiting;await page.click('#stop');await held.abort();await page.unroute('**/browser-assets/face_landmarker.task');
    assert(await page.$eval('#video',v=>v.paused&&!v.src));
    // Fake camera tests lifecycle only, not tracking quality.
    await page.selectOption('#delegate','Off');await page.selectOption('#source','camera');await page.click('#start');
    await page.waitForFunction(()=>!!document.querySelector('#video').srcObject,null,{timeout:30000});
    await page.evaluate(()=>window.probeTracks=document.querySelector('#video').srcObject.getTracks());
    await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,value:true});document.dispatchEvent(new Event('visibilitychange'));delete document.hidden;});
    assert(await page.evaluate(()=>window.probeTracks.every(t=>t.readyState==='ended')&&!document.querySelector('#video').srcObject));
    // Explicit restart and failed local-file selection must recover Start controls.
    await page.selectOption('#source','file');await page.click('#start');
    await page.waitForFunction(()=>!document.querySelector('#start').disabled);
    assert((await page.evaluate(()=>window.liveDubBrowserReport())).stopReason.startsWith('Input failed:'));
    if(process.env.LIVE_DUB_MODEL_CONTRACT_TEST==='1'){
      // Analytic ONNX Identity fixture, no neural weights. Test runtime plumbing only.
      const integer=(n,v)=>Buffer.from([n*8,v]);
      const message=(n,b)=>{const size=[];let v=b.length;while(v>127){size.push((v&127)|128);v>>>=7;}size.push(v);return Buffer.concat([Buffer.from([n*8+2,...size]),b]);};
      const text=(n,s)=>message(n,Buffer.from(s));
      const value=(name,dims)=>Buffer.concat([text(1,name),message(2,message(1,Buffer.concat([integer(1,1),message(2,Buffer.concat(dims.map(d=>message(1,integer(1,d)))))])))]);
      const graph=Buffer.concat([message(1,Buffer.concat([text(1,'prev_blendshapes'),text(2,'out'),text(4,'Identity')])),text(2,'analytic-test'),message(11,value('mel_input',[1,1,64,60])),message(11,value('prev_blendshapes',[1,11])),message(12,value('out',[1,11]))]);
      const fixture=Buffer.concat([integer(1,8),message(7,graph),message(8,integer(2,13))]);
      await page.locator('#modelRun').evaluate(e=>e.closest('details').open=true);
      await page.setInputFiles('#model',{name:'analytic-contract.onnx',mimeType:'application/octet-stream',buffer:fixture});
      await page.setInputFiles('#audio',process.env.LIVE_DUB_TEST_AUDIO||'.run/reviews/ben2-20261219/source.mp4');
      await page.click('#modelRun');
      await page.waitForFunction(()=>['measured','failed'].includes(window.liveDubBrowserReport().stages.a2c.status),null,{timeout:90000});
      const model=await page.evaluate(()=>window.liveDubBrowserReport());
      assert.equal(model.stages.a2c.status,'measured',model.stages.a2c.detail);
      assert(model.model.marks>50);assert.deepEqual(model.model.coefficientRange,[0,0]);
      console.log('Analytic model contract fixture passed; proprietary neural model remains untested.');
    }
    assert.equal(errors.length,0,errors.join('\n'));
    console.log(JSON.stringify({passive:true,localTrackingResults:report.metrics.trackingResults,
      gpu:report.stages.render,stopDuringInitialization:true,fakeCameraCleanup:true,simulatedHiddenCleanup:true,
      invalidSourceRecovery:true,errors}));
  }catch(error){
    if(page)console.error('Failure report:',JSON.stringify(await page.evaluate(()=>window.liveDubBrowserReport?.()).catch(()=>null)));
    throw error;
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
