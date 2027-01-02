// Opt-in check of the prepared Daniel watch fixture; no capture/provider calls.
'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict');
if(process.env.LIVE_DUB_BROWSER_TESTS!=='1')throw Error('Opt in with LIVE_DUB_BROWSER_TESTS=1');
if(!fs.readFileSync('/proc/self/cgroup','utf8').includes('mouth-live.slice'))throw Error('Run Chrome inside mouth-live.slice');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const url=process.argv[2];if(!url)throw Error('Supply the prepared watch-page URL');
(async()=>{
 fs.mkdirSync('.run/mask-dynamic-lab',{recursive:true});
 const browser=await chromium.launch({executablePath:process.env.CHROME_BINARY||undefined,headless:true,args:['--no-sandbox','--disable-dev-shm-usage','--disable-gpu']});
 try{
  const options={viewport:{width:1500,height:1000}};
  if(process.env.LIVE_DUB_TEST_USERNAME)options.httpCredentials={username:process.env.LIVE_DUB_TEST_USERNAME,password:process.env.LIVE_DUB_TEST_PASSWORD};
  const context=await browser.newContext(options);
  if(new URL(url).hostname==='127.0.0.1')await context.route(new URL(url).origin+'/**',r=>r.continue({headers:{...r.request().headers(),'X-Live-Dub-User':'local-review-verification'}}));
  const page=await context.newPage();let errors=[],starts=[];
  page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.url().includes('/api/start'))starts.push(r.url())});
  const base=new URL('./',url).href;
  assert.equal((await page.goto(url,{waitUntil:'networkidle'})).status(),200);
  await page.waitForFunction(()=>document.querySelectorAll('.keyframe').length>=2);
  assert.equal(await page.locator('video').count(),1);assert(await page.locator('video').evaluate(v=>v.paused&&!v.autoplay&&v.controls));
  const main=await page.locator('main').boundingBox(),history=await page.locator('.history').boundingBox();assert(history.x>main.x+main.width);
  const timeline=await (await context.request.get(base+'timeline.json')).json();
  const seek=async t=>{await page.locator('#keyframe-main').evaluate((v,t)=>v.currentTime=t,t);await page.waitForFunction(t=>document.querySelector('#keyframe-time').textContent.includes('review '+t.toFixed(2)+'s'),t)};
  await seek(12);assert.equal(await page.locator('.keyframe').count(),3);assert(await page.locator('[data-applied="true"]').count()>0);
  await seek(19);assert.equal(await page.locator('.keyframe').count(),4);
  const time=await page.locator('video').evaluate(v=>v.currentTime);await page.locator('.keyframe button').first().click();assert.equal(await page.locator('video').evaluate(v=>v.currentTime),time);assert(await page.locator('video').evaluate(v=>v.paused));
  await seek(0);assert.equal(await page.locator('.keyframe').count(),2);
  await page.locator('summary').filter({hasText:'Recording and details'}).click();
  await page.selectOption('[data-keyframe-mode]','light_adaptive');await page.waitForFunction(()=>document.querySelector('video').readyState>=1);assert(await page.locator('video').evaluate(v=>v.paused));assert((await page.locator('video').getAttribute('src')).endsWith('light_adaptive-watch.mp4'));
  await seek(6);assert((await page.locator('#keyframe-events').textContent()).includes('3.50s'));
  await page.selectOption('[data-keyframe-mode]','natural_collect');await page.waitForFunction(()=>document.querySelector('video').readyState>=1);await seek(12);assert((await page.locator('#keyframe-applied').textContent()).includes('#1 100%'));
  await page.selectOption('[data-keyframe-mode]','natural_adaptive');await page.waitForFunction(()=>document.querySelector('video').readyState>=1);await seek(16);await page.screenshot({path:'.run/mask-dynamic-lab/watch-desktop.png',fullPage:true});
  await page.setViewportSize({width:390,height:844});await page.reload({waitUntil:'networkidle'});await page.waitForFunction(()=>document.querySelectorAll('.keyframe').length>=2);assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));assert(await page.locator('video').evaluate(v=>v.paused));
  await page.screenshot({path:'.run/mask-dynamic-lab/watch-mobile.png',fullPage:true});
  assert.deepEqual(errors,[]);assert.deepEqual(starts,[]);
  console.log(JSON.stringify({publicPage:true,singleVideo:true,historyOnRightDesktop:true,historyGrows:true,rewindHidesFuture:true,actualWeights:true,inspectPassive:true,sourceOffset:true,switchPassive:true,lightingEvents:true,collectionControl:true,mobile:true,errors,sessionStarts:starts.length}));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
