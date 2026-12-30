'use strict';
const $=id=>document.getElementById(id);
let session,inputClient,outputClient,sourceStream,canvasStream,localTracks=[],remoteInputVideo,remoteAudio,remoteVideo;
let generation=0,closing=false,busy=false,inputBusy=false,inputMuted=false,outputMuted=false,drawTimer,pollTimer,deadlineTimer,polling=false;
let referencePreview=null;
const appearanceSeen=new Set(),appearanceImages=[];let appearanceSession=null;
let sceneBusy=false,recoveryBusy=false,providerLanguages=null;
let languageState=null,languageRevision=-1,languageBusy=false,languageChoice=null,languageFailed=null,languageTimer;
const languageNames={};for(const o of $('language').options)languageNames[o.value]=o.textContent;
const languageName=code=>languageNames[code]||code;
const switchReasons={rejected:'Palabra rejected the update',rate_limited:'too many changes at once',no_acknowledgement:'Palabra did not confirm it in time',send_failed:'the update could not be sent',request:'the request failed'};
window.liveMetrics={};
function status(text,phase='idle'){$('status').textContent=text;$('status').dataset.phase=phase}
function controls(){
 const active=!!session||busy,live=session&&!busy&&languageState?.switchable||[];
 for(const id of ['source','provider','connection'])$(id).disabled=active||inputBusy;
 $('appearance-mode').disabled=busy||closing||inputBusy;
 for(const id of ['collect-mouth','match-colour','refine-skin','match-light','fit-opening','freeze-bank','palette-choice','opening-trim','texture-contrast'])$(id).disabled=busy||closing||inputBusy;
 // A session that can change target keeps the selector live, limited to those targets.
 $('language').disabled=(active&&!live.length)||inputBusy||closing;
 $('video-recovery').disabled=busy||closing||recoveryBusy;
 const allowed=live.length?live:(!active&&providerLanguages?providerLanguages[$('provider').value]:null);
 for(const o of $('language').options)o.disabled=!!allowed&&!allowed.includes(o.value);
 if(allowed&&!allowed.includes($('language').value))$('language').value=allowed[0];
 $('start').disabled=active||closing;$('reset').disabled=closing;$('stop').disabled=!active||closing;
 $('mute-input').disabled=busy||inputBusy||closing;
 $('mute-input').textContent=(inputMuted?'Unmute ':'Mute ')+($('source').value==='camera'?'microphone':'translation input');
 $('mute-input').setAttribute('aria-pressed',String(inputMuted));
 $('clear-scene').disabled=!session||busy||closing||sceneBusy;
 $('mute-output').disabled=!session||busy;
 $('mute-output').textContent=outputMuted?'Unmute translated audio':'Mute translated audio';
 $('mute-output').setAttribute('aria-pressed',String(outputMuted));$('unmute').disabled=!session;
}
async function api(path,body){
 const headers={};if(body!==undefined)headers['Content-Type']='application/json';
 const r=await fetch(path,{method:body===undefined?'GET':'POST',headers,body:body===undefined?undefined:JSON.stringify(body)});
 if(!r.ok)throw Error(await r.text());return r.json();
}
// The selection is the target ready for playback. A requested target is labelled as
// switching until the server reports it ready, and reverts if the change is refused.
function showLanguage(state){
 if(!state||state.revision<languageRevision)return;
 languageRevision=state.revision;languageState=state;
 const select=$('language'),note=$('language-state'),active=languageName(state.active);
 const failed=state.error||(languageFailed?.revision===state.revision?{language:languageFailed.language,reason:'request'}:null);
 for(const o of select.options)o.textContent=languageName(o.value)+(o.value===state.pending?' — switching…':'');
 select.value=state.pending||state.active;select.setAttribute('aria-busy',String(!!state.pending));
 if(state.pending){note.dataset.phase='pending';note.textContent=state.phase==='applying'?`Preparing ${languageName(state.pending)} for the next source pause…`:`Switching to ${languageName(state.pending)} once the current ${active} phrase has finished playing…`}
 else if(failed){note.dataset.phase='error';note.textContent=`Could not switch to ${languageName(failed.language)}: ${switchReasons[failed.reason]||'no confirmation'}. ${active} is still active; select ${languageName(failed.language)} again to retry.`}
 else if(state.switchable.length){note.dataset.phase='ready';note.textContent=state.switches?`${active} selected. The next source phrase reaches the output after its ${(session?.source_video_delay_ms/1000||0).toFixed(1)}s delay.`:`${active} active. Select another language to switch after the current phrase.`}
 else{note.textContent='';delete note.dataset.phase}
 clearTimeout(languageTimer);if(state.pending&&session)languageTimer=setTimeout(poll,250);
 controls();
}
function clearLanguage(){
 clearTimeout(languageTimer);const select=$('language'),last=languageState?.active;
 languageState=null;languageRevision=-1;languageChoice=null;languageFailed=null;
 for(const o of select.options)o.textContent=languageName(o.value);
 if(last)select.value=last;select.setAttribute('aria-busy','false');
 $('language-state').textContent='';delete $('language-state').dataset.phase;
}
async function switchLanguage(){
 // Before Start the selector is only the starting target.
 if(!session||busy||closing)return;
 languageChoice=$('language').value;if(languageBusy)return;
 const id=session.id;languageBusy=true;
 try{
  while(languageChoice&&session?.id===id){
   const target=languageChoice;let state=null;languageChoice=null;languageFailed=null;
   try{state=await api('api/session/'+id+'/language',{language:target})}catch(e){}
   if(session?.id!==id)break;
   if(languageChoice)continue; // a newer choice supersedes this answer
   if(state)showLanguage(state);
   else if(languageState){languageFailed={language:target,revision:languageState.revision};showLanguage(languageState)}
  }
 }finally{languageBusy=false}
}
function inputSettings(){return {app_id:$('app-id').value.trim(),channel:$('channel').value,source_uid:$('source-uid').value.trim(),uid_type:$('uid-type').value,browser_uid:$('browser-uid').value.trim()||($('source').value==='camera'?$('source-uid').value.trim():'1004'),observer_uid:$('observer-uid').value.trim(),browser_token:$('browser-token').value.trim(),observer_token:$('observer-token').value.trim()}}
function showRecovery(mode){
 $('video-recovery').value=mode;
 $('recovery-state').textContent={original:'Missing overlays leave the original video visible.',hold_overlay:'Hold last face overlay: its position and mouth pose stay fixed while the scene and audio continue. It may drift against head motion.',freeze_frame:'Freeze whole output frame: the picture pauses until a valid composite returns. Translated audio continues.'}[mode];
}
async function switchRecovery(){
 const mode=$('video-recovery').value;if(!session){showRecovery(mode);return}
 const id=session.id,previous=session.video_recovery?.mode||'original';recoveryBusy=true;controls();
 try{const result=await api('api/session/'+id+'/recovery',{mode});if(session?.id===id){session.video_recovery=result;showRecovery(result.mode)}}
 catch(e){if(session?.id===id){showRecovery(previous);status('Could not change video recovery mode.','error')}}
 finally{recoveryBusy=false;controls()}
}
function captureStatus(){
 const echo=sourceStream?.getAudioTracks()[0]?.getSettings().echoCancellation;
 $('capture-state').textContent=(inputMuted?'Translation input muted; already queued output may finish. ':'')+($('source').value==='camera'?`Microphone echo cancellation: ${echo===true?'enabled':echo===false?'unavailable/off':'requested at start'}.`:$('source').value==='reference'?'Ben reference: 3 seconds of silent calibration, then the full clip. New translation and mouth rendering run on the server. No microphone capture.':'Existing-channel mode does not capture your microphone. Input mute gates translation; it does not mute the remote publisher.');
 controls();
}
function startCanvas(video){
 clearInterval(drawTimer);
 const ctx=$('publish').getContext('2d',{alpha:false}),left=$('original').getContext('2d',{alpha:false});
 drawTimer=setInterval(()=>{
  syncReferencePreview();
  if(video.readyState<2||!video.videoWidth||!video.videoHeight)return;
  const scale=Math.min(640/video.videoWidth,360/video.videoHeight),w=video.videoWidth*scale,h=video.videoHeight*scale;
  ctx.fillStyle='#000';ctx.fillRect(0,0,640,360);ctx.drawImage(video,(640-w)/2,(360-h)/2,w,h);
  left.drawImage($('publish'),0,0);
 },1000/30);
}
async function prepareReferencePreview(run){
 const video=$('capture');video.muted=true;video.src='reference-source.mp4';
 await new Promise((resolve,reject)=>{
  const timer=setTimeout(()=>{cleanup();reject(Error('Reference preview timed out'))},15000);
  const cleanup=()=>{clearTimeout(timer);video.removeEventListener('loadeddata',ready);video.removeEventListener('error',failed)};
  const ready=()=>{cleanup();resolve()};const failed=()=>{cleanup();reject(Error('Reference preview unavailable'))};
  video.addEventListener('loadeddata',ready,{once:true});video.addEventListener('error',failed,{once:true});video.load();
 });
 if(run!==generation||closing)throw Error('Startup cancelled');
 referencePreview={start:null,lead:3,offset:0,loop:true,duration:video.duration};video.loop=true;await video.play();startCanvas(video);
 $('original-note').textContent='Reference clip · local preview · silent';
}
function syncReferencePreview(){
 if(!referencePreview||referencePreview.start===null)return;
 const video=$('capture'),time=(performance.now()-referencePreview.start)/1000-referencePreview.lead;
 if(time<0)return;
 if(!referencePreview.loop&&time>=referencePreview.duration){video.pause();return}
 const target=(referencePreview.offset+time)%referencePreview.duration;
 const drift=Math.abs(video.currentTime-target);
 if(Math.min(drift,referencePreview.duration-drift)>.25)video.currentTime=target;
 if(video.paused)void video.play().catch(()=>status('Reference preview playback was blocked.','degraded'));
}
async function begin(){
 if(busy||session||closing)return;
 busy=true;controls();const run=++generation;let started,acquiredStream,acquiredCanvas,ownedTracks=[],ownedInput,ownedOutput;
 const ensure=()=>{if(run!==generation||closing)throw Error('Startup cancelled')};
 clearResults();$('start').textContent='Start dubbing';status('Starting translation and mouth renderer…','warming');window.liveMetrics={};
 try{
  if($('source').value==='reference'){status('Loading reference preview…','warming');await prepareReferencePreview(run);ensure();status('Preparing server translation and mouth model…','warming')}
  else $('original-note').textContent='Live · silent';
  started=await api('api/start',{provider:$('provider').value,language:$('language').value,source:$('source').value,appearance_mode:$('appearance-mode').value,appearance:readAppearance(),...($('source').value==='reference'?{reference_loop:true}:{}),video_recovery:$('video-recovery').value,input:inputSettings()});ensure();session=started;window.liveSession=started;showLanguage(started.language_switch);showRecovery(started.video_recovery?.mode||'original');$('dub-delay').textContent=`Delayed ${(started.source_video_delay_ms/1000).toFixed(1)}s · translated audio`;
  deadlineTimer=setTimeout(async()=>{if(session?.id!==started.id)return;status('Three-minute limit reached. Ready to start again.','idle');await stop(false)},Math.max(0,(Math.min(180,started.remaining_seconds??started.limit_seconds??180)-1)*1000));
  ownedOutput=outputClient=AgoraRTC.createClient({mode:'rtc',codec:'h264'});
  const output=ownedOutput;
  output.on('user-published',async(user,type)=>{
   if(run!==generation||String(user.uid)!==String(started.output.publisher_uid))return;
   try{await output.subscribe(user,type);ensure();if(type==='video'){remoteVideo=user.videoTrack;remoteVideo.play('generated',{fit:'contain',mirror:false})}else{remoteAudio=user.audioTrack;remoteAudio.setVolume(outputMuted?0:100);remoteAudio.play()}}
   catch(e){if(run===generation)status('Output subscription: '+e.message,'error')}
  });
  await output.join(started.output.app_id,started.output.channel,started.output.token||null,started.output.uid);ensure();
  if($('source').value!=='reference'){
  ownedInput=inputClient=AgoraRTC.createClient({mode:'rtc',codec:'h264'});
  const input=ownedInput,video=$('capture');
  if($('source').value==='channel'){
   input.on('user-published',async(user,type)=>{
    if(run!==generation||String(user.uid)!==String(started.input.source_uid)||type!=='video')return;
    try{await input.subscribe(user,'video');ensure();remoteInputVideo=user.videoTrack;
     video.srcObject=new MediaStream([remoteInputVideo.getMediaStreamTrack()]);await video.play();ensure();startCanvas(video);
    }catch(e){if(run===generation)status('Input subscription: '+e.message,'error')}
   });
   input.on('user-unpublished',(user,type)=>{if(run===generation&&String(user.uid)===String(started.input.source_uid)&&type==='video'){clearInterval(drawTimer);status('Source video unavailable; waiting for the publisher.','degraded')}});
  }
  await input.join(started.input.app_id,started.input.channel,started.input.token||null,started.input.uid);ensure();
  if($('source').value==='camera'){
   acquiredStream=await navigator.mediaDevices.getUserMedia({video:{width:640,height:360,frameRate:30},audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:false}});ensure();sourceStream=acquiredStream;
   video.srcObject=sourceStream;await video.play();ensure();startCanvas(video);
   acquiredCanvas=$('publish').captureStream(30);canvasStream=acquiredCanvas;
   const track=sourceStream.getAudioTracks()[0];if(!track)throw Error('Microphone unavailable');track.enabled=!inputMuted;
   const audio=AgoraRTC.createCustomAudioTrack({mediaStreamTrack:track});
   const camera=AgoraRTC.createCustomVideoTrack({mediaStreamTrack:canvasStream.getVideoTracks()[0],encoderConfig:{width:640,height:360,frameRate:30,bitrateMin:700,bitrateMax:1200}});
   ownedTracks=localTracks=[camera,audio];
   await api('api/session/'+session.id+'/input',{muted:inputMuted,echo_cancellation:track.getSettings().echoCancellation??null});ensure();
   if(inputMuted){await audio.setMuted(true);ensure()}
   await input.publish(localTracks);ensure();
  }else{await api('api/session/'+session.id+'/input',{muted:inputMuted,echo_cancellation:null});ensure()}
  }else{await api('api/session/'+session.id+'/input',{muted:inputMuted,echo_cancellation:null});ensure()}
  if($('source').value==='reference'){const replay=await api('api/session/'+session.id+'/reference',{preview_position_ms:Math.round($('capture').currentTime*1000)});ensure();referencePreview.start=performance.now()+(replay.start_epoch_ms-replay.server_now_ms);referencePreview.lead=replay.lead_seconds;referencePreview.duration=replay.duration_seconds;referencePreview.offset=replay.content_offset_seconds??0;referencePreview.loop=replay.loop;}
  busy=false;captureStatus();
  $('output-info').textContent=`Dubbed output: app ${started.output.app_id} · channel ${started.output.channel} · publisher UID ${started.output.publisher_uid}`;
  status('Warming up from natural mouth closures…','warming');pollTimer=setInterval(poll,1000);await poll();
 }catch(e){
  if(run!==generation){
   for(const t of ownedTracks)try{t.close()}catch{}
   for(const stream of [acquiredStream,acquiredCanvas])stream?.getTracks().forEach(t=>t.stop());
   for(const c of [ownedInput,ownedOutput]){c?.removeAllListeners();try{await c?.leave()}catch{}}
   if(started)try{await api('api/session/'+started.id+'/stop',{})}catch{}
  }else{status('Could not start: '+e.message,'error');await stop(false)}
 }finally{if(run===generation){busy=false;controls()}}
}
async function poll(){
 if(!session||closing||polling)return;polling=true;
 try{
  const id=session.id,r=await api('api/session/'+id);if(session?.id!==id||closing)return;
  const stats=outputClient.getRemoteVideoStats()[session.output.publisher_uid]||{};
  const local=inputClient?.getLocalVideoStats()||{},source=inputClient?.getRemoteVideoStats()[session.input.source_uid]||{};
  window.liveMetrics={...r,receiver:stats,local,source};renderAppearance(r);if(!languageBusy)showLanguage(r.language_switch);
  if(!recoveryBusy&&r.video_recovery){session.video_recovery=r.video_recovery;showRecovery(r.video_recovery.mode)}
  $('remaining').textContent=`Time remaining: ${Math.max(0,Math.ceil(r.remaining_seconds??Math.min(180,r.limit_seconds)-r.elapsed_s))} s`;
  $('metrics').textContent=`Source ${session.source==='reference'?'reference':session.source==='camera'?(local.captureFrameRate??local.sendFrameRate??'—'):(source.receiveFrameRate??'—')} fps · output received ${stats.receiveFrameRate??'—'} fps · displayed ${stats.renderFrameRate??'—'} fps · input audio ${((r.source_audio_rms??0)*100).toFixed(1)}% · generated in last 90 frames: ${r.replacement_window_pct?.toFixed(0)??'—'}% · render median ${r.render_median_ms?.toFixed(1)??'—'} ms`;
  $('continuity').textContent=r.first_replacement_ms==null?`Calibration: ${r.calibration_samples??r.state.samples??0}/8 accepted closed-mouth samples`:`Original only: ${r.counts.source_passthrough_frames??0} · held overlay: ${r.counts.held_overlay_frames??0} · frozen picture: ${r.counts.frozen_video_frames??0} frames · longest visual hold ${(r.counts.longest_visual_hold_ms??0).toFixed(0)} ms · late utterances dropped: ${r.source_timing?.counts?.missed_start_utterances??0}`;
  $('source-caption').textContent=r.captions.filter(c=>c.kind==='source').map(c=>c.text).join(' ');
  $('translation-caption').textContent=r.captions.filter(c=>c.kind==='translated').map(c=>c.text).join(' ');
  if(r.closed){const parts={translation_receive:'Translation stream',translation_input:'Translation input',translation_keepalive:'Translation connection',language_switch:'Language switch',video_render:'Mouth renderer',mouth_model:'Mouth animation',agora_receive:'Agora source',audio_publish:'Audio output',video_publish:'Video output'};const detail=r.error_details;const failure=detail?.provider==='palabra'&&detail.code===202103?'Palabra session revoked (202103). Check provider account/session status.':(parts[r.failed_component]||'Session')+' failed'+(detail?.close_code?' (connection code '+detail.close_code+')':detail?.code?' ('+detail.code+')':' ('+r.error+')');status(r.error?failure:r.end_reason==='session_limit'?'Three-minute limit reached. Ready to start again.':'Session ended. Ready to start again.',r.error?'error':'idle');await stop(false)}
  else if(r.state.overlay_held)status(`Holding face overlay · ${(r.state.held_age_ms??0).toFixed(0)} ms · audio continues`,'degraded');
  else if(r.state.whole_frame_held)status(`Picture frozen · ${(r.state.held_age_ms??0).toFixed(0)} ms · audio continues`,'degraded');
  else if(r.state.neutral_hold)status('Dubbing paused · holding closed mouth · '+(r.state.reason||'recovering tracking'),'degraded');
  else if(!r.counts.source_frames||r.source_age_s>(session.source_video_delay_ms??4500)/1000)status('Waiting for the selected publisher’s live video…',r.first_replacement_ms==null?'warming':'degraded');
  else if(r.state.mouth_replaced&&!r.counts.translated_samples)status('Face ready · waiting for translated audio…','warming');
  else if(r.state.mouth_replaced&&r.state.speech_active===false)status('Dubbing ready · translated audio silent','active');
  else if(r.state.mouth_replaced)status('Generated mouth active'+(r.state.observation_held?' · brief tracking hold':''),'active');
  else status((r.first_replacement_ms==null?(r.state.face_detected?'Face detected · warming up':'Looking for a single face'):'Original video · overlay temporarily unavailable')+' · '+(r.state.reason||'observing face'),r.first_replacement_ms==null?'warming':'degraded');
 }catch(e){if(session&&!closing)status('Status unavailable: '+e.message,'error')}
 finally{polling=false}
}
async function stop(show=true){
 if(closing)return;closing=true;++generation;busy=false;clearInterval(drawTimer);clearInterval(pollTimer);clearTimeout(deadlineTimer);
 const ending=session,clients=[inputClient,outputClient];session=inputClient=outputClient=null;clearLanguage();
 for(const t of localTracks)try{t.close()}catch{}localTracks=[];
 for(const stream of [sourceStream,canvasStream])stream?.getTracks().forEach(t=>t.stop());sourceStream=canvasStream=null;
 referencePreview=null;$('capture').pause();$('capture').srcObject=null;$('capture').removeAttribute('src');$('capture').load();
 remoteAudio?.stop();remoteVideo?.stop();remoteInputVideo?.stop();remoteAudio=remoteVideo=remoteInputVideo=null;
 for(const c of clients){c?.removeAllListeners();try{await c?.leave()}catch{}}
 if(ending)try{await api('api/session/'+ending.id+'/stop',{})}catch{}
 closing=false;$('start').textContent='Start again';controls();if(show)status('Stopped.','idle');
}
async function toggleInput(){
 if(inputBusy||busy||closing)return;inputBusy=true;
 const id=session?.id,next=!inputMuted,track=sourceStream?.getAudioTracks()[0],audio=localTracks[1];inputMuted=next;
 if(next&&track)track.enabled=false;captureStatus();
 try{
  if(id){
   await api('api/session/'+id+'/input',{muted:next,echo_cancellation:track?.getSettings().echoCancellation??null});
   if(session?.id!==id||closing)return;
   await audio?.setMuted(next);if(session?.id!==id||closing)return;if(track)track.enabled=!next;
  }
 }catch(e){
  if(track)track.enabled=false;if(!session||session.id===id)inputMuted=true;
  if(session?.id===id){try{await api('api/session/'+id+'/input',{muted:true})}catch{}status('Input kept muted locally; server confirmation failed: '+e.message,'error')}
 }finally{inputBusy=false;captureStatus()}
}
function clearResults(){
 for(const id of ['source-caption','translation-caption','metrics','continuity','remaining','output-info'])$(id).textContent='';
 $('original').getContext('2d').clearRect(0,0,640,360);$('generated').replaceChildren();window.liveMetrics={};
}
$('clear-scene').addEventListener('click',async()=>{
 if(!session||busy||closing||sceneBusy)return;
 const id=session.id;sceneBusy=true;controls();
 try{await api('api/session/'+id+'/scene',{});if(session?.id===id)status('Scene cleared · close your mouth naturally to recalibrate.','warming')}
 catch(e){if(session?.id===id)status('Could not clear scene: '+e.message,'error')}
 finally{sceneBusy=false;controls()}
});
$('reset').addEventListener('click',async()=>{await stop(false);clearResults();$('start').textContent='Start dubbing';status('Ready to start again.','idle');captureStatus()});
$('start').addEventListener('click',begin);$('stop').addEventListener('click',()=>stop());$('source').addEventListener('change',()=>{$('channel-details').open=$('source').value==='channel';captureStatus()});
$('provider').addEventListener('change',controls);
$('video-recovery').addEventListener('change',switchRecovery);
$('mute-input').addEventListener('click',toggleInput);$('language').addEventListener('change',switchLanguage);
$('mute-output').addEventListener('click',()=>{outputMuted=!outputMuted;remoteAudio?.setVolume(outputMuted?0:100);if(!outputMuted)remoteAudio?.play();controls()});
$('unmute').addEventListener('click',()=>{outputMuted=false;remoteAudio?.setVolume(100);remoteAudio?.play();controls()});
window.addEventListener('pagehide',()=>{if(session){void fetch('api/session/'+session.id+'/stop',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}',keepalive:true})}});
captureStatus();

api('api/config').then(c=>{providerLanguages=c.provider_languages;$('source').querySelector('option[value=reference]').disabled=!c.reference_available;const params=new URLSearchParams(location.search);if(c.reference_available&&params.get('source')==='reference')$('source').value='reference';if(params.has('language')&&[...$('language').options].some(o=>o.value===params.get('language')))$('language').value=params.get('language');captureStatus();$('provider').querySelector('option[value=palabra]').textContent=c.palabra_model==='delta2'?'Palabra Delta2':'Palabra';controls();if(c.login_mode==='site')$('login-state').textContent='Signed in with the site login.'}).catch(()=>{});

function renderAppearance(report){
 const history=report.appearance_history,lab=report.appearance_lab,learning=report.state?.appearance;
 if(!history)return;
 const owner=report.id+':'+(history.generation??0);
 if(appearanceSession!==owner){
  if(appearanceSession?.startsWith(report.id+':'))for(let i=appearanceImages.length-1;i>=0;i--){const item=appearanceImages[i];if(item.figure.dataset.session===report.id){if(item.url)URL.revokeObjectURL(item.url);item.figure.remove();appearanceImages.splice(i,1);}}
  appearanceSeen.clear();appearanceSession=owner;
 }
 const photos=history.entries.filter(e=>e.kind==='source observation');
 $('appearance-status').textContent=`Calibration ${report.calibration_samples??report.state?.samples??0}/8 · ${photos.length} open/closed source captures · ${history.entries.length-photos.length} rendered material snapshots. `+(history.error?'History capture unavailable.':'Source photos show evidence; donor badges show its last actual use.');
 if(learning)$('appearance-status').textContent+=` Exterior updates: ${learning.counters?.accepted_updates??0}.`;
 if(lab?.bank){
  const bank=lab.bank,c=lab.coverage||{},open=bank.bins.slice(1).reduce((a,b)=>a+b,0);
  $('lab-status').textContent=`${bank.stored}/24 states · ${bank.bins[0]} closed / ${open} open · ${c.matching??0} match current light/view · ${c.ready?'Auto coverage ready':'Auto still gathering coverage'} · ${lab.reason}. `+(bank.frozen?`Frozen snapshot ${bank.freeze_id}. `:'')+`Opening ${Math.round((lab.opening?.scale??1)*100)}%. ${bank.reason}.`;
  $('lab-usage').textContent=lab.usage?.length?'Last applied: '+lab.usage.map(u=>`#${u.id} at ${(u.source_ms/1000).toFixed(1)}s · ${u.interior?'rigid interior + lips':'lips'}`).join(' / '):'Mesh is active; no photographed donor applied.';
  $('lab-palette').replaceChildren(...Object.entries(lab.palette||{}).map(([name,rgb])=>{const item=document.createElement('span'),swatch=document.createElement('i');swatch.style.backgroundColor=`rgb(${rgb.join(',')})`;item.append(swatch,document.createTextNode(name+' '+rgb.map(Math.round).join('/')));return item;}));
  if(lab.options?.colour&&!lab.palette?.teeth){const note=document.createElement('span');note.textContent='Teeth: not enough source detail yet; calibrated colour retained.';$('lab-palette').append(note);}
 }
 for(const entry of history.entries){
  const key=owner+':'+entry.index;if(appearanceSeen.has(key))continue;appearanceSeen.add(key);
  const figure=document.createElement('figure'),image=new Image(),caption=document.createElement('figcaption');
  figure.dataset.session=report.id;figure.dataset.kind=entry.mouth_state||'material';if(entry.donor_id!=null)figure.dataset.donor=String(entry.donor_id);
  image.alt=entry.label;caption.textContent=`${entry.label} · source ${(entry.source_ms/1000).toFixed(1)}s`+(entry.native_width?` · ${entry.native_width}px native mouth`:'');
  if(entry.regions)caption.textContent+=' · '+Object.keys(entry.regions).join(', ');
  const badge=document.createElement('small');badge.className='donor-badge';figure.append(image,caption,badge);$('server-history').append(figure);
  const item={figure,url:null};appearanceImages.push(item);
  fetch(`api/session/${report.id}/appearance/${entry.index}.jpg?generation=${history.generation??0}`).then(r=>{if(!r.ok)throw Error('Preview unavailable');return r.blob()}).then(blob=>{if(!figure.isConnected)return;item.url=URL.createObjectURL(blob);image.src=item.url}).catch(()=>{if(figure.isConnected)caption.textContent+=' · image unavailable'});
  while(appearanceImages.length>48){const old=appearanceImages.shift();if(old.url)URL.revokeObjectURL(old.url);old.figure.remove();}
 }
 const active=new Map((lab?.usage||[]).map(u=>[String(u.id),u]));
 for(const item of appearanceImages){const usage=item.figure.dataset.session===report.id?active.get(item.figure.dataset.donor):null;item.figure.classList.toggle('donor-active',!!usage);item.figure.querySelector('.donor-badge').textContent=usage?(usage.interior?'Last used for interior + lips':'Last used for lips'):'';}
 filterHistory();
}
function filterHistory(){const filter=$('history-filter').value;for(const item of appearanceImages)item.figure.hidden=filter!=='all'&&item.figure.dataset.kind!==filter;}
$('history-filter').onchange=filterHistory;
let appearanceBusy=false,appearanceWanted=null;
function readAppearance(){
 const preset=$('appearance-mode').value;
 return {mode:['baseline','progressive_skin','colour'].includes(preset)?'mesh':preset,collect:$('collect-mouth').checked,colour:$('match-colour').checked,skin:$('refine-skin').checked,lighting:$('match-light').checked,opening_fit:$('fit-opening').checked,frozen:$('freeze-bank').checked,opening_gain:Number($('opening-trim').value)/100,contrast:Number($('texture-contrast').value)/100,palette:$('palette-choice').value};
}
function presetAppearance(){
 const mode=$('appearance-mode').value;
 if(mode==='baseline'){$('fit-opening').checked=false;$('opening-trim').value='100';$('texture-contrast').value='100';$('palette-choice').value='best';}
 $('collect-mouth').checked=true;$('match-colour').checked=!['baseline','progressive_skin'].includes(mode);$('refine-skin').checked=mode==='progressive_skin';$('match-light').checked=['personal','auto'].includes(mode);
 return updateAppearance();
}
async function updateAppearance(){
 $('opening-value').textContent=$('opening-trim').value+'%';$('contrast-value').textContent=$('texture-contrast').value+'%';
 if(!session||busy||closing)return;
 appearanceWanted=readAppearance();if(appearanceBusy)return;appearanceBusy=true;
 const id=session.id;
 try{while(appearanceWanted&&session?.id===id){const next=appearanceWanted;appearanceWanted=null;const result=await api('api/session/'+id+'/appearance',next);if(session?.id===id)$('lab-status').textContent='Appearance settings applied. '+(result.state?.reason||'');}}
 catch{$('lab-status').textContent='Could not apply appearance settings. Try again.'}
 finally{appearanceBusy=false;}
}
$('appearance-mode').onchange=presetAppearance;
for(const id of ['collect-mouth','match-colour','refine-skin','match-light','fit-opening','freeze-bank','palette-choice','opening-trim','texture-contrast'])$(id).onchange=updateAppearance;
$('opening-trim').oninput=()=>{$('opening-value').textContent=$('opening-trim').value+'%'};
$('texture-contrast').oninput=()=>{$('contrast-value').textContent=$('texture-contrast').value+'%'};
$('history-tab').onclick=()=>{$('history-panel').hidden=false;$('techniques-panel').hidden=true;$('history-tab').setAttribute('aria-pressed','true');$('techniques-tab').setAttribute('aria-pressed','false')};
$('techniques-tab').onclick=()=>{$('history-panel').hidden=true;$('techniques-panel').hidden=false;$('history-tab').setAttribute('aria-pressed','false');$('techniques-tab').setAttribute('aria-pressed','true')};
$('clear-history').onclick=()=>{for(const item of appearanceImages){if(item.url)URL.revokeObjectURL(item.url);item.figure.remove();}appearanceImages.length=0;};

$('dubbed-fullscreen').onclick=async()=>{
 const pane=$('dubbed-pane'),video=$('generated').querySelector('video');$('fullscreen-message').textContent='';
 try{
  if(document.fullscreenElement===pane)await document.exitFullscreen();
  else if(pane.requestFullscreen)await pane.requestFullscreen();
  else if(video?.webkitEnterFullscreen)video.webkitEnterFullscreen();
  else $('fullscreen-message').textContent='Fullscreen is unavailable in this browser.';
 }catch{$('fullscreen-message').textContent='Fullscreen could not open. Try the button again.';}
};
document.addEventListener('fullscreenchange',()=>{
 const active=document.fullscreenElement===$('dubbed-pane'),label=active?'Exit fullscreen':'Fullscreen dubbed video';
 $('dubbed-fullscreen').setAttribute('aria-pressed',String(active));$('dubbed-fullscreen').setAttribute('aria-label',label);$('dubbed-fullscreen').title=label;
});
