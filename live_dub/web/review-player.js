'use strict';
// Review clips are passive on load; starting one pauses any other review playback.
document.addEventListener('play',event=>{
 if(!(event.target instanceof HTMLMediaElement))return;
 for(const media of document.querySelectorAll('video,audio'))if(media!==event.target)media.pause();
},true);
document.addEventListener('click',async event=>{
 const button=event.target.closest('[data-seek]');if(!button)return;
 const video=button.closest('article')?.querySelector('video');if(!video)return;
 if(video.readyState===0){
  const ready=new Promise(resolve=>video.addEventListener('loadedmetadata',resolve,{once:true}));
  video.load();await ready;
 }
 video.currentTime=Number(button.dataset.seek);
 try{await video.play()}catch{}
});

// Explicit, local-only capability inspection; never starts capture or playback.
document.addEventListener('click',async event=>{
 const button=event.target.closest('[data-browser-capabilities]');if(!button)return;
 const output=button.closest('details')?.querySelector('[data-capability-result]');if(!output)return;
 button.disabled=true;output.textContent='Checking this browser locally…';
 const report={scope:'API and adapter availability only; not a speed, quality or end-to-end compatibility test',
  secure_context:isSecureContext,webgpu_api:!!navigator.gpu,
  video_frame:typeof VideoFrame==='function',video_decoder:typeof VideoDecoder==='function',
  video_encoder:typeof VideoEncoder==='function',offscreen_canvas:typeof OffscreenCanvas==='function',
  video_frame_callback:typeof HTMLVideoElement.prototype.requestVideoFrameCallback==='function',
  track_processor_in_window:typeof MediaStreamTrackProcessor==='function',
  worker_api_exposure:'not probed',audio_worklet:typeof AudioWorkletNode==='function',
  webgpu_adapter:null,note:'Reported limits are API allocation limits, not free GPU memory. Nothing is uploaded.'};
 let timeout;
 try{
  const canvas=document.createElement('canvas'),gl=canvas.getContext('webgl2');report.webgl2=!!gl;
  gl?.getExtension('WEBGL_lose_context')?.loseContext();
  if(navigator.gpu){
   const adapter=await Promise.race([navigator.gpu.requestAdapter(),new Promise((_,reject)=>{
    timeout=setTimeout(()=>reject(new DOMException('Adapter request timed out','TimeoutError')),5000);
   })]);
   report.webgpu_adapter=!!adapter;
   if(adapter){report.webgpu_features=Array.from(adapter.features);report.webgpu_limits={
    max_texture_dimension_2d:adapter.limits.maxTextureDimension2D,
    max_buffer_size:adapter.limits.maxBufferSize,
    max_storage_buffer_binding_size:adapter.limits.maxStorageBufferBindingSize};}
  }
 }catch(error){report.check_error=error.name;report.webgpu_adapter='unresolved';}
 finally{clearTimeout(timeout);button.disabled=false;output.textContent=JSON.stringify(report,null,2);}
});

// A single encoded pair keeps baseline/candidate frames and their soundtrack in
// lockstep. Selecting another experiment loads posters, never starts playback.
document.addEventListener('change',event=>{
 if(!(event.target instanceof Element)||!event.target.matches('[data-appearance-choice]'))return;
 const option=event.target.selectedOptions[0],name=option.value;
 if(!/^[a-z][a-z0-9_]{0,30}$/.test(name))return;
 for(const [id,suffix] of [['appearance-pair',''],['appearance-detail','-detail']]){
  const video=document.getElementById(id);if(!video)continue;
  video.pause();video.poster=name+suffix+'-poster.jpg';video.src=name+suffix+'-pair.mp4';video.load();
 }
 const info=document.getElementById('appearance-choice-info');if(info)info.textContent=option.dataset.info||'';
 const time=document.getElementById('appearance-still-time');if(time)time.textContent=option.dataset.stillTime||'';
 const still=document.getElementById('appearance-still');if(still)still.src=name+'-still.png';
 const link=document.getElementById('appearance-download');if(link)link.href=name+'-pair.mp4';
});
