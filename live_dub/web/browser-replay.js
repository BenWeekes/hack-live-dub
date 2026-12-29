// Decoded reference audio follows the existing video clock; video src never changes.
export class ReplayAudio{
 static async create(tracks,signal){
  const player=new ReplayAudio();
  const cancel=()=>player.close();signal.addEventListener('abort',cancel,{once:true});
  try{
   if(signal.aborted)throw new DOMException('Stopped','AbortError');
   player.context=new AudioContext({latencyHint:'interactive'});
   await Promise.all(Object.entries(tracks).map(async([code,entry])=>{player.buffers[code]=await player.context.decodeAudioData(entry.audio.slice(0));}));
   if(signal.aborted)throw new DOMException('Stopped','AbortError');return player;
  }catch(error){player.close();throw error;}finally{signal.removeEventListener('abort',cancel);}
 }
 constructor(){this.buffers={};this.language='fr';this.enabled=false;this.voices=new Set();this.resyncs=0;this.switches=0;this.closed=false;}
 async enable(enabled,video){this.enabled=enabled;if(!enabled){this.stopVoice();return;}await this.context.resume();if(!this.closed)this.sync(video,true);}
 select(language,video){if(!this.buffers[language])throw Error('Reference language unavailable');this.language=language;this.switches++;this.sync(video,true);}
 stopVoice(){for(const voice of this.voices){try{voice.source.stop();}catch{}voice.source.disconnect();voice.gain.disconnect();}this.voices.clear();this.anchor=null;}
 sync(video,force=false){
  if(this.closed||!this.enabled||video.paused||this.context.state!=='running')return;
  const now=this.context.currentTime,rate=video.playbackRate,time=video.currentTime;
  if(!force&&this.anchor){const predicted=this.anchor.media+(now-this.anchor.audio)*this.anchor.rate;if(Math.abs(predicted-time)<.12&&rate===this.anchor.rate&&this.anchor.language===this.language)return;}
  this.stopVoice();const buffer=this.buffers[this.language];if(!buffer||time>=buffer.duration)return;
  const source=this.context.createBufferSource(),gain=this.context.createGain();source.buffer=buffer;source.playbackRate.value=rate;source.connect(gain);gain.connect(this.context.destination);
  gain.gain.setValueAtTime(0,now);gain.gain.linearRampToValueAtTime(1,now+.015);
  const start=now+.005,offset=Math.min(buffer.duration-.001,time+.005*rate);source.start(start,offset);
  const voice={source,gain};this.voices.add(voice);source.onended=()=>{source.disconnect();gain.disconnect();this.voices.delete(voice);};
  this.anchor={media:offset,audio:start,rate,language:this.language};this.resyncs++;
 }
 summary(){return {language:this.language,enabled:this.enabled,closed:this.closed,decodedLanguages:Object.keys(this.buffers),switches:this.switches,resyncs:this.resyncs,audioClock:'Web Audio aligned to video media time',activeVoices:this.voices.size};}
 close(){if(this.closed)return;this.closed=true;this.enabled=false;this.stopVoice();this.context?.close().catch(()=>{});this.buffers={};}
}
