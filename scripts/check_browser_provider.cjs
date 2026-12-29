// Explicit paid-provider transport trial. No tokens, captions or URLs in output.
'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict');
if(process.env.LIVE_DUB_PROVIDER_TESTS!=='1'||!fs.readFileSync('/proc/self/cgroup','utf8').includes('mouth-live.slice'))throw Error('Opt in under mouth-live.slice');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME_BINARY,headless:true,args:['--no-sandbox','--disable-dev-shm-usage','--autoplay-policy=no-user-gesture-required']});
 try{
  const url=process.argv[2]||'http://127.0.0.1:8878/browser-test.html',options={};
  if(process.env.LIVE_DUB_TEST_USERNAME)options.httpCredentials={username:process.env.LIVE_DUB_TEST_USERNAME,password:process.env.LIVE_DUB_TEST_PASSWORD};
  const context=await browser.newContext(options);
  if(new URL(url).hostname==='127.0.0.1')await context.route(new URL(url).origin+'/**',r=>r.continue({headers:{...r.request().headers(),'X-Live-Dub-User':'local-review-verification'}}));
  const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.name));await page.goto(url);await page.waitForFunction(()=>window.liveDubBrowserReport);
  let tokens=0,mediaPosts=0;page.on('request',r=>{if(r.url().endsWith('/api/browser-token'))tokens++;else if(r.method()==='POST'&&!r.url().endsWith('/stop'))mediaPosts++;});
  assert.equal(tokens,0);await page.locator('summary').filter({hasText:'Direct browser translation'}).click();
  for(const provider of (process.env.LIVE_DUB_TEST_PROVIDER||'palabra,gemini').split(',')){
   await page.selectOption('#provider',provider);await page.click('#providerRun');
   await page.waitForFunction(()=>!document.querySelector('#providerRun').disabled,null,{timeout:60000});
   const metrics=await page.evaluate(()=>window.liveDubBrowserReport().directProvider);console.log(JSON.stringify(metrics));
   assert(metrics.inputSeconds>20,'No source streaming');assert(metrics.outputSeconds>1,'No translated provider audio');assert.equal(metrics.mouthConnected,false);
  }
  assert.equal(mediaPosts,0,'Audio was posted to controller');assert.equal(errors.length,0);console.log('Direct provider trial passed');
 }finally{await browser.close();}
})().catch(e=>{console.error(e.name+': '+e.message);process.exitCode=1;});
