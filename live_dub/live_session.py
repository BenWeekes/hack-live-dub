"""Bounded browser Agora source → shared translated PCM/A2C → Agora output session."""
import asyncio
from collections import deque, Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
import functools
import json
import math
from pathlib import Path
import secrets
import time

import cv2
import numpy as np
import soxr

from .a2c52 import FPS as MARK_FPS, LOOKAHEAD_MS
from .agora_transport import AgoraTransport
from .live_audio import LiveAudio
from .pcm_ledger import PcmLedger, RATE
from .continuity import SpeechActivity, ClosedMouthVideo
from .passive_mouth import PassiveCompositor
from .colour709 import decode_i420_fast, encode_i420_fast
from .translation import make_translation
from .palabra_translate import SWITCH_TARGETS, DELTA2_TARGETS, TargetRefused
from .channel import rtc_token
from .limits import SESSION_SECONDS,TOKEN_TTL_SECONDS,SOURCE_VIDEO_DELAY_MS

MODEL_QUANTUM = 1920                    # the mouth model reads the ledger in 40ms steps
QUANTUM_MS = MODEL_QUANTUM*1000//RATE
MARK_MS = 1000//MARK_FPS
# A mark needs LOOKAHEAD_MS of audio past its own time. The model reads whole quanta, and its
# resampler holds a few milliseconds and releases them in blocks, which costs one more read.
MARK_READY_MS = (math.ceil(LOOKAHEAD_MS/QUANTUM_MS)+1)*QUANTUM_MS
# The mixer blends the mark at or before a frame's presentation time with the mark after it.
POSE_LEAD_MS = MARK_READY_MS+MARK_MS
# Keep translated speech ahead of immutable model reads. Palabra has shown mid-phrase
# stalls beyond one second; Gemini's smaller paced chunks need less reserve in these tests.
CONTINUATION_MS = 3*QUANTUM_MS
PALABRA_CONTINUATION_MS = 30*QUANTUM_MS


def next_render_index(index, elapsed, fps, lead=.160):
    """Keep the requested rendering headroom; abandon work with less than one frame left.

    Small overruns consume the buffer instead of dropping a frame immediately.
    After a long calibration stall, regain the lead rather than render expired poses.
    """
    return int((elapsed+lead)*fps)+1 if index/fps-elapsed<1/fps else index


def model_horizon(now_sample, headroom_ms):
    """Ledger sample the mouth model reads through for a frame posed `headroom_ms` early.

    Rendering starts that long before the frame is presented, and by then both marks around
    its presentation time must exist.
    """
    return int(now_sample)+(int(headroom_ms)+POSE_LEAD_MS)*RATE//1000


def phrase_start(now_sample, headroom_ms, continuation_ms=CONTINUATION_MS):
    """Earliest ledger sample for a new phrase: one continuation margin past the model read."""
    return model_horizon(now_sample,headroom_ms)+int(continuation_ms)*RATE//1000


