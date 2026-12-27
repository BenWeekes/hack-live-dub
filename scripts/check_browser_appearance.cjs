// Opt-in deterministic canvas/appearance/UI check. Synthetic fixture, no quality claim.
'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict');
if(process.env.LIVE_DUB_BROWSER_TESTS!=='1')throw Error('Opt in with LIVE_DUB_BROWSER_TESTS=1');
if(!fs.readFileSync('/proc/self/cgroup','utf8').includes('mouth-live.slice'))throw Error('Run Chrome inside mouth-live.slice');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const url=process.argv[2]||'http://127.0.0.1:8878/browser-test.html',origin=new URL(url).origin;
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME_BINARY||undefined,headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
 try{
  const options={viewport:{width:1280,height:1000}};
  if(process.env.LIVE_DUB_TEST_USERNAME)options.httpCredentials={username:process.env.LIVE_DUB_TEST_USERNAME,password:process.env.LIVE_DUB_TEST_PASSWORD};
  const context=await browser.newContext(options);
  if(new URL(url).hostname==='127.0.0.1')await context.route(origin+'/**',r=>r.continue({headers:{...r.request().headers(),'X-Live-Dub-User':'local-review-verification'}}));
  const page=await context.newPage(),errors=[],requests=[];page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>requests.push({url:r.url(),method:r.method()}));
  await page.goto(url);await page.waitForFunction(()=>window.liveDubBrowserReport);
  assert(await page.$eval('#video',v=>v.paused&&!v.src));assert.equal((await page.evaluate(()=>window.liveDubBrowserReport())).appearance.storedRevisions,0);
  await page.click('#appearanceTab');assert(await page.locator('#appearanceHistory').isVisible());
  assert(await page.$eval('#video',v=>!v.closest('[hidden]')));
  await page.locator('#appearanceTab').press('Home');assert.equal(await page.locator('#pipelineTab').getAttribute('aria-selected'),'true');
  await page.click('#appearanceTab');
  const result=await page.evaluate(async()=>{
    const {AppearancePanel}=await import('./browser-appearance.js'),panel=new AppearancePanel();window.fixturePanel=panel;panel.reset();
    const canvas=document.createElement('canvas');canvas.width=canvas.height=256;const ctx=canvas.getContext('2d');
    function paint(amplitude,level=125){for(let y=0;y<256;y+=4)for(let x=0;x<256;x+=4){const v=level+(((x+y)/4)%2?amplitude:-amplitude);ctx.fillStyle=`rgb(${v-10},${v},${v+10})`;ctx.fillRect(x,y,4,4);}}
    const p=Array.from({length:468},()=>({x:.5,y:.5})),set=(i,x,y)=>p[i]={x:x/256,y:y/256};
    for(const [i,x,y] of [[33,70,65],[263,186,65],[1,128,115],[4,128,110],[98,118,122],[327,138,122],[13,128,155],[14,128,156],[61,106,155],[291,150,155],
      [234,55,140],[93,55,160],[132,60,178],[58,67,192],[172,76,203],[136,85,209],[150,97,214],[149,106,217],[176,114,219],[148,122,219],[152,128,220],
      [377,134,219],[400,142,219],[378,150,217],[379,159,214],[365,171,209],[397,180,203],[288,189,192],[361,196,178],[323,201,160],[454,201,140]])set(i,x,y);
    async function observe(time,reason=null,paused=false){const image=await createImageBitmap(canvas);try{panel.observe({sourceTime:time,points:p,count:1,image},{calibrated:true,reason,paused});}finally{image.close();}}
    // Regression: a valid calibration image must survive even if speech resumes immediately.
    paint(8);let calibrationSeed=false,initialOnlyStatus=false,rejectedSeed=false;
    let seedImage=await createImageBitmap(canvas);
    const seedData={sourceTime:.1,points:p,count:1,image:seedImage};
    const seedContext={calibrated:false,calibrationAccepted:true,calibrationCount:1,reason:null,paused:false};
    panel.observe(seedData,seedContext);seedImage.close();
    if(panel.summary().storedRevisions!==1||panel.summary().baselineOrigin!=='admitted calibration sample')throw Error('Calibration reference was discarded');
    calibrationSeed=true;
    for(let i=2;i<=12;i++){
      const image=await createImageBitmap(canvas);panel.observe({sourceTime:i/10,points:p,count:1,image},{calibrated:i>=8,calibrationCount:Math.min(i,8),reason:'mouth open',paused:false});image.close();
    }
    if(panel.summary().updates!==0||panel.summary().storedRevisions!==1)throw Error('Speech bypassed the update gates');
    panel.setRunState('stopped');
    if(!document.getElementById('appearanceStatus').textContent.includes('no later sample qualified')||!document.getElementById('appearanceCandidateFigure').hidden)throw Error('Initial-only outcome was not explained');
    if(document.getElementById('appearanceStats').textContent.includes('Waiting for calibration'))throw Error('Stale calibration prompt');
    initialOnlyStatus=true;panel.reset();
    // An admitted landmark observation still needs valid texture pixels.
    paint(0,0);seedImage=await createImageBitmap(canvas);panel.observe({...seedData,image:seedImage},seedContext);seedImage.close();
    if(panel.summary().storedRevisions!==0||!panel.summary().rejected['Clipped or dark skin sample'])throw Error('Dark seed was accepted');
    rejectedSeed=true;panel.reset();
    paint(8);for(let i=0;i<=4;i++)await observe(i/10);
    const baseline=panel.summary();if(baseline.storedRevisions!==1)throw Error('Missing baseline: '+JSON.stringify(baseline));
    paint(14);for(let i=5;i<=14;i++)await observe(i/10);
    const learned=panel.summary();if(learned.updates<1)throw Error('Missing candidate: '+JSON.stringify(learned));
    const count=learned.storedRevisions;await observe(1.5,null,true);if(panel.summary().storedRevisions!==count)throw Error('Pause mutated history');
    for(let i=16;i<=20;i++)await observe(i/10,'mouth open');
    if(panel.summary().storedRevisions!==count)throw Error('Open mouth mutated history');
    paint(14,200);for(let i=21;i<=27;i++)await observe(i/10);
    if(panel.summary().storedRevisions!==count||!panel.summary().rejected['Lighting changed by more than 8%'])throw Error('Lighting gate failed');
    const h=panel.history;let protectedPixels=0;
    for(const entry of h.entries)for(let i=0;i<h.mask.length;i++)if(!h.mask[i]){for(let c=0;c<4;c++)if(entry.pixels[i*4+c]!==h.initial[i*4+c])throw Error('Protected pixel changed');protectedPixels++;}
    panel.render();return {syntheticFixture:true,calibrationSeed,initialOnlyStatus,rejectedSeed,revisions:count,protectedPixels,previewOnly:learned.renderedMouth===false,noPixelExport:learned.revisions.every(e=>e.pixels===undefined)};
  });
  assert(result.revisions>1);assert.equal(await page.locator('#appearanceTimeline button').count(),result.revisions);
  await page.check('#showInitial');assert(await page.evaluate(()=>{
   const a=document.querySelector('#appearanceInitial').getContext('2d').getImageData(0,0,128,128).data,b=document.querySelector('#appearanceSelected').getContext('2d').getImageData(0,0,128,128).data;return a.every((v,i)=>v===b[i]);
  }));
  await page.uncheck('#showInitial');await page.locator('#appearanceTimeline button').first().click();assert((await page.locator('#revisionLabel').textContent()).includes('Revision 0'));
  await page.evaluate(()=>window.fixturePanel.reset());assert.equal(await page.locator('#appearanceTimeline button').count(),0);
  await page.setViewportSize({width:390,height:844});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  assert(requests.every(r=>r.method==='GET'&&new URL(r.url).origin===origin&&!r.url.endsWith('.mp4')&&!r.url.endsWith('.task')));
  assert.equal(errors.length,0,errors.join('\n'));console.log(JSON.stringify({...result,passive:true,tabKeyboard:true,mediaRemainsVisible:true,pause:true,lightingGate:true,openMouthGate:true,comparison:true,clear:true,mobile:true,noUpload:true,errors}));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
