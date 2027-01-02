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

// Offline appearance replay: actual commit weights and only already-arrived samples.
(async()=>{
 const root=document.querySelector('[data-keyframe-review]');if(!root)return;
 const find=id=>document.getElementById(id),select=root.querySelector('[data-keyframe-mode]');
 const main=find('keyframe-main'),detail=find('keyframe-detail'),cards=find('keyframe-samples'),single=root.hasAttribute('data-keyframe-single');
 const initial=(main.getAttribute('src')||'').match(/^([a-z_]+)-(?:watch|pair)\.mp4$/)?.[1];if(initial)select.value=initial;
 let data,mode=select.value,master=main;const items=new Map();
 const colour=value=>'rgb('+value.slice().reverse().map(v=>Math.max(0,Math.min(255,Math.round(v)))).join(',')+')';
 function inspect(sample){
  const box=find('keyframe-inspect'),caption=document.createElement('p');
  caption.textContent=`Keyframe #${sample.id} · source ${(sample.source_ms/1000).toFixed(2)}s. Source sample (left), canonical material preview with fixed mouth (right). Inspection does not change the recorded render.`;
  const source=document.createElement('img'),material=document.createElement('img');source.src=sample.prefix+'-source.jpg';material.src=sample.prefix+'-material.jpg';source.alt='Captured source appearance';material.alt='Canonical skin material; protected mouth unchanged';box.replaceChildren(caption,source,material);box.parentElement.open=true;
 }
 function update(){
  if(!data)return;
  const record=data.variants[mode],time=Math.max(0,master.currentTime||0),index=Math.min(record.rows.length-1,Math.floor(time*data.fps)),row=record.rows[index];
  const samples=record.captures.filter(s=>s.seq<row.seq);
  for(const [id,item] of items)if(!samples.some(s=>s.id===id)){item.figure.remove();items.delete(id);}
  for(const sample of samples){
   if(!/^[a-z0-9_-]+$/.test(sample.prefix))continue;
   if(!items.has(sample.id)){
    const figure=document.createElement('section');figure.className='keyframe';figure.dataset.keyframe=String(sample.id);
    const caption=document.createElement('p'),pictures=document.createElement('div');pictures.className='images';
    for(const [suffix,label] of [['source','Source sample'],['material','Material keyframe']]){
     const panel=document.createElement('figure'),image=document.createElement('img'),text=document.createElement('figcaption');image.src=sample.prefix+'-'+suffix+'.jpg';image.alt=label;image.loading='lazy';text.textContent=label;panel.append(image,text);pictures.append(panel);
    }
    const button=document.createElement('button');button.type='button';button.textContent='Inspect #'+sample.id;button.addEventListener('click',()=>inspect(sample));
    const badge=document.createElement('p');badge.className='note';figure.append(caption,pictures,badge,button);cards.prepend(figure);items.set(sample.id,{figure,caption,badge});
   }
   const item=items.get(sample.id),weight=row.rendered?(row.applied_weights[String(sample.id)]||0):0;
   item.figure.classList.toggle('applied',weight>0);item.figure.dataset.applied=String(weight>0);
   const seed=record.captures[0].state,turn=sample.state.yaw-seed.yaw;
   const view=turn<-.035?'nose left of reference':turn>.035?'nose right of reference':'near reference view';
   item.caption.textContent=`#${sample.id}${sample.kind==='seed'?' · initial calibration':''} · source ${(sample.source_ms/1000).toFixed(2)}s · ${view}`;
   item.badge.textContent=weight>0?`Applied skin weight: ${Math.round(weight*100)}%`:'Captured evidence · not currently applied';
  }
  find('keyframe-time').textContent=`History follows ${single?'video':master===detail?'mouth close-up':'full view'} · Source ${((data.start_source_ms/1000)+time).toFixed(2)}s · review ${time.toFixed(2)}s`;
  find('keyframe-count').textContent=`${samples.length} captured keyframes seen · ${row.stored} resident materials`;
  find('keyframe-applied').textContent=row.rendered?'Applied skin: '+Object.entries(row.applied_weights).map(([id,w])=>`#${id} ${Math.round(w*100)}%`).join(' + '):'Current original frame · generated skin unavailable';
  find('keyframe-lighting').textContent=row.lighting.state;
  const swatches=[];for(const [label,value] of [['Left cheek',row.view?.face?.[0]],['Right cheek',row.view?.face?.[1]],['Background',row.view?.background]]){
   if(!value)continue;const span=document.createElement('span');span.className='swatch';span.style.backgroundColor=colour(value);span.title=label;span.setAttribute('aria-label',label);swatches.push(span);
  }
  find('keyframe-swatches').replaceChildren(...swatches);
  const events=row.lighting.events||[];find('keyframe-events').textContent=events.length?'Scene/camera change detections at review '+events.map(e=>((e.source_ms-data.start_source_ms)/1000).toFixed(2)+'s').join(', '):'No corroborated scene/camera illumination change yet.';
 }
 function change(){
  const next=select.value;if(!['natural_adaptive','light_adaptive','natural_collect'].includes(next))return;mode=next;
  for(const [video,suffix] of [[main,''],[detail,'-detail']]){if(!video)continue;video.pause();video.src=mode+suffix+(single?'-watch':'-pair')+'.mp4';video.poster=mode+suffix+(single?'-watch':'')+'-poster.jpg';video.load();}
  master=main;items.clear();cards.replaceChildren();find('keyframe-inspect').textContent='Select an appearance sample from the history.';
  find('keyframe-download').href=mode+(single?'-watch':'-pair')+'.mp4';
  find('keyframe-case').textContent=mode==='light_adaptive'?(single?'Controlled source dimming/warming at review 3–13s. Full lighting correction remains unfinished.':'Controlled test: source dimming/warming at review 3–13s. Both sides receive that same source change.'):mode==='natural_collect'?'Control: collect samples without changing the fixed rendered material.':'Natural clip: capture and apply earlier compatible skin materials. No lighting change is assumed.';
  update();
 }
 for(const video of [main,detail].filter(Boolean)){
  video.addEventListener('play',()=>{master=video;update()});
  video.addEventListener('seeked',()=>{if(main.paused&&(!detail||detail.paused))master=video;update()});
  video.addEventListener('timeupdate',()=>{if(master===video)update()});
 }
 select.addEventListener('change',change);
 try{const response=await fetch('timeline.json');if(!response.ok)throw Error('Timeline unavailable');data=await response.json();update();}
 catch{find('keyframe-count').textContent='Measured history could not be loaded.';}
})();