class LiveSession:
    width, height, fps = 640, 360, 30
    limit_seconds, native_seconds, token_ttl_seconds = SESSION_SECONDS, SESSION_SECONDS, TOKEN_TTL_SECONDS

    def __init__(self, args, provider, language, source_kind="camera", input_channel=None):
        self.args,self.provider,self.language=args,provider,language
        self.width=int(getattr(args,'video_width',640))
        if self.width not in (640,960,1280):raise ValueError('Unsupported video width')
        self.height=self.width*9//16
        self.fps=int(getattr(args,'render_fps',30))
        if self.fps not in (20,25,30):raise ValueError('Unsupported render frame rate')
        self.source_kind=source_kind;self.input_muted=False;self.capture_echo_cancellation=None;self.input_events=deque(maxlen=32)
        self.input_channel=input_channel
        self.id=secrets.token_hex(8);self.channel='live-dub-output-'+self.id
        self.work=args.work/self.id;self.work.mkdir(parents=True,mode=0o700)
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='live-GL')
        self.audio_pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='live-A2C')
        self.visual=self.audio=self.translator=self.colour=None
        self.input_audio=asyncio.Queue(maxsize=32);self.viewer_seen=False
        self.transports=[];self.tasks=[];self.video=deque(maxlen=100);self.frames={}
        self.activity=SpeechActivity();self.continuity=None;self.neutral_revision=-1
        self.pending_marks=[];self.ledger=PcmLedger();self.captions=deque(maxlen=20)
        self.counts=Counter();self.timings=deque(maxlen=300);self.stage_timings=deque(maxlen=300);self.states=Counter();self.render_reasons=Counter();self.published_reasons=Counter();self.replacement_window=deque(maxlen=3*self.fps);self.events=deque(maxlen=128);self.last_event=None;self.first_replacement_ms=None;self.last_render_state={}
        self.translated_preroll_rms=deque(maxlen=128)
        self.audio_delivery=deque(maxlen=2048)
        self.audio_phrase_ended=True
        self.first_source_speech_ms=self.first_translated_audio_ms=self.first_translated_playout_ms=None
        self.source_audio_rms=0.0;self.source_run=0;self.last_source_return=None;self.last_input_video=None;self.last_poll=time.monotonic()
        self.epoch=None;self.latest_state={'state':'warming'};self.closed=False;self.started=time.monotonic()
        self.audio_tail=None;self.start_task=None;self.background=None;self.error=None;self.error_details=None;self.failed_component=None;self.end_reason=None;self.ended=None;self.finished=False;self._close_task=None
        self.output_resampler=self.new_output_resampler()
        self.input_resampler=soxr.ResampleStream(RATE,16000,1,dtype='float32',quality='HQ')
        self.input_pending=np.zeros(0,np.float32)
        self.headroom_ms=int(getattr(args,'render_headroom_ms',160))
        self.continuation_ms=PALABRA_CONTINUATION_MS if provider=='palabra' else CONTINUATION_MS
        # `language` is the target ready for playback; `wanted` is the one the viewer last chose.
        # `applying` is the target of an update that Palabra has not answered yet.
        self.wanted=language;self.applying=None;self.switch_error=None;self.switch_revision=0
        self.switch_wake=asyncio.Event();self.switch_events=deque(maxlen=64)

    async def owner(self,fn,*args):
        return await asyncio.get_running_loop().run_in_executor(self.pool,functools.partial(fn,*args))

    def build_visual(self):
        self.visual=PassiveCompositor(self.args.landmarks,self.width,self.height,self.fps,
            jaw_correction=True,steady=True,local_mouth_skin=True,direct_mouth_sampling=True,
            analytic_jaw=True,landmark_delegate=self.args.landmark_delegate,deferred_calibration=getattr(self.args,"deferred_calibration",False),adaptive_mouth_mask=getattr(self.args,"adaptive_mouth_mask",False))
        if self.source_kind=='channel' and getattr(self.args,'processing_region',None):
            from .focused_compositor import FocusedCompositor
            self.visual=FocusedCompositor(self.visual,self.args.processing_region)
        if self.args.gpu_colour:
            from .gpu_colour import GpuColour
            self.colour=GpuColour(self.visual.worker.renderer.ctx,self.width,self.height)

    def build_audio(self):self.audio=LiveAudio(self.args.model,RATE)

    def output_token(self,user):
        return rtc_token(self.args.app_id,self.args.certificate,self.channel,str(user),ttl=self.token_ttl_seconds,publisher=str(user)=='1002')

    async def native(self,mode,uid,remote='0'):
        incoming=self.input_channel if mode=='subscribe' else None
        app_id=incoming.app_id if incoming else self.args.app_id
        token=incoming.observer_token if incoming else self.output_token(uid)
        channel=incoming.channel if incoming else self.channel
        t=AgoraTransport(self.args.binary,self.work/('source' if incoming else 'output'),dict(mode=mode,app_id=app_id,
            token=token,channel=channel,uid=str(uid),remote_uid=remote,seconds=self.native_seconds,
            string_uids=incoming.string_uids if incoming else False,
            width=self.width,height=self.height,fps=self.fps),self.args.sdk_lib)
        self.transports.append(t);await t.start();return t

    def ensure_open(self):
        if self.closed:raise RuntimeError('Session stopped during startup')

    async def start(self):
        self.start_task=asyncio.current_task()
        if not self.args.model or not self.args.model.is_file():raise ValueError('External A2C model is not configured')
        if not self.args.landmarks.is_file():raise ValueError('Face landmark model is not configured')
        await self.owner(self.build_visual)
        self.ensure_open()
        await asyncio.get_running_loop().run_in_executor(self.audio_pool,self.build_audio)
        self.ensure_open()
        self.translator=make_translation(self.provider,self.language,self.on_audio,self.caption,self.args.env,self.on_target,palabra_model=getattr(self.args,'palabra_model','standard'),palabra_input_chunk_ms=getattr(self.args,'palabra_input_chunk_ms',320))
        await self.translator.start()
        self.ensure_open()
        self.source=await self.native('subscribe',self.input_channel.observer_uid,self.input_channel.source_uid)
        self.ensure_open()
        self.output=await self.native('publish',1002)
        self.ensure_open()
        self.epoch=time.monotonic();self.epoch_ms=int(time.time()*1000)
        self.tasks=[asyncio.create_task(fn(),name=name) for name,fn in
                    [('agora_receive',self.receive),('translation_input',self.provider_input_pump),
                     ('translation_receive',self.translator.receive),('translation_keepalive',self.muted_keepalive),
                     ('language_switch',self.language_pump),
                     ('viewer_watch',self.client_watch),('mouth_model',self.model_pump),
                     ('audio_publish',self.audio_publish),('video_render',self.video_render),('video_publish',self.video_publish)]]
        self.background=asyncio.create_task(self.supervise())
        incoming=self.input_channel
        return dict(id=self.id,output=dict(app_id=self.args.app_id,channel=self.channel,
                    uid=1004,token=self.output_token(1004),publisher_uid=1002),
                    input=dict(app_id=incoming.app_id,channel=incoming.channel,
                    uid=incoming.browser_uid if incoming.string_uids else int(incoming.browser_uid),
                    source_uid=incoming.source_uid if incoming.string_uids else int(incoming.source_uid),token=incoming.browser_token),
                    width=self.width,height=self.height,fps=self.fps,limit_seconds=self.limit_seconds,remaining_seconds=int(self.remaining_seconds()),
                    provider=self.provider,language=self.language,source=self.source_kind,epoch_ms=self.epoch_ms,processing_region=getattr(self.args,'processing_region',None) if self.source_kind=='channel' else None,render_headroom_ms=self.headroom_ms,audio_continuation_ms=self.continuation_ms,provider_input_chunk_ms=getattr(self.translator,'input_chunk_ms',None),source_video_delay_ms=SOURCE_VIDEO_DELAY_MS,translation_model=getattr(self.translator,'model',None) or getattr(self.translator,'model_name',None),language_switch=self.language_state())

    def remaining_seconds(self):
        now=self.ended if self.ended is not None else time.monotonic()
        return max(0.,self.limit_seconds-(now-self.started))

    def now_sample(self):return int((time.monotonic()-self.epoch)*RATE)

    @staticmethod
    def new_output_resampler():return soxr.ResampleStream(24000,RATE,1,dtype='float32',quality='HQ')

    async def on_audio(self,samples,last=False):
        continuation=not self.audio_phrase_ended
        if last:
            # The stream resampler withholds up to 35ms. Flush it at the provider's last chunk so
            # the phrase ends here rather than at the start of whatever is spoken next.
            samples=self.output_resampler.resample_chunk(samples,last=True)
            self.output_resampler=self.new_output_resampler()
        else:samples=self.output_resampler.resample_chunk(samples)
        if not len(samples):
            if last:self.audio_phrase_ended=True
            return
        self.audio_phrase_ended=bool(last)
        # Both model and publisher read these exact final PCM16 bytes.
        pcm=np.rint(np.clip(samples,-1,1)*32767).astype('<i2').tobytes()
        now=self.now_sample()
        previous_tail=self.audio_tail
        if self.audio_tail is not None and self.audio_tail>=self.ledger.tail:
            start=self.ledger.tail
        else:
            start=max(self.ledger.tail,phrase_start(self.now_sample(),self.headroom_ms,self.continuation_ms))
            if self.audio_tail is not None:
                self.counts['audio_underruns']+=1
                if continuation:self.counts['midphrase_audio_underruns']+=1
        self.ledger.append(pcm,start)
        self.audio_delivery.append(dict(arrival_ms=round(now*1000/RATE,1),start_ms=round(start*1000/RATE,1),
            duration_ms=round(len(pcm)*500/RATE,1),last=bool(last),
            gap_ms=round((start-previous_tail)*1000/RATE,1) if previous_tail is not None else 0,
            continuation=continuation,
            rms=round(float(np.sqrt(np.mean(np.frombuffer(pcm,'<i2').astype('f4')**2))),1)))
        if self.first_source_speech_ms is None:
            self.translated_preroll_rms.append(float(np.sqrt(np.mean(np.frombuffer(pcm,'<i2').astype('f4')**2))))
        self.activity.append(pcm,start)
        if self.first_translated_audio_ms is None and self.activity.intervals:
            self.first_translated_audio_ms=self.now_sample()*1000/RATE
            self.first_translated_playout_ms=self.activity.intervals[0][0]*1000/RATE
        self.audio_tail=start+len(pcm)//2
        self.counts['translated_samples']+=len(samples)

    async def caption(self,kind,text):self.captions.append(dict(kind=kind,text=text[:2000]))

    @property
    def switch_languages(self):
        """Targets this session can change between without restarting."""
        targets=DELTA2_TARGETS if getattr(self.args,'palabra_model','standard')=='delta2' else SWITCH_TARGETS
        return targets if self.provider=='palabra' and self.language in targets else ()

    def language_state(self):
        pending=self.wanted if self.wanted!=self.language else None
        # With nothing left to play the update goes out on the next tick, so report it as applying.
        phase=None if pending is None else 'applying' if self.applying==pending or self.phrase_finished() else 'draining'
        return dict(active=self.language,pending=pending,phase=phase,
            error=self.switch_error,switchable=list(self.switch_languages),revision=self.switch_revision,
            switches=self.counts['language_switches'],dropped_chunks=dict(getattr(self.translator,'dropped',None) or {}),
            events=list(self.switch_events))

    def switch_event(self,event,language):
        self.switch_revision+=1
        self.switch_events.append(dict(time_ms=round(self.now_sample()*1000/RATE) if self.epoch else 0,event=event,language=language))

    def request_language(self,language):
        """Choose the target for the next phrase. The change itself waits for a phrase boundary."""
        if self.closed:raise ValueError('Session is closed')
        if language not in self.switch_languages:raise ValueError('This session cannot switch to that language')
        if self.translator is None:raise ValueError('Session is still starting')
        if language!=self.wanted or self.switch_error:
            self.wanted=language;self.switch_error=None
            self.switch_event('requested' if language!=self.language else 'cancelled',language)
            self.switch_wake.set()
        return self.language_state()

    def on_target(self,language):
        # Called from the provider receive loop at the acknowledgement, so the audio after it
        # in the same stream is already the new target's.
        self.language=language;self.counts['language_switches']+=1
        # Anything the resampler still holds is the previous target's and must not lead the next phrase.
        self.output_resampler=self.new_output_resampler()
        if self.applying is None:
            # An acknowledgement that arrived after its wait was abandoned still took effect.
            self.wanted=language;self.switch_error=None
        self.switch_event('ready',language)

    def phrase_finished(self):
        """No dubbed phrase is in flight at the provider or still waiting in the local queue.

        The provider's last chunk is not the end of playback: the ledger still holds that audio
        until the publisher has read past it.
        """
        if self.translator.phrase_open():return False
        return self.audio_tail is None or self.ledger.readers['publisher'].sample>=self.audio_tail

    async def language_pump(self):
        while True:
            await self.switch_wake.wait();self.switch_wake.clear()
            while self.wanted!=self.language:
                target=self.wanted
                slot=getattr(self.translator,'wait_command_slot',None)
                if slot is not None:await slot()
                if target!=self.wanted:continue
                if not self.phrase_finished():
                    await asyncio.sleep(.02);continue
                self.applying=target;self.switch_event('applying',target)
                try:
                    await self.translator.set_target(target)
                    if self.language!=target:self.on_target(target)
                except TargetRefused as error:
                    # The provider keeps its previous target, so the session carries on with it.
                    self.counts['language_switch_failures']+=1
                    self.switch_error=dict(language=target,reason=error.reason)
                    if self.wanted==target:self.wanted=self.language
                    self.switch_event('failed',target)
                finally:self.applying=None

    def set_input_state(self,muted,echo_cancellation=None):
        if self.closed:raise ValueError('Session is closed')
        changed=muted!=self.input_muted
        self.input_muted=muted;self.capture_echo_cancellation=echo_cancellation
        if changed:
            while not self.input_audio.empty():self.input_audio.get_nowait()
            self.input_pending=np.zeros(0,np.float32)
            self.input_resampler=soxr.ResampleStream(RATE,16000,1,dtype='float32',quality='HQ')
            if self.translator:self.translator.discard_input_buffer()
        self.input_events.append(dict(time_ms=self.now_sample()*1000/RATE if self.epoch else 0,
            muted=muted,echo_cancellation=echo_cancellation))

    async def forward_input(self,data):
        if self.input_muted:
            self.counts['muted_audio_packets']+=1
            return
        converted=self.input_resampler.resample_chunk(np.frombuffer(data,'<i2').astype('f4')/32768)
        self.input_pending=np.concatenate((self.input_pending,converted))
        while not self.input_muted and len(self.input_pending)>=320:
            block,self.input_pending=self.input_pending[:320],self.input_pending[320:]
            await asyncio.wait_for(self.translator.send(np.rint(np.clip(block,-1,1)*32767).astype('<i2').tobytes()),2)
            self.counts['provider_input_samples']+=320

    async def provider_input_pump(self):
        while True:await self.forward_input(await self.input_audio.get())

    async def client_watch(self):
        # Startup has enough time to join RTC and request camera permission.
        while True:
            await asyncio.sleep(2)
            if time.monotonic()-self.last_poll>(15 if self.viewer_seen else 75):
                self.end_reason='viewer_disconnected'
                return

    async def muted_keepalive(self):
        # Palabra closes an input-idle stream after about ten seconds. Preserve
        # its clock with generated silence; never reuse captured microphone PCM.
        while True:
            if self.input_muted and self.provider=='palabra':
                await self.translator.send(bytes(640))
                self.counts['provider_silence_samples']+=320
            await asyncio.sleep(.020)

    async def receive(self):
        while True:
            kind,capture,present,a,b,data=await self.source.receive()
            if kind==1:
                if (a,b)!=(RATE,1):raise ValueError('Unexpected source PCM format')
                samples=np.frombuffer(data,'<i2').astype('f4')/32768
                self.source_audio_rms=float(np.sqrt(np.mean(samples*samples))) if len(samples) else 0.0
                if self.first_source_speech_ms is None and self.source_audio_rms>.005:
                    self.first_source_speech_ms=self.now_sample()*1000/RATE
                if self.input_muted:self.counts['muted_audio_packets']+=1
                else:
                    if self.input_audio.full():
                        self.input_audio.get_nowait();self.counts['input_audio_drops']+=1
                    self.input_audio.put_nowait(data)
                self.counts['source_audio_packets']+=1
            else:
                if (a,b)!=(self.width,self.height):raise ValueError('Native video normalizer resolution mismatch')
                self.last_input_video=time.monotonic()
                now=(self.last_input_video-self.epoch)*1000
                item=(now,self.counts['source_frames'],data)
                self.video.append(item)
                self.counts['source_frames']+=1

    def model_read_until(self):
        """Commit silence where no translated audio arrived, through the model's read horizon."""
        until=model_horizon(self.now_sample(),self.headroom_ms)
        self.ledger.silence_until(until)
        return until

    async def model_pump(self):
        while True:
            until=self.model_read_until()
            while self.ledger.readers['model'].sample+MODEL_QUANTUM<=until:
                pcm=self.ledger.read('model',MODEL_QUANTUM)
                marks=await asyncio.get_running_loop().run_in_executor(self.audio_pool,self.audio.push,
                    np.frombuffer(pcm,'<i2').astype('f4')/32768)
                self.pending_marks.extend(marks);self.counts['marks']+=len(marks)
            await asyncio.sleep(.005)

    async def audio_publish(self):
        index=0
        while True:
            await asyncio.sleep(max(0,self.epoch+index*.01-time.monotonic()))
            self.ledger.silence_until((index+1)*480)
            pcm=self.ledger.read('publisher',480)
            stamp=self.epoch_ms+index*10
            await self.output.send(1,pcm,stamp,stamp,RATE,1)
            self.counts['audio_samples']+=480;index+=1

    async def video_render(self):
        index=0;last=None;last_id=0;last_source_ms=0;lead=self.headroom_ms/1000
        blank=bytes([16])*(self.width*self.height)+bytes([128])*(self.width*self.height//2)
        while True:
            current=next_render_index(index,time.monotonic()-self.epoch,self.fps,lead)
            if current>index:self.counts['missed_render_deadlines']+=current-index;index=current
            await asyncio.sleep(max(0,self.epoch+index/self.fps-lead-time.monotonic()))
            ms=index*1000/self.fps
            while self.video and self.video[0][0]<=ms-SOURCE_VIDEO_DELAY_MS:
                last_source_ms,last_id,last=self.video.popleft()
            batch,self.pending_marks=self.pending_marks,[]
            speaking=self.activity.active(round(ms*RATE/1000))
            def render():
                t=time.perf_counter();self.visual.push_marks(batch)
                if last is None:return blank,{'state':'warming'},(time.perf_counter()-t)*1000,None,None,None
                bgr=(self.colour.decode(last) if self.colour else decode_i420_fast(last,self.width,self.height));t1=time.perf_counter()
                frame,state=self.visual.render(bgr,last_id,ms,source_time_ms=last_source_ms,speech_active=speaking);t2=time.perf_counter()
                encoded=self.colour.encode(frame) if self.colour else encode_i420_fast(frame);t3=time.perf_counter()
                stages=dict(decode=(t1-t)*1000,visual=(t2-t1)*1000,encode=(t3-t2)*1000)
                neutral=None
                revision=getattr(self.visual,'neutral_revision',0)
                if revision!=self.neutral_revision:
                    image=getattr(self.visual,'neutral_frame',None)
                    if image is not None:neutral=self.colour.encode(image) if self.colour else encode_i420_fast(image)
                    self.neutral_revision=revision
                return encoded,state,(time.perf_counter()-t)*1000,stages,neutral,getattr(self.visual,'identity_revision',0)
            frame,state,elapsed,stages,neutral,identity=await self.owner(render)
            if identity is not None:
                if self.continuity is None:self.continuity=ClosedMouthVideo(blank)
                self.continuity.update_neutral(neutral,identity)
            if stages:
                self.stage_timings.append(stages)
                # The mixer held an earlier pose because the mark after this frame had not arrived.
                newest=state.get('newest_mark_ms')
                if newest is None or newest<ms:self.counts['pose_late_frames']+=1
            state=dict(state,identity_revision=identity)
            self.frames[index]=(frame,state);self.timings.append(elapsed)
            self.last_render_state=state
            self.render_reasons[state.get('reason') or state['state']]+=1
            self.counts['rendered_frames']+=1
            # At most the configured lead plus transient jitter; never queue old video.
            for key in list(self.frames):
                if key<index-8:del self.frames[key]
            index+=1

    async def clear_scene(self):
        if self.closed or self.visual is None:
            raise ValueError('Scene is unavailable')
        revision=await self.owner(self.visual.clear_scene)
        if self.closed:raise ValueError('Session is closed')
        if self.continuity is not None:self.continuity.update_neutral(None,revision)
        self.counts['scene_clears']+=1
        return dict(cleared=True)

    async def video_publish(self):
        index=0
        blank=bytes([16])*(self.width*self.height)+bytes([128])*(self.width*self.height//2)
        while True:
            current=int((time.monotonic()-self.epoch)*self.fps)
            if current>index:self.counts['missed_video_deadlines']+=current-index;index=current
            await asyncio.sleep(max(0,self.epoch+index/self.fps-time.monotonic()))
            ms=index*1000/self.fps
            frame,state=self.frames.pop(index,(None,None))
            if frame is None:self.counts['render_fallback_frames']+=1
            if self.continuity is None:self.continuity=ClosedMouthVideo(blank)
            stalled=self.last_input_video is not None and time.monotonic()-self.last_input_video>SOURCE_VIDEO_DELAY_MS/1000
            frame,state=self.continuity.choose(frame,state,ms,stalled=stalled)
            if state.get('neutral_hold'):self.counts['neutral_hold_frames']+=1
            stamp=self.epoch_ms+round(ms)
            await self.output.send(2,frame,stamp,stamp,self.width,self.height)
            self.record_frame(state,ms)
            self.latest_state=state;self.states[state['state']]+=1
            self.counts['output_frames']+=1
            if state.get('mouth_replaced'):self.counts['replacement_frames']+=1
            for key in list(self.frames):
                if key<index:del self.frames[key]
            index+=1

    def record_frame(self,state,ms):
        """Published-frame diagnostics, exclusively on the event-loop owner."""
        replaced=bool(state.get('mouth_replaced'))
        if replaced and self.first_replacement_ms is None:self.first_replacement_ms=ms
        if self.first_replacement_ms is not None:
            self.counts['post_activation_frames']+=1
            self.counts['post_activation_replacements']+=replaced
        if self.first_replacement_ms is not None and not replaced and not state.get('mouth_hidden'):
            if self.source_run==0:self.counts['source_return_runs']+=1
            self.source_run+=1
            self.counts['longest_source_return_frames']=max(self.counts['longest_source_return_frames'],self.source_run)
            self.last_source_return=dict(time_ms=ms,reason=state.get('reason') or state['state'],run_frames=self.source_run)
        else:self.source_run=0
        self.replacement_window.append(replaced)
        self.published_reasons[state.get('reason') or state['state']]+=1
        key=(state['state'],state.get('reason'),state.get('samples'),bool(state.get('observation_held')))
        if key!=self.last_event:
            self.events.append(dict(time_ms=ms,state=state['state'],reason=state.get('reason'),
                samples=state.get('samples'),mouth_replaced=replaced,observation_held=bool(state.get('observation_held'))))
            self.last_event=key

    def report(self):
        elapsed=(self.ended or time.monotonic())-self.epoch if self.epoch else 0
        onset=self.first_source_speech_ms
        latency=dict(first_source_speech_ms=onset,first_translated_audio_ms=self.first_translated_audio_ms,first_translated_playout_ms=self.first_translated_playout_ms)
        if onset is not None and self.first_translated_audio_ms is not None:
            latency['first_provider_audio_after_source_ms']=round(self.first_translated_audio_ms-onset,1)
            latency['first_playout_after_source_ms']=round(self.first_translated_playout_ms-onset,1)
            measurable=self.first_translated_audio_ms>=onset
            latency['onset_status']='measured' if measurable else 'provider_preroll_before_source_speech'
            latency['first_playout_within_video_delay']=(0<=self.first_translated_playout_ms-onset<=SOURCE_VIDEO_DELAY_MS) if measurable else None
        if self.translated_preroll_rms:
            latency['pre_source_rms_median']=round(float(np.median(self.translated_preroll_rms)),1)
            latency['pre_source_rms_p95']=round(float(np.percentile(self.translated_preroll_rms,95)),1)
        return dict(id=self.id,provider=self.provider,language=self.language,latency=latency,language_switch=self.language_state(),source_kind=self.source_kind,
            source_audio_rms=self.source_audio_rms,input_muted=self.input_muted,capture_echo_cancellation=self.capture_echo_cancellation,input_events=list(self.input_events),
            limit_seconds=self.limit_seconds,remaining_seconds=round(self.remaining_seconds(),2),elapsed_s=round(elapsed,2),source_age_s=round(time.monotonic()-self.last_input_video,2) if self.last_input_video else None,
            counts=dict(self.counts),audio_delivery=list(self.audio_delivery),processing_region=getattr(self.args,'processing_region',None) if self.source_kind=='channel' else None,render_headroom_ms=self.headroom_ms,audio_continuation_ms=self.continuation_ms,provider_input_chunk_ms=getattr(self.translator,'input_chunk_ms',None),source_video_delay_ms=SOURCE_VIDEO_DELAY_MS,translation_model=getattr(self.translator,'model',None) or getattr(self.translator,'model_name',None),state=self.latest_state,states=dict(self.states),
            first_replacement_ms=self.first_replacement_ms,reset_counts=self.last_render_state.get('reset_counts',{}),render_reasons=dict(self.render_reasons),published_reasons=dict(self.published_reasons),
            replacement_window_pct=100*sum(self.replacement_window)/len(self.replacement_window) if self.replacement_window else 0,
            post_activation_replacement_pct=100*self.counts['post_activation_replacements']/self.counts['post_activation_frames'] if self.counts['post_activation_frames'] else None,
            events=list(self.events),last_source_return=self.last_source_return,
            render_median_ms=float(np.median(self.timings)) if self.timings else None,
            render_p95_ms=float(np.percentile(self.timings,95)) if self.timings else None,
            stage_medians_ms={k:float(np.median([t[k] for t in self.stage_timings])) for k in ('decode','visual','encode')} if self.stage_timings else {},
            submitted_fps=self.counts['output_frames']/elapsed if elapsed else 0,
            captions=list(self.captions),closed=self.closed,error=self.error,error_details=self.error_details,failed_component=self.failed_component,end_reason=self.end_reason,
            native_handoff=[t.native_summary for t in self.transports if t.native_summary],
            ledger=self.ledger.evidence())

    async def supervise(self):
        try:
            done,_=await asyncio.wait(self.tasks,timeout=self.remaining_seconds(),return_when=asyncio.FIRST_COMPLETED)
            if not done:self.end_reason='session_limit'
            for task in done:
                self.failed_component=task.get_name()
                task.result()
                if self.end_reason=='viewer_disconnected':return
                raise RuntimeError('Media task ended before the session deadline')
        except Exception as error:
            self.error=type(error).__name__;self.end_reason="media_error"
            from .palabra_translate import PalabraStreamError
            if isinstance(error,PalabraStreamError):self.error_details=error.safe_details
            import logging
            logging.getLogger(__name__).warning('Media failed: component=%s type=%s details=%s',self.failed_component,self.error,self.error_details)
        finally:await self.close()

    def close_visual(self):
        try:
            if self.colour:self.colour.close();self.colour=None
        finally:
            if self.visual:self.visual.close();self.visual=None

    def close_audio(self):self.audio=None

    async def close(self):
        if self._close_task is None:self._close_task=asyncio.create_task(self._close())
        try:await asyncio.shield(self._close_task)
        except asyncio.CancelledError:
            await self._close_task
            raise

    async def _close(self):
        self.closed=True;self.ended=time.monotonic()
        if self.end_reason is None:self.end_reason="stopped"
        try:
            if self.start_task and not self.start_task.done():
                self.start_task.cancel();await asyncio.gather(self.start_task,return_exceptions=True)
            for task in self.tasks:task.cancel()
            await asyncio.gather(*self.tasks,return_exceptions=True)
            if self.translator:
                with suppress(Exception):await self.translator.close()
            for t in self.transports:
                with suppress(Exception):await t.close()
            # Queue cleanup even when startup's executor future was cancelled:
            # the queued builder may still assign its objects after cancellation.
            with suppress(Exception):await self.owner(self.close_visual)
            with suppress(Exception):
                await asyncio.get_running_loop().run_in_executor(self.audio_pool,self.close_audio)
            self.pool.shutdown(wait=True);self.audio_pool.shutdown(wait=True)
            report=self.report();report.pop('captions',None)
            try:(self.work/'report.json').write_text(json.dumps(report,indent=2))
            except OSError:self.error='ReportWriteError'
        finally:self.finished=True
