import {runModelTest} from './browser-model.js';
import {AppearancePanel} from './browser-appearance.js';
import {BrowserMouth,loadMouthAssets} from './browser-mouth.js';
import {ReplayAudio} from './browser-replay.js';
import {MouthMaterials} from './browser-materials.js';
import {MouthBank,prepareBankGPU,patchPoints} from './browser-mouth-bank.js';
import {ProviderTrial} from './browser-provider.js';
const $=id=>document.getElementById(id), video=$('video');
const appearance=new AppearancePanel();appearance.reset();
const materials=new MouthMaterials();
const names={decode:'Video decode / cadence',tracking:'Face tracking',calibration:'Neutral capture',render:'WebGPU video rendering',a2c:'Local audio → A2C',rig:'Personalized rig / texture fitting',composite:'Generated-mouth composite',translation:'Live translation / output RTC'};
let report, current=null, modelWorker=null, modelTimer=null,providerTrial=null;
function resetReport(){
  report={version:1,created:new Date().toISOString(),environment:{userAgent:navigator.userAgent,
    secureContext:isSecureContext,webgpu:!!navigator.gpu,offscreenCanvas:typeof OffscreenCanvas!=='undefined',
    videoFrameCallback:typeof video.requestVideoFrameCallback==='function',crossOriginIsolated},
    stages:Object.fromEntries(Object.keys(names).map(k=>[k,{status:'not tested',detail:''}])),metrics:{},events:[]};
  for(const k of ['rig','composite'])setStage(k,'not tested','Enable Render personalized mouth and press Start.');
  setStage('translation','not tested','Replay is prerecorded. A separate explicit direct-provider audio test is available; live mouth scheduling and output RTC are not connected.');
}
function log(message){
  const event={at:new Date().toISOString(),message};report.events.push(event);if(report.events.length>100)report.events.shift();
  $('log').textContent=report.events.map(e=>e.at.slice(11,23)+' '+e.message).join('\n');
  console.info('[LiveDub browser test]',message);
}
function setStage(key,status,detail=''){report.stages[key]={status,detail};}
function stat(values){if(!values?.length)return null;const a=[...values].sort((x,y)=>x-y);return {count:a.length,p50_ms:+a[Math.floor((a.length-1)*.5)].toFixed(2),p95_ms:+a[Math.floor((a.length-1)*.95)].toFixed(2),max_ms:+a.at(-1).toFixed(2)};}
function sample(run,key,value){const a=run.samples[key]??=[];if(a.length<2000)a.push(value);}
function refresh(){
  const r=current;
  report.appearance=appearance.summary();appearance.render();
  report.materials=materials.summary();materials.render();
  const bank=r?.mouth?.bank;
  if(bank){
   $('mouthBankState').textContent=`${bank.entries.length}/24 real mouth images · ${bank.accepted} accepted · ${bank.rendered} image-composite frames · ${bank.fallback} mesh fallbacks. ${bank.lastReason}.`;
   const signature=bank.generation+':'+bank.accepted;
   if($('mouthBankHistory').dataset.signature!==signature){
    $('mouthBankHistory').dataset.signature=signature;$('mouthBankHistory').replaceChildren();
    for(const entry of [...bank.entries].sort((a,b)=>a.time-b.time)){
     const figure=document.createElement('figure'),canvas=document.createElement('canvas'),caption=document.createElement('figcaption');canvas.width=192;canvas.height=128;canvas.style.width='192px';canvas.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(entry.pixels),192,128),0,0);
     figure.dataset.slot=entry.slot;caption.dataset.label=`${entry.time.toFixed(2)}s · opening ${entry.gap.toFixed(2)}`;caption.textContent=caption.dataset.label;figure.append(canvas,caption);$('mouthBankHistory').append(figure);
    }
   }
  }
  if(bank)for(const figure of $('mouthBankHistory').children){const used=bank.active.find(item=>item.slot===Number(figure.dataset.slot));figure.style.outline=used?'2px solid #67cdb6':'';const caption=figure.querySelector('figcaption');caption.textContent=caption.dataset.label+(used?` · used ${Math.round(used.weight*100)}%`:'');}
  report.styleControls={realMouthMode:$('mouthAppearance').value,collectRealMouth:$('collectMouthBank').checked,freezeBank:$('freezeMouthBank').checked,colourReference:$('colourReference').value,colourMatch:Number($('colourMatch').value)/100,textureContrast:Number($('textureContrast').value)/100,fitOpening:$('fitOpening').checked,openingTrim:Number($('openingTrim').value)/100};
  const opening=r?.mouth?.opening?.summary()??report.mouth?.opening;
  $('openingState').textContent=opening?`Opening range: ${opening.ready?'fitted':'collecting'} · ${opening.sourceSamples} source / ${opening.driverSamples} translated samples · automatic ×${opening.automaticScale.toFixed(2)} · applied ×${opening.effectiveScale.toFixed(2)}. Timing still follows translated audio.`:'Opening range: waiting for source and translated mouth samples.';
  if(r){
    report.replay={language:r.language,loops:r.loops,seeks:r.seeks,audio:r.audio?.summary(),mode:$('duration').value};
    if(r.mouth)report.mouth=r.mouth.summary();
    report.metrics={...report.metrics,frames:r.frames,trackingSent:r.sent,trackingResults:r.results,gpuBusySkips:r.gpuSkips??0,
      trackingBusySkips:r.busySkips,decodedFramesSkipped:r.skipped,faceMissing:r.missing,multipleFaces:r.multiple,
      calibrationAccepted:r.calibration.count,calibrationRejected:r.calibration.rejected,
      trackingResolution:r.trackSize,sourceSize:[video.videoWidth,video.videoHeight],
      timings:Object.fromEntries(Object.entries(r.samples).map(([k,v])=>[k,stat(v)]))};
  }
  $('meshCalibrationState').textContent=report.mouth?`Mouth mesh: ${report.mouth.calibrationTextures} calibration images combined; ${report.mouth.generatedFrames} generated frames. The history below counts separate, later exterior refinements.`:'The mouth mesh’s calibration atlas and this exterior-candidate history are separate.';
  $('stages').replaceChildren(...Object.entries(names).map(([key,name])=>{
    const tr=document.createElement('tr');for(const text of [name,report.stages[key].status,report.stages[key].detail]){const td=document.createElement('td');td.textContent=text;tr.append(td);}return tr;
  }));
  $('report').value=JSON.stringify(report,null,2);
}
function active(r){return current===r&&!r.abort.signal.aborted;}
function cleanupLateStream(stream,r){if(!active(r)){stream.getTracks().forEach(t=>t.stop());throw new DOMException('Stopped','AbortError');}return stream;}
function deadline(promise,r,ms,label){
  return new Promise((resolve,reject)=>{
    const done=()=>{clearTimeout(timer);r.abort.signal.removeEventListener('abort',cancel);};
    const cancel=()=>{done();reject(new DOMException('Stopped','AbortError'));};
    const timer=setTimeout(()=>{done();reject(new Error(label+' timed out'));},ms);
    r.abort.signal.addEventListener('abort',cancel,{once:true});
    if(r.abort.signal.aborted)cancel();
    Promise.resolve(promise).then(x=>{done();resolve(x);},e=>{done();reject(e);});
  });
}
async function loadScript(src,r){
  if(window.AgoraRTC)return;
  await deadline(new Promise((resolve,reject)=>{
    const script=document.createElement('script');script.src=src;script.onload=resolve;script.onerror=()=>reject(new Error('Agora SDK load failed'));
    r.script=script;document.head.append(script);
  }),r,20000,'Agora SDK');
}
async function openSource(r){
  const source=$('source').value;report.input=source;
  if(source==='camera'){
    const stream=cleanupLateStream(await deadline(navigator.mediaDevices.getUserMedia({video:{width:{ideal:1280},height:{ideal:720}},audio:false}).then(s=>cleanupLateStream(s,r)),r,30000,'Camera permission'),r);
    r.stream=stream;video.srcObject=stream;
  }else if(source==='agora'){
    const appId=$('appId').value.trim(),channel=$('channel').value.trim(),token=$('token').value.trim(),publisher=$('publisher').value.trim();
    if(!/^[a-f0-9]{32}$/i.test(appId)||!channel||!publisher)throw new Error('Enter App ID, channel and publisher UID');
    await loadScript('https://download.agora.io/sdk/release/AgoraRTC_N-4.23.4.js',r);
    if(!active(r))throw new DOMException('Stopped','AbortError');
    AgoraRTC.setLogLevel(4);AgoraRTC.disableLogUpload();
    const rtc=AgoraRTC.createClient({mode:'rtc',codec:'vp8'});r.rtc=rtc;
    let resolveTrack;
    const ready=new Promise(resolve=>resolveTrack=resolve);
    let subscribing=false;
    const subscribe=async(user,type)=>{
      if(!active(r)||type!=='video'||String(user.uid)!==publisher||subscribing)return;
      subscribing=true;
      try{await rtc.subscribe(user,'video');if(!active(r))return;const track=user.videoTrack.getMediaStreamTrack();r.stream=new MediaStream([track]);video.srcObject=r.stream;resolveTrack();}
      catch{log('Agora video subscription failed');subscribing=false;}
    };
    rtc.on('user-published',subscribe);
    // Stop during join still leaves the eventual channel immediately.
    try{await deadline(rtc.join(appId,channel,token||null,null).then(async()=>{if(!active(r))await rtc.leave();}),r,30000,'Agora join');}
    catch{throw new Error('Agora join failed or timed out; verify channel and subscriber token locally');}
    if(!active(r))throw new DOMException('Stopped','AbortError');
    for(const user of rtc.remoteUsers)if(user.hasVideo)subscribe(user,'video');
    await deadline(ready,r,30000,'Selected publisher');
    rtc.on('user-unpublished',(user,type)=>{if(type==='video'&&String(user.uid)===publisher)stop('Selected publisher stopped video');});
  }else{
    if(source==='file'){
      const file=$('file').files[0];if(!file)throw new Error('Select a local video first');
      r.url=URL.createObjectURL(file);video.src=r.url;
    }else if(r.mouthAssets?.media){r.url=URL.createObjectURL(new Blob([r.mouthAssets.media],{type:'video/mp4'}));video.src=r.url;}
    else video.src='review/ben2-20261219/source.mp4';
  }
  video.loop=['clip','file'].includes(source)&&$('duration').value==='loop';
  video.muted=r.audio?true:!(r.mouthAssets?.reference&&$('referenceAudio').checked);
  await deadline(video.play(),r,30000,'Video startup');
  if(r.audio)await r.audio.enable($('referenceAudio').checked,video);
  if(!active(r))throw new DOMException('Stopped','AbortError');
  report.source={width:video.videoWidth,height:video.videoHeight,duration:Number.isFinite(video.duration)?video.duration:null};
  setStage('decode','running','Cadence uses decoded media timestamps; wall-clock gaps are measured separately.');
}
async function initTracker(r){
  if($('delegate').value==='Off'){setStage('tracking','not tested','Disabled by selection');return;}
  const t=performance.now();
  try{
    // MediaPipe's pinned WASM loader calls importScripts; it needs a classic worker.
    const worker=new Worker(new URL('./browser-tracker.js',import.meta.url));r.worker=worker;
    await deadline(new Promise((resolve,reject)=>{
      worker.onmessage=({data})=>{
        if(!active(r)){data.image?.close();return;}
        if(data.type==='ready'){r.trackerReady=true;resolve();}
        else if(data.type==='init-error')reject(new Error(data.error));
        else if(data.type==='result'){r.busy=false;if(data.sceneEpoch!==r.sceneEpoch){data.image.close();return;}r.results++;report.tracking.lastObservation=data.tracking;if(data.tracking?.refined)report.tracking.refinedResults=(report.tracking.refinedResults??0)+1;if(data.tracking?.refusal)report.tracking.refinementRejected=(report.tracking.refinementRejected??0)+1;sample(r,'trackingInference',data.ms);if(data.tracking?.coarse_ms!==undefined)sample(r,'trackingCoarse',data.tracking.coarse_ms);if(data.tracking?.refinement_ms!==undefined)sample(r,'trackingCrop',data.tracking.refinement_ms);sample(r,'trackingRoundTrip',performance.now()-r.sentAt);try{onLandmarks(r,data);drawMouth(r,data);}finally{data.image.close();}}
        else if(data.type==='frame-error'){r.busy=false;setStage('tracking','failed',data.error);log('Tracking frame failed: '+data.error);r.trackerReady=false;worker.terminate();refresh();}
      };
      worker.onerror=()=>{r.busy=false;r.trackerReady=false;reject(new Error('Tracking worker failed'));if(active(r)){setStage('tracking','failed','Tracking worker failed');refresh();}};
      worker.postMessage({type:'init',delegate:$('delegate').value,mode:$('trackingMode').value,model:new URL('browser-assets/face_landmarker.task',location.href).href});
    }),r,45000,'Tracking initialization');
    if(active(r)){report.tracking={requestedDelegate:$('delegate').value,mode:$('trackingMode').value,library:'MediaPipe Tasks Vision 0.10.21',model:'face_landmarker.task',init_ms:performance.now()-t};setStage('tracking','ready','Local worker; one frame in flight. '+$('trackingMode').selectedOptions[0].text+' · '+$('delegate').value);}
  }catch(error){if(active(r)){r.worker?.terminate();r.trackerReady=false;setStage('tracking','failed',String(error.message).slice(0,300));log('Tracking initialization failed: '+String(error.message).slice(0,300));}}
}
async function initGPU(r){
  try{
    if(!navigator.gpu)throw new Error('WebGPU API unavailable');
    const adapter=await navigator.gpu.requestAdapter();if(!active(r))return;
    if(!adapter)throw new Error('No WebGPU adapter returned');
    const device=await adapter.requestDevice();if(!active(r)){device.destroy();return;}
    r.device=device;
    const info=adapter.info;report.gpu={vendor:info?.vendor,architecture:info?.architecture,description:info?.description,isFallbackAdapter:adapter.isFallbackAdapter};
    const ctx=$('gpu').getContext('webgpu');if(!ctx)throw new Error('WebGPU canvas unavailable');r.gpuContext=ctx;
    const format=navigator.gpu.getPreferredCanvasFormat();ctx.configure({device,format,alphaMode:'opaque',usage:GPUTextureUsage.RENDER_ATTACHMENT|GPUTextureUsage.COPY_SRC});
    const module=device.createShaderModule({code:`
      @vertex fn vs(@builtin(vertex_index) i:u32)->@builtin(position) vec4f {
        var p=array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3));return vec4f(p[i],0,1);
      }
      @group(0) @binding(0) var smp:sampler;
      @group(0) @binding(1) var tex:texture_external;
      @fragment fn fs(@builtin(position) pos:vec4f)->@location(0) vec4f {
        let dims=vec2f(textureDimensions(tex));return textureSampleBaseClampToEdge(tex,smp,pos.xy/dims);
      }`});
    const pipeline=await device.createRenderPipelineAsync({layout:'auto',vertex:{module,entryPoint:'vs'},fragment:{module,entryPoint:'fs',targets:[{format}]},primitive:{topology:'triangle-list'}});
    if(!active(r))return;
    r.pipeline=pipeline;r.sampler=device.createSampler({magFilter:'linear',minFilter:'linear'});
    device.addEventListener('uncapturederror',e=>{if(active(r))gpuFailed(r,e.error.message);});
    device.lost.then(info=>{if(active(r))gpuFailed(r,'Device lost: '+info.reason);});
    setStage('render','ready','Actual WebGPU external-video texture pass; no mesh/warp yet.');$('gpuState').textContent='Ready';
  }catch(error){if(active(r))gpuFailed(r,error.message);}
}
function gpuFailed(r,message){r.pipeline=null;setStage('render','failed',String(message).slice(0,250));$('gpuState').textContent='WebGPU unavailable · original video remains above';log('WebGPU: '+String(message).slice(0,250));refresh();}
function drawGPU(r){
  if(r.mouth&&r.trackerReady)return;
  if(!r.pipeline)return;
  // Bound submissions as well as tracking. A slow GPU must not accumulate work.
  if((r.gpuInFlight??0)>=2){r.gpuSkips=(r.gpuSkips??0)+1;return;}
  const t=performance.now();
  try{
    const canvas=$('gpu');if(canvas.width!==video.videoWidth||canvas.height!==video.videoHeight){canvas.width=video.videoWidth;canvas.height=video.videoHeight;}
    const externalTexture=r.device.importExternalTexture({source:video});
    const group=r.device.createBindGroup({layout:r.pipeline.getBindGroupLayout(0),entries:[{binding:0,resource:r.sampler},{binding:1,resource:externalTexture}]});
    const encoder=r.device.createCommandEncoder(),pass=encoder.beginRenderPass({colorAttachments:[{view:r.gpuContext.getCurrentTexture().createView(),clearValue:{r:0,g:0,b:0,a:1},loadOp:'clear',storeOp:'store'}]});
    pass.setPipeline(r.pipeline);pass.setBindGroup(0,group);pass.draw(3);pass.end();r.device.queue.submit([encoder.finish()]);
    sample(r,'gpuEncodeSubmit',performance.now()-t);r.rendered++;setStage('render','running',r.rendered+' full-frame WebGPU passes; queue completion is not a hardware GPU timestamp.');
    r.gpuInFlight=(r.gpuInFlight??0)+1;
    const start=performance.now(),measure=r.frames%10===0;
    r.device.queue.onSubmittedWorkDone().then(()=>{if(active(r)&&measure)sample(r,'gpuQueueCompletion',performance.now()-start);}).catch(()=>{}).finally(()=>r.gpuInFlight--);
  }catch(error){gpuFailed(r,error.message);}
}
function clearCalibration(r){r.sceneEpoch=(r.sceneEpoch??0)+1;r.calibration={count:0,rejected:{},last:null,lastAccepted:-Infinity};r.mouth?.clear();materials.reset();appearance.reset();appearance.setRunState('running');$('neutral').removeAttribute('src');$('neutral').style.display='none';$('calibration').textContent='Neutral capture: waiting.';setStage('calibration','waiting','Eight stable neutral samples required.');}
function drawMouth(r,data){
  if(!r.mouth)return;
  const start=performance.now();
  try{
    materials.mode=$('colourReference').value;
    r.mouth.bank.frozen=$('freezeMouthBank').checked;
    const drew=r.mouth.draw(data,{appearanceMode:$('mouthAppearance').value,collectBank:$('collectMouthBank').checked,samples:r.calibration.count,history:appearance.history,applyAppearance:$('applyAppearance').checked,materials:$('applyMaterials').checked?materials:null,colourMatch:Number($('colourMatch').value)/100,textureContrast:Number($('textureContrast').value)/100,fitOpening:$('fitOpening').checked,openingTrim:Number($('openingTrim').value)/100,repeatable:['clip','file'].includes(report.input)});
    if(drew){
      const info=r.mouth.summary();r.rendered++;
      setStage('rig',info.ready?'fitted':'calibrating','Local median identity mapping and averaged neutral texture atlas: '+info.calibrationTextures+' captures.');
      setStage('composite',info.generatedFrames?'rendering':'warming',info.generatedFrames+' generated mesh frames; '+info.originalFrames+' original-only frames. '+info.lastReason);
      setStage('render','running','WebGPU full-frame source + morphed mouth mesh; matching tracked source bitmap.');
      $('gpuState').textContent=info.lastReason;
    }
    sample(r,'mouthCompositeSubmit',performance.now()-start);
  }catch(error){log('Mouth compositor failed: '+String(error.message).slice(0,250));setStage('composite','failed',String(error.message).slice(0,250));r.mouth.close();r.mouth=null;$('gpuState').textContent='Mouth compositor failed · original source only';}
}
function onLandmarks(r,data){
  r.lastPoints=data.points;r.lastPointTime=data.sourceTime;
  if(data.count!==1){if(data.count>1)r.multiple++;else r.missing++;appearance.observe(data,{calibrated:r.calibration.count>=8,calibrationCount:r.calibration.count,paused:!$('learnAppearance').checked,reason:'Missing or multiple faces'});materials.observe(data);return;}
  const p=data.points,c=r.calibration,dist=(a,b)=>Math.hypot(p[a].x-p[b].x,p[a].y-p[b].y);
  const width=dist(61,291),gap=dist(13,14)/width,left=p[33].x,right=p[263].x;
  const frontal=(p[1].x-left)/(right-left),anchors=[33,133,362,263,168,6,197,195,5,4,1,98,327];
  const motion=c.last ? Math.max(...anchors.map(i=>Math.hypot(p[i].x-c.last[i].x,p[i].y-c.last[i].y))) : Infinity;
  c.last=p;
  let reason=width<.035?'small face':gap>=.075?'mouth open':frontal<.3||frontal>.7?'turned face':motion>.012?'moving':null;
  if(p[152].y>.94||Math.min(...p.map(x=>x.x))<.01||Math.max(...p.map(x=>x.x))>.99)reason='face clipped';
  let calibrationAccepted=false;
  const observeAppearance=()=>{
    const appearanceStart=performance.now();
    appearance.observe(data,{calibrated:c.count>=8,calibrationAccepted,calibrationCount:c.count,reason,paused:!$('learnAppearance').checked,repeatable:['clip','file'].includes(report.input)});
    materials.observe(data,{enabled:$('learnAppearance').checked,calibrationAccepted,reason,repeatable:['clip','file'].includes(report.input)});
    sample(r,'appearanceObserve',performance.now()-appearanceStart);
  };
  if(c.count>=8){observeAppearance();return;}
  if(reason){c.rejected[reason]=(c.rejected[reason]||0)+1;observeAppearance();return;}
  if(data.observationTime-c.lastAccepted<.1){observeAppearance();return;}
  c.lastAccepted=data.observationTime;c.count++;calibrationAccepted=true;data.calibrationAccepted=true;
  if(c.count===1){
    // Diagnostic crop of the current source, not a synthesized texture or replacement.
    const xs=p.map(v=>v.x),ys=p.map(v=>v.y),x=Math.max(0,Math.min(...xs)),y=Math.max(0,Math.min(...ys));
    const w=Math.min(1-x,Math.max(...xs)-x),h=Math.min(1-y,Math.max(...ys)-y);
    const canvas=document.createElement('canvas');canvas.width=160;canvas.height=Math.round(160*h*video.videoHeight/(w*video.videoWidth));
    canvas.getContext('2d').drawImage(data.image,x*data.image.width,y*data.image.height,w*data.image.width,h*data.image.height,0,0,canvas.width,canvas.height);
    $('neutral').src=canvas.toDataURL('image/jpeg',.85);$('neutral').style.display='block';
  }
  setStage('calibration',c.count===8?'capture complete':'collecting',c.count+'/8 stable neutral observations; '+(r.mouth?'used by the local mesh atlas.':'mouth composite is disabled in this run.'));
  $('calibration').textContent='Neutral capture: '+c.count+'/8';
  observeAppearance();
}
function drawMarkers(r,time){
  const canvas=$('markersCanvas');canvas.width=video.videoWidth;canvas.height=video.videoHeight;const ctx=canvas.getContext('2d');
  if(!$('markers').checked||!r.lastPoints||time-r.lastPointTime>.25)return;
  ctx.fillStyle='#63f7bd';for(const i of [1,4,33,263,61,291,13,14,152,234,454]){const p=r.lastPoints[i];ctx.beginPath();ctx.arc(p.x*canvas.width,p.y*canvas.height,2.5,0,Math.PI*2);ctx.fill();}
}
function tick(r,now,metadata){
  if(!active(r))return;
  const time=metadata?.mediaTime??video.currentTime;
  if(time!==r.lastMedia){
    if(r.lastMedia!==null&&time<r.lastMedia-.5){const wrapped=video.loop&&r.lastMedia>video.duration-.75&&time<.75;if(wrapped)r.loops++;else r.seeks++;r.sourceOffset+=Number.isFinite(video.duration)?video.duration:r.lastMedia;r.calibration.last=null;log(wrapped?'Replay loop '+r.loops+' · calibration retained':'Source seek · calibration retained');}
    const observationTime=r.sourceOffset+time,loopId=r.loops;
    if(r.lastMedia!==null&&time>r.lastMedia){sample(r,'mediaFrameInterval',(time-r.lastMedia)*1000);sample(r,'callbackWallInterval',now-r.lastWall);}
    r.audio?.sync(video);
    if(metadata&&r.presented!==null)r.skipped+=Math.max(0,metadata.presentedFrames-r.presented-1);
    r.presented=metadata?.presentedFrames??null;r.lastMedia=time;r.lastWall=now;r.frames++;
    drawGPU(r);drawMarkers(r,time);
    if(r.trackerReady){
      if(r.busy)r.busySkips++;
      else{
        r.busy=true;r.sentAt=performance.now();
        const trackWidth=Number($('trackingMode').value.split('-')[1])||640;
        const w=Math.min(r.mouth?Number($('renderWidth').value):$('trackingMode').value==='face-640'?1920:Math.max(640,trackWidth),video.videoWidth),h=Math.round(video.videoHeight*w/video.videoWidth);r.trackSize=[Math.min(trackWidth,w),Math.round(h*Math.min(trackWidth,w)/w)];
        const sceneEpoch=r.sceneEpoch;
        createImageBitmap(video,{resizeWidth:w,resizeHeight:h}).then(async image=>{
          if(!active(r)){image.close();return;}
          let trackingImage;
          try{
            if(w>trackWidth)trackingImage=await createImageBitmap(image,{resizeWidth:trackWidth,resizeHeight:Math.round(h*trackWidth/w)});
            if(!active(r)){image.close();trackingImage?.close();return;}
            sample(r,'bitmapTransferPrep',performance.now()-r.sentAt);r.sent++;r.worker.postMessage({type:'frame',image,trackingImage,timestamp:now,sourceTime:time,observationTime,loopId,sceneEpoch},trackingImage?[image,trackingImage]:[image]);
          }catch(error){image.close();trackingImage?.close();throw error;}
        }).catch(()=>{r.busy=false;if(active(r)){setStage('tracking','failed','Video frame transfer failed');r.trackerReady=false;}});
      }
    }
  }
  if(video.requestVideoFrameCallback)r.callback=video.requestVideoFrameCallback((n,m)=>tick(r,n,m));else r.raf=requestAnimationFrame(n=>tick(r,n));
}
async function start(){
  if(current)return;
  if(providerTrial&&!providerTrial.closed)return;
  if(modelWorker){$('state').textContent='Stop the model test before starting video.';return;}
  resetReport();
  const r={abort:new AbortController(),samples:{},frames:0,sent:0,results:0,rendered:0,busySkips:0,skipped:0,missing:0,multiple:0,lastMedia:null,presented:null,loops:0,seeks:0,sourceOffset:0,language:$('replayLanguage').value};current=r;
  $('start').disabled=true;$('stop').disabled=false;$('clear').disabled=false;$('modelRun').disabled=true;$('providerRun').disabled=true;
  for(const id of ['source','file','delegate','trackingMode','duration','mouthEnabled','renderWidth'])$(id).disabled=true;
  clearCalibration(r);$('state').textContent='Starting local stages…';log('Local test requested');refresh();
  r.initLimit=setTimeout(()=>{if(active(r))stop('Initialization deadline');},60000);
  try{
    // Warm tracker/GPU before playback so clip time is spent measuring, not downloading.
    await Promise.all([initTracker(r),deadline(initGPU(r),r,45000,'WebGPU initialization').catch(error=>{if(active(r))gpuFailed(r,error.message);})]);
    if(!active(r))return;
    if($('mouthEnabled').checked&&r.pipeline&&r.trackerReady){
      r.initializingMouth=true;
      setStage('rig','loading','Loading the demonstration mesh; no proprietary model download.');refresh();
      r.mouthAssets=await deadline(loadMouthAssets(r.abort.signal,$('source').value==='clip'),r,30000,'Mouth assets');
      const mouth=await deadline(BrowserMouth.create(r.device,r.gpuContext,$('gpu'),r.mouthAssets,r.abort.signal),r,30000,'Mouth renderer');
      if(!active(r)){mouth.close();return;}r.mouth=mouth;mouth.bank=new MouthBank();mouth.bank.makePoints=patchPoints;await prepareBankGPU(mouth.bank,mouth);if(!active(r)){mouth.close();return;}r.initializingMouth=false;
      if(Object.keys(r.mouthAssets.languages).length){r.audio=await deadline(ReplayAudio.create(r.mouthAssets.languages,r.abort.signal),r,20000,'Reference audio');if(!active(r)){r.audio.close();return;}r.audio.language=r.language;r.mouth.reference=r.mouthAssets.languages[r.language].motion;}
      report.articulation=$('source').value==='clip'?'Cached reference coefficients, not local A2C inference':'Neutral pose only; no audio driver connected';
      $('outputTitle').textContent=$('source').value==='clip'?'Browser-generated mouth · '+$('replayLanguage').selectedOptions[0].text+' replay':'Browser-generated mouth · neutral pose';
      $('sourceTitle').textContent='Original picture · reference soundtrack is selectable';
      setStage('rig','calibrating','Mesh loaded; waiting for local neutral identity capture.');
      $('gpuState').textContent='Calibrating · generated mouth starts after eight neutral observations';
    }else{
      $('outputTitle').textContent='WebGPU full-frame video pass · mouth compositor inactive';
      $('sourceTitle').textContent='Original source · tracking markers are diagnostics';
    }
    await openSource(r);if(!active(r))return;
    clearTimeout(r.initLimit);r.started=performance.now();report.started=new Date().toISOString();
    const seconds=Number($('duration').value);if(seconds>0)r.timer=setTimeout(()=>stop('Duration limit'),seconds*1000);else if(['camera','agora'].includes(report.input))r.timer=setTimeout(()=>stop('Live source 60-second limit'),60000);
    r.ui=setInterval(refresh,1000);video.onended=()=>stop('Media ended');video.onerror=()=>stop('Media playback error');
    $('state').textContent='Running · all visual processing is local';log('Playback and local pipeline started');tick(r,performance.now());refresh();
  }catch(error){if(active(r)){setStage(r.initializingMouth?'composite':'decode','failed',String(error.message).slice(0,250));stop((r.initializingMouth?'Mouth initialization failed: ':'Input failed: ')+String(error.message).slice(0,250));}}
}
async function stop(reason='Stopped by user'){
  const r=current;if(!r)return;
  refresh();r.abort.abort();clearTimeout(r.timer);clearTimeout(r.initLimit);clearInterval(r.ui);
  if(r.callback!==undefined)video.cancelVideoFrameCallback(r.callback);if(r.raf!==undefined)cancelAnimationFrame(r.raf);
  r.worker?.terminate();r.audio?.close();r.mouth?.close();r.device?.destroy();r.gpuContext?.unconfigure();r.script?.remove();
  if(report.replay&&r.audio)report.replay.audio=r.audio.summary();
  video.pause();video.onended=null;video.onerror=null;
  if(r.rtc){r.rtc.removeAllListeners();r.rtc.leave().catch(()=>{});}else r.stream?.getTracks().forEach(t=>t.stop());
  video.srcObject=null;video.removeAttribute('src');video.load();if(r.url)URL.revokeObjectURL(r.url);
  appearance.setRunState('stopped');
  report.ended=new Date().toISOString();report.stopReason=reason;report.elapsed_ms=r.started?performance.now()-r.started:0;
  if(report.stages.decode.status==='running')setStage('decode',r.frames?'measured':'no frames',r.frames+' observed decoded frames; '+r.skipped+' callback presentation gaps.');
  if(report.stages.tracking.status==='ready')setStage('tracking',r.results?'measured':'no results',r.results+' local results / '+r.sent+' submitted; '+r.missing+' no-face, '+r.multiple+' multi-face results.');
  if(report.stages.render.status==='running')setStage('render','measured',r.rendered+' video passes'+(r.mouth?' including the local mouth compositor.':'. Timings exclude mouth rendering.'));
  if(r.mouth){report.mouth=r.mouth.summary();if(report.stages.composite.status==='rendering')setStage('composite','measured',report.mouth.generatedFrames+' generated mesh frames; '+report.mouth.originalFrames+' original-only frames. Appearance parity unproven.');}
  if(r.calibration.count<8)setStage('calibration',r.results?'incomplete':'not tested',r.calibration.count+'/8 admitted neutral observations; rejection counts are in the report.');
  log(reason);current=null;$('state').textContent=reason+' · report ready';
  $('start').disabled=false;$('stop').disabled=true;$('clear').disabled=true;$('modelRun').disabled=false;$('providerRun').disabled=false;
  for(const id of ['source','file','delegate','trackingMode','duration','mouthEnabled','renderWidth'])$(id).disabled=false;refresh();
}
function stopModel(reason='Stopped by user'){
  if(!modelWorker)return;modelWorker.terminate();modelWorker=null;clearTimeout(modelTimer);
  if(report.stages.a2c.status==='running')setStage('a2c','stopped',reason);
  $('modelState').textContent=report.stages.a2c.detail;$('modelRun').disabled=false;$('modelStop').disabled=true;$('start').disabled=false;refresh();
}
$('modelRun').onclick=()=>{
  if(current||modelWorker||providerTrial&&!providerTrial.closed)return;
  const model=$('model').files[0],audio=$('audio').files[0];if(!model||!audio){$('modelState').textContent='Select both a local model and an audio file.';return;}
  setStage('a2c','running','Loading local audio/model; no upload');$('modelState').textContent='Loading local model and audio…';
  $('modelRun').disabled=true;$('modelStop').disabled=false;$('start').disabled=true;
  modelWorker=runModelTest({model,audio,backend:$('backend').value},data=>{
    if(data.type==='progress'){$('modelState').textContent=data.message;return;}
    if(data.type==='done'){report.model=data.report;setStage('a2c','measured','Five-second recurrent inference test; real audio, no rendered mouth.');log('Local audio/model benchmark completed');}
    else{setStage('a2c','failed',data.error);log('Local model failed: '+data.error);}
    stopModel();
  });
  modelTimer=setTimeout(()=>stopModel('Model test initialization/runtime exceeded 90 seconds'),90000);refresh();
};
$('modelStop').onclick=()=>stopModel();$('start').onclick=start;$('stop').onclick=()=>stop();
$('clear').onclick=()=>{if(current){clearCalibration(current);log('Calibration cleared explicitly');refresh();}};
$('copy').onclick=async()=>{refresh();try{await navigator.clipboard.writeText($('report').value);$('state').textContent='Report copied';}catch{$('reportDetails').open=true;$('report').select();$('state').textContent='Select and copy the report below';}};
$('download').onclick=()=>{refresh();const url=URL.createObjectURL(new Blob([$('report').value],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='live-dub-browser-report.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
const tabs=[$('pipelineTab'),$('appearanceTab')];
function selectTab(index,focus=false){
  tabs.forEach((tab,i)=>{tab.setAttribute('aria-selected',String(i===index));tab.tabIndex=i===index?0:-1;$(tab.getAttribute('aria-controls')).hidden=i!==index;});
  if(focus)tabs[index].focus();
}
tabs.forEach((tab,index)=>{tab.onclick=()=>selectTab(index);tab.onkeydown=event=>{let next=index;if(event.key==='ArrowRight'||event.key==='ArrowLeft')next=1-index;else if(event.key==='Home')next=0;else if(event.key==='End')next=1;else return;event.preventDefault();selectTab(next,true);};});
if(location.hash==='#appearance')selectTab(1);
$('fullScreenOutput').onclick=()=>{$('gpu').requestFullscreen?.().catch(()=>{$('state').textContent='Full screen is unavailable in this browser';});};
$('referenceAudio').onchange=()=>{if(current?.audio)current.audio.enable($('referenceAudio').checked,video).catch(()=>stop('Reference audio failed'));else if(current)video.muted=!(current.mouthAssets?.reference&&$('referenceAudio').checked);};
$('replayLanguage').onchange=()=>{const r=current;if(!r?.mouthAssets?.languages?.[$('replayLanguage').value])return;r.language=$('replayLanguage').value;r.mouth.reference=r.mouthAssets.languages[r.language].motion;r.audio?.select(r.language,video);$('outputTitle').textContent='Browser-generated mouth · '+$('replayLanguage').selectedOptions[0].text+' replay';log('Reference language changed · video and calibration retained');refresh();};
$('providerRun').onclick=()=>{
  if(current||modelWorker||providerTrial&&!providerTrial.closed)return;
  $('providerRun').disabled=true;$('providerStop').disabled=false;$('start').disabled=true;$('modelRun').disabled=true;
  providerTrial=new ProviderTrial($('provider').value,$('providerLanguage').value,metrics=>{
    report.directProvider=metrics;$('providerState').textContent=`${metrics.state} · sent ${metrics.inputSeconds.toFixed(1)}s · received ${metrics.outputSeconds.toFixed(1)}s`;
    setStage('translation',metrics.outputSeconds?'audio received':'testing',`${metrics.provider}: ${metrics.inputSeconds.toFixed(1)}s source / ${metrics.outputSeconds.toFixed(1)}s returned. Direct browser audio only; mouth/A2C/RTC not connected. ${metrics.state}`);
    if(providerTrial?.closed){$('providerRun').disabled=false;$('providerStop').disabled=true;$('start').disabled=false;$('modelRun').disabled=false;}
    refresh();
  });providerTrial.start();
};
$('providerStop').onclick=()=>providerTrial?.stop();
for(const id of ['colourMatch','textureContrast','openingTrim'])$(id).oninput=()=>{$(id+'Value').textContent=$(id).value+'%';refresh();};
$('colourReference').onchange=()=>{materials.mode=$('colourReference').value;refresh();};
document.addEventListener('visibilitychange',()=>{if(document.hidden){stop('Tab hidden');stopModel('Tab hidden');providerTrial?.stop('Tab hidden');}});
window.addEventListener('pagehide',()=>{stop('Page left');stopModel('Page left');providerTrial?.stop('Page left');});
resetReport();refresh();window.liveDubBrowserReport=()=>{refresh();return structuredClone(report);};
window.liveDubBrowserMouthSnapshot=()=>current?.mouth?.snapshot()??Promise.reject(Error('Mouth compositor not active'));

$('mouthAppearance').onchange=()=>{if($('mouthAppearance').value!=='palette')$('collectMouthBank').checked=true;refresh();};
