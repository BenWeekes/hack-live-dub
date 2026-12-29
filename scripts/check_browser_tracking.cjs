// Opt-in controlled tracking comparison; synthetic warp consistency is not ground truth.
'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict');
if(process.env.LIVE_DUB_BROWSER_TESTS!=='1'||!fs.readFileSync('/proc/self/cgroup','utf8').includes('mouth-live.slice'))throw Error('Opt in under mouth-live.slice');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME_BINARY,headless:true,args:['--no-sandbox','--disable-dev-shm-usage','--enable-unsafe-swiftshader','--use-angle=swiftshader']});
 try{
  const url=process.argv[2]||'http://127.0.0.1:8878/browser-test.html',options={};
  if(process.env.LIVE_DUB_TEST_USERNAME)options.httpCredentials={username:process.env.LIVE_DUB_TEST_USERNAME,password:process.env.LIVE_DUB_TEST_PASSWORD};
  const context=await browser.newContext(options);
  if(new URL(url).hostname==='127.0.0.1')await context.route(new URL(url).origin+'/**',r=>r.continue({headers:{...r.request().headers(),'X-Live-Dub-User':'local-review-verification'}}));
  const page=await context.newPage();await page.goto(url);const modes=['full-640','full-960','full-1280','face-640'];
  const results=await page.evaluate(async({modes,gpu})=>{
   const video=document.createElement('video');video.muted=true;video.src=new URL('browser-mouth/reference.mp4',location.href).href;
   await new Promise((resolve,reject)=>{video.onloadeddata=resolve;video.onerror=reject;});
   const width=video.videoWidth,height=video.videoHeight,canvas=new OffscreenCanvas(width,height),ctx=canvas.getContext('2d');
   const rigid=[1,4,33,133,263,362,168],boundary=[234,93,132,58,172,136,150,152,379,365,397,288,361,323,454],mouth=[61,291,13,14,78,308];
   const stats=a=>{a.sort((x,y)=>x-y);return {count:a.length,p50:a[Math.floor(a.length*.5)],p95:a[Math.min(a.length-1,Math.floor(a.length*.95))],max:a.at(-1)};};
   const all=[];
   for(const delegate of (gpu?['CPU','GPU']:['CPU']))for(const mode of modes){
    const worker=new Worker(new URL('browser-tracker.js',location.href));
    const call=(data,transfers=[])=>new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('Worker timeout')),45000);worker.onmessage=e=>{clearTimeout(timer);if(e.data.type.endsWith('error'))reject(Error(e.data.error));else resolve(e.data);};worker.onerror=()=>{clearTimeout(timer);reject(Error('Worker failed'));};worker.postMessage(data,transfers);});
    const result={delegate,mode,timing:[],rigid:[],boundary:[],mouth:[],repeat:[],refined:0,missing:0};
    try{
     await call({type:'init',delegate,mode,model:new URL('browser-assets/face_landmarker.task',location.href).href});let stamp=0;
     for(const time of [1,12.633333]){
      video.currentTime=time;await new Promise(resolve=>video.onseeked=resolve);let baseline;
      const transforms=[[0,0,0,1],[0,0,0,1],[0,0,0,1],[12,-8,.015,1.015],[-10,6,-.02,.985],[0,0,0,1]];
      for(const [dx,dy,angle,scale] of transforms){
       const a=Math.cos(angle)*scale,b=Math.sin(angle)*scale,tx=width/2-a*width/2+b*height/2+dx,ty=height/2-b*width/2-a*height/2+dy;
       ctx.resetTransform();ctx.clearRect(0,0,width,height);ctx.setTransform(a,b,-b,a,tx,ty);ctx.drawImage(video,0,0);ctx.resetTransform();
       const image=await createImageBitmap(canvas),data=await call({type:'frame',image,timestamp:stamp+=34,sourceTime:time,sceneEpoch:0},[image]);data.image.close();
       result.timing.push(data.ms);if(data.tracking?.refined)result.refined++;
       if(data.count!==1){result.missing++;continue;}
       const p=data.points.map(v=>[v.x*width,v.y*height]);if(!baseline){baseline=p;continue;}
       const error=i=>Math.hypot(p[i][0]-(a*baseline[i][0]-b*baseline[i][1]+tx),p[i][1]-(b*baseline[i][0]+a*baseline[i][1]+ty));
       for(const [name,ids] of [['rigid',rigid],['boundary',boundary],['mouth',mouth]])result[name].push(...ids.map(error));
       if(!dx&&!dy&&!angle&&scale===1)result.repeat.push(...rigid.map(error));
      }
     }
     for(const key of ['timing','rigid','boundary','mouth','repeat'])result[key]=stats(result[key]);
    }catch(error){result.error=String(error.message).slice(0,200);}finally{worker.terminate();}
    all.push(result);
   }
   video.removeAttribute('src');video.load();return {source:[width,height],units:{timing:'ms',rigid:'source pixels',boundary:'source pixels',mouth:'source pixels',repeat:'source pixels'},scope:'Two source frames with known 2D warps and repeats; consistency only, not anatomical accuracy or sustained throughput',results:all};
  },{modes,gpu:process.env.LIVE_DUB_TRACKING_GPU==='1'});
  fs.mkdirSync('.run/browser-tracking',{recursive:true});fs.writeFileSync('.run/browser-tracking/benchmark.json',JSON.stringify(results,null,2));console.log(JSON.stringify(results));
  assert(results.results.filter(r=>r.delegate==='CPU').every(r=>!r.error&&r.missing===0),'CPU option failed');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
