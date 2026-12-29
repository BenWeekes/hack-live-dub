// Explicit, bounded direct-to-provider audio trial. Never receives a master key.
const base64=bytes=>btoa(String.fromCharCode(...bytes));
export class ProviderTrial{
 constructor(provider,language,onUpdate){
  this.provider=provider;this.language=language;this.onUpdate=onUpdate;this.closed=false;this.voices=new Set();this.abort=new AbortController();this.timers=new Set();
  this.metrics={provider,language,state:'starting',inputSeconds:0,outputSeconds:0,firstAudio_ms:null,closeCode:null,transport:'Browser → provider WebSocket; server issues temporary credential only',mouthConnected:false};
  this.context=new AudioContext({sampleRate:16000,latencyHint:'interactive'});this.context.resume().catch(()=>{});
 }
 update(state){this.metrics.state=state;this.onUpdate({...this.metrics});}
 later(fn,ms){const id=setTimeout(()=>{this.timers.delete(id);if(!this.closed)fn();},ms);this.timers.add(id);return id;}
 async start(){
  this.later(()=>this.stop('Trial deadline'),55000);
  try{
   const response=await fetch('browser-mouth/audio-en.m4a',{signal:this.abort.signal});if(!response.ok)throw Error('Reference audio unavailable');
   const buffer=await this.context.decodeAudioData(await response.arrayBuffer());if(this.closed)return;
   // Deliberately do not abort a mint already accepted by the server. Its late
   // response must still be consumed and the returned lease released after Stop.
   const minted=await fetch('api/browser-token',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({provider:this.provider,language:this.language})});
   if(!minted.ok)throw Error('Temporary session unavailable ('+minted.status+')');
   this.lease=await minted.json();if(this.closed){this.release();return;}
   this.update('Connecting with single-use temporary credential');
   const url=new URL(this.lease.endpoint);url.searchParams.set(this.lease.authParameter,this.lease.token);
   this.ws=new WebSocket(url);this.ws.binaryType='arraybuffer';this.lease.token=null;
   this.ws.onopen=()=>{if(!this.closed)this.ws.send(JSON.stringify(this.lease.setup));};
   let ready=false;
   const timeout=this.later(()=>this.stop('Provider setup timed out'),20000);
   this.ws.onmessage=event=>{
    if(this.closed)return;
    try{
     const message=JSON.parse(typeof event.data==='string'?event.data:new TextDecoder().decode(event.data));
     let body=message.data??{};if(typeof body==='string')body=JSON.parse(body);
     if(message.error||message.message_type==='error'){this.stop('Provider refused audio/settings');return;}
     const confirmed=this.provider==='gemini'?!!message.setupComplete:message.message_type==='task_status'&&body.command==='set_task'&&body.task_status==='running';
     if(!ready&&confirmed){ready=true;clearTimeout(timeout);this.timers.delete(timeout);this.started=performance.now();this.update('Streaming original English directly to provider');this.sendSource(buffer);}
     if(this.provider==='palabra'&&message.message_type==='output_audio_data'&&body.language===this.language)this.play(body.data,24000);
     if(this.provider==='gemini')for(const part of message.serverContent?.modelTurn?.parts??[]){if(part.inlineData?.data&&part.inlineData.mimeType?.startsWith('audio/pcm'))this.play(part.inlineData.data,Number(/rate=(\d+)/.exec(part.inlineData.mimeType)?.[1]??24000));}
    }catch{this.stop('Provider message could not be decoded');}
   };
   this.ws.onerror=()=>this.stop('Provider connection failed');
   this.ws.onclose=e=>{this.metrics.closeCode=e.code;this.stop(ready?'Provider connection ended':'Provider setup connection ended');};
  }catch(error){if(!this.closed)this.stop(error.name==='AbortError'?'Stopped':'Trial initialization failed: '+(error.message.startsWith('Temporary session unavailable')?error.message:'check service and reference assets'));}
 }
 sendSource(buffer){
  const mono=buffer.getChannelData(0),chunk=5120;let offset=0;
  const send=()=>{
   if(this.closed)return;
   if(this.ws.readyState!==WebSocket.OPEN||this.ws.bufferedAmount>65536){this.stop('Provider input backpressure');return;}
   const bytes=new Uint8Array(chunk*2),view=new DataView(bytes.buffer);for(let i=0;i<chunk;i++)view.setInt16(i*2,Math.round(Math.max(-1,Math.min(1,mono[offset+i]??0))*32767),true);
   const data=base64(bytes);this.ws.send(JSON.stringify(this.provider==='palabra'?{message_type:'input_audio_data',data:{data}}:{realtimeInput:{audio:{data,mimeType:'audio/pcm;rate=16000'}}}));
   offset+=chunk;this.metrics.inputSeconds=Math.min(offset,mono.length)/16000;
   if(offset<mono.length){const due=this.started+offset/16;this.later(()=>{if(performance.now()-due>500)this.stop('Input timer stalled; repeat in foreground');else send();},Math.max(0,due-performance.now()));}
   else{if(this.provider==='gemini')this.ws.send(JSON.stringify({realtimeInput:{audioStreamEnd:true}}));this.update('Input complete · waiting for translated audio');this.later(()=>this.stop(this.metrics.outputSeconds?'Completed':'Completed without translated audio'),10000);}
  };send();
 }
 play(encoded,rate){
  if(this.closed||!encoded||![16000,24000,48000].includes(rate))return;
  const raw=atob(encoded);if(raw.length%2||raw.length>480000)throw Error('Invalid audio');
  const view=new DataView(Uint8Array.from(raw,c=>c.charCodeAt(0)).buffer),audio=this.context.createBuffer(1,raw.length/2,rate),samples=audio.getChannelData(0);
  for(let i=0;i<samples.length;i++)samples[i]=view.getInt16(i*2,true)/32768;
  if(!samples.length)return;const now=this.context.currentTime;
  if((this.nextAudio??now)-now>10){this.stop('Translated playback queue exceeded trial bound');return;}
  this.metrics.firstAudio_ms??=Math.round(performance.now()-this.started);this.metrics.outputSeconds+=audio.duration;
  const source=this.context.createBufferSource();source.buffer=audio;source.connect(this.context.destination);const start=Math.max(now+.04,this.nextAudio??now);this.nextAudio=start+audio.duration;source.start(start);this.voices.add(source);source.onended=()=>{source.disconnect();this.voices.delete(source);};this.update('Receiving translated audio directly in browser');
 }
 release(){if(!this.lease)return;const id=this.lease.id;this.lease=null;fetch('api/browser-token/'+encodeURIComponent(id)+'/stop',{method:'POST',keepalive:true}).catch(()=>{});}
 stop(reason='Stopped'){
  if(this.closed)return;this.closed=true;this.abort.abort();for(const t of this.timers)clearTimeout(t);this.timers.clear();
  if(this.ws){this.ws.onmessage=null;this.ws.onopen=null;this.ws.onerror=null;this.ws.onclose=null;this.ws.close();}
  for(const voice of this.voices){try{voice.stop();}catch{}voice.disconnect();}this.voices.clear();this.context.close().catch(()=>{});this.release();this.update(reason);
 }
}
