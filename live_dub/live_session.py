"""Bounded browser Agora source → shared translated PCM/A2C → Agora output session."""
import asyncio
from collections import deque, Counter
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
import multiprocessing
from . import source_tracking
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
from .source_activity import SourceQuietTimeline
from .pcm_ledger import PcmLedger, RATE
from .continuity import SpeechActivity, ClosedMouthVideo
from .source_slots import SourceSlots, MediaClock
from .slotted_translation import SlottedTranslation
from .passive_mouth import PassiveCompositor
from .colour709 import decode_i420_fast, encode_i420_fast, encode_i420_composite
from .translation import make_translation
from .palabra_translate import SWITCH_TARGETS, DELTA2_TARGETS, TargetRefused
from .channel import rtc_token
from .limits import SESSION_SECONDS,TOKEN_TTL_SECONDS,SOURCE_VIDEO_DELAY_MS
from .video_recovery import VideoRecovery,Matte,validate_mode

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
        from .appearance_settings import AppearanceOptions
        self.appearance_options=getattr(args,'appearance_options',AppearanceOptions())
        self.appearance_state={}
        delay_option='gemini_source_delay_ms' if provider=='gemini' else 'palabra_source_delay_ms'
        self.source_video_delay_ms=int(getattr(args,delay_option,SOURCE_VIDEO_DELAY_MS))
        self.width=int(getattr(args,'video_width',640))
        if self.width not in (640,960,1280):raise ValueError('Unsupported video width')
        self.height=self.width*9//16
        self.render_fps=int(getattr(args,'render_fps',30))
        self.fps=30
        if self.render_fps not in (20,25,30):raise ValueError('Unsupported render frame rate')
        self.source_window=None;self.source_window_epoch_ms=None;self.source_window_applied=False
        from .appearance_history import AppearanceHistory
        self.appearance_history=AppearanceHistory(args.work/'placeholder')
        self.reference_source=None
        self.source_kind=source_kind;self.input_muted=False;self.capture_echo_cancellation=None;self.input_events=deque(maxlen=32)
        self.input_channel=input_channel
        self.id=secrets.token_hex(8);self.channel='live-dub-output-'+self.id
        self.work=args.work/self.id;self.work.mkdir(parents=True,mode=0o700)
        self.appearance_history.directory=self.work/'appearance-history'
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='live-GL')
        self.audio_pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='live-A2C')
        self.tracking_pool=ProcessPoolExecutor(max_workers=1,mp_context=multiprocessing.get_context('spawn'),
            initializer=source_tracking.initialize,initargs=(str(getattr(args,'landmarks','')),getattr(args,'landmark_delegate','cpu')))
        self.tracker=None;self.tracking_started=False;self.calibration_ready=False;self.calibration_revision=None;self.scene_generation=0;self.calibration_source_after=0;self.source_audio_cursor=None;self.video_source_anchor=None;self.video_clock_previous=None;self.video_last_sample=None;self.observations={};self.tracking_timings=deque(maxlen=180)
        self.visual=self.audio=self.translator=self.colour=None
        self.input_audio=asyncio.Queue(maxsize=32);self.viewer_seen=False
        self.transports=[];self.tasks=[];self.video=deque(maxlen=360);self.frames={};self.frame_mattes={}
        self.video_recovery=VideoRecovery(self.width,self.height)
        self.render_lateness=deque(maxlen=300)
        self.source_clock=MediaClock();self.source_publish_offsets=deque(maxlen=120);self.slots=SourceSlots()
        self.video_periods=deque(maxlen=31);self.video_sdk_last_sample=None
        self.video_clock_events=deque(maxlen=64)
        if provider=='gemini':
            max_rate=float(getattr(args,'gemini_max_speech_rate',1.))
            self.slots=SourceSlots(max_rate=max_rate,base_rate=min(1.1,max_rate),delay_ms=self.source_video_delay_ms)
        elif provider=='palabra':
            max_rate=float(getattr(args,'palabra_max_speech_rate',1.))
            self.slots=SourceSlots(max_rate=max_rate,base_rate=1.,delay_ms=self.source_video_delay_ms)
        self.slots.on_audio=self.received_slot_audio
        self.input_run_start=None;self.input_run_received=0;self.input_run_sent=0
        self.activity=SpeechActivity();self.continuity=None;self.neutral_revision=-1
        self.pending_marks=[];self.ledger=PcmLedger();self.captions=deque(maxlen=20)
        self.counts=Counter();self.timings=deque(maxlen=300);self.stage_timings=deque(maxlen=300);self.states=Counter();self.render_reasons=Counter();self.published_reasons=Counter();self.replacement_window=deque(maxlen=3*self.fps);self.events=deque(maxlen=128);self.last_event=None;self.first_replacement_ms=None;self.last_render_state={}
        self.translated_preroll_rms=deque(maxlen=128)
        self.audio_delivery=deque(maxlen=2048)
        self.audio_phrase_ended=True
        self.first_source_speech_ms=self.first_translated_audio_ms=self.first_translated_playout_ms=None
        self.source_quiet=SourceQuietTimeline();self.source_audio_rms=0.0;self.source_run=0;self.last_source_return=None;self.last_input_video=None;self.last_poll=time.monotonic()
        self.epoch=None;self.epoch_ms=None;self.latest_state={'state':'warming'};self.closed=False;self.started=time.monotonic()
        self.first_published_energy_sample=None;self.published_energy_run=0
        self.audio_tail=None;self.start_task=None;self.background=None;self.error=None;self.error_details=None;self.failed_component=None;self.end_reason=None;self.ended=None;self.finished=False;self._close_task=None
        self.output_resampler=self.new_output_resampler()
        self.input_resampler=soxr.ResampleStream(RATE,16000,1,dtype='float32',quality='HQ')
        self.input_pending=np.zeros(0,np.float32)
        self.headroom_ms=int(getattr(args,'render_headroom_ms',160))
        self.slots.clock=self.now_sample
        self.slots.lookahead_samples=(self.headroom_ms+POSE_LEAD_MS)*RATE//1000
        self.continuation_ms=PALABRA_CONTINUATION_MS if provider=='palabra' else CONTINUATION_MS
        # `language` is the ready source target; earlier owned streams can still drain.
        # `wanted` is the target the viewer last chose.
        # `applying` is the target of an update that Palabra has not answered yet.
        self.wanted=language;self.applying=None;self.switch_error=None;self.switch_revision=0
        self.switch_wake=asyncio.Event();self.switch_events=deque(maxlen=64)

    async def owner(self,fn,*args):
        return await asyncio.get_running_loop().run_in_executor(self.pool,functools.partial(fn,*args))

    def build_visual(self):
        focused=self.source_kind in ('channel','reference') and getattr(self.args,'processing_region',None)
        processing_width=480 if focused else self.width
        self.visual=PassiveCompositor(self.args.landmarks,processing_width,processing_width*9//16,self.fps,
            jaw_correction=True,steady=True,local_mouth_skin=True,direct_mouth_sampling=True,
            analytic_jaw=True,landmark_delegate=self.args.landmark_delegate,deferred_calibration=getattr(self.args,"deferred_calibration",False),adaptive_mouth_mask=getattr(self.args,"adaptive_mouth_mask",False),progressive_appearance=getattr(self.args,'progressive_appearance',False),appearance_lab=True)
        if self.source_kind in ('channel','reference') and getattr(self.args,'processing_region',None):
            from .focused_compositor import FocusedCompositor
            self.visual=FocusedCompositor(self.visual,self.args.processing_region,(self.width,self.height))
        self.visual.worker.pose_period_ms=1000/self.render_fps
        self.visual.worker.configure_appearance(self.appearance_options)
        self.visual.moving_video=True
        self.visual.worker.detector.close()
        self.visual.worker.detector=None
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
        self.tracking_started=True
        await asyncio.wait_for(asyncio.get_running_loop().run_in_executor(self.tracking_pool,source_tracking.ready),10)
        self.ensure_open()
        await asyncio.get_running_loop().run_in_executor(self.audio_pool,self.build_audio)
        self.ensure_open()
        def factory(language,audio,caption):
            return make_translation(self.provider,language,audio,caption,self.args.env,
                palabra_model=getattr(self.args,'palabra_model','standard'),
                palabra_input_chunk_ms=getattr(self.args,'palabra_input_chunk_ms',40))
        self.translator=SlottedTranslation(factory,self.slots,self.language,self.now_sample,self.caption)
        await self.translator.start()
        self.ensure_open()
        self.output=await self.native('publish',1002)
        self.ensure_open()
        self.source=await self.native('subscribe',self.input_channel.observer_uid,self.input_channel.source_uid)
        self.ensure_open()
        self.epoch=time.monotonic();self.epoch_ms=int(time.time()*1000)
        self.tasks=[asyncio.create_task(fn(),name=name) for name,fn in
                    [('agora_receive',self.receive),('translation_input',self.provider_input_pump),
                     ('translation_receive',self.translator.receive),('translation_keepalive',self.muted_keepalive),
                     ('language_switch',self.language_pump),
                     ('viewer_watch',self.client_watch),('mouth_model',self.model_pump),
                     ('audio_publish',self.audio_publish),('source_tracking',self.prepare_video),('video_render',self.video_render),('video_publish',self.video_publish)]]
        self.background=asyncio.create_task(self.supervise())
        incoming=self.input_channel
        return dict(id=self.id,output=dict(app_id=self.args.app_id,channel=self.channel,
                    uid=1004,token=self.output_token(1004),publisher_uid=1002),
                    input=dict(app_id=incoming.app_id,channel=incoming.channel,
                    uid=incoming.browser_uid if incoming.string_uids else int(incoming.browser_uid),
                    source_uid=incoming.source_uid if incoming.string_uids else int(incoming.source_uid),token=incoming.browser_token),
                    width=self.width,height=self.height,fps=self.fps,render_fps=self.render_fps,video_recovery=dict(mode=self.video_recovery.mode),timing_policy="source_slots",limit_seconds=self.limit_seconds,remaining_seconds=int(self.remaining_seconds()),
                    provider=self.provider,language=self.language,source=self.source_kind,epoch_ms=self.epoch_ms,processing_region=getattr(self.args,'processing_region',None) if self.source_kind in ('channel','reference') else None,render_headroom_ms=self.headroom_ms,audio_continuation_ms=0,provider_input_chunk_ms=getattr(self.translator,'input_chunk_ms',None),source_video_delay_ms=self.source_video_delay_ms,translation_model=getattr(self.translator,'model',None) or getattr(self.translator,'model_name',None),language_switch=self.language_state())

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
        # Slotted streams prepare in parallel with old playback. Legacy shared
        # streams still have to drain before their in-place provider update.
        phase=None if pending is None else 'applying' if isinstance(self.translator,SlottedTranslation) or self.applying==pending or self.phrase_finished() else 'draining'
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
            if isinstance(self.translator,SlottedTranslation):self.translator.set_switch_pending(language!=self.language)
            self.switch_event('requested' if language!=self.language else 'cancelled',language)
            self.switch_wake.set()
        return self.language_state()

    def on_target(self,language):
        # Slotted sessions call this at source handover; legacy adapters call it
        # on acknowledgement. Earlier owned streams keep their existing PCM.
        self.language=language;self.counts['language_switches']+=1
        # Anything the resampler still holds is the previous target's and must not lead the next phrase.
        self.output_resampler=self.new_output_resampler()
        if self.applying is None:
            # An acknowledgement that arrived after its wait was abandoned still took effect.
            self.wanted=language;self.switch_error=None
            if isinstance(self.translator,SlottedTranslation):self.translator.set_switch_pending(language!=self.language)
        self.switch_event('ready',language)

    def phrase_finished(self):
        """No dubbed phrase is in flight at the provider or still waiting in the local queue.

        The provider's last chunk is not the end of playback: the ledger still holds that audio
        until the publisher has read past it.
        """
        if self.translator.phrase_open():return False
        if isinstance(self.translator,SlottedTranslation) and any(not slot.dropped and slot.pcm for slot in self.slots.slots.values()):return False
        return self.audio_tail is None or self.ledger.readers['publisher'].sample>=self.audio_tail

    async def language_pump(self):
        while True:
            await self.switch_wake.wait();self.switch_wake.clear()
            while self.wanted!=self.language:
                target=self.wanted
                slot=getattr(self.translator,'wait_command_slot',None)
                if slot is not None:await slot()
                if target!=self.wanted:continue
                if not isinstance(self.translator,SlottedTranslation) and not self.phrase_finished():
                    await asyncio.sleep(.02);continue
                self.applying=target;self.switch_event('applying',target)
                try:
                    if isinstance(self.translator,SlottedTranslation):
                        if not await self.translator.set_target(target,lambda:self.wanted==target):continue
                    else:await self.translator.set_target(target)
                    if self.language!=target:self.on_target(target)
                except TargetRefused as error:
                    # The provider keeps its previous target, so the session carries on with it.
                    self.counts['language_switch_failures']+=1
                    self.switch_error=dict(language=target,reason=error.reason)
                    if self.wanted==target:self.wanted=self.language
                    self.switch_event('failed',target)
                finally:
                    self.applying=None
                    if isinstance(self.translator,SlottedTranslation):self.translator.set_switch_pending(self.wanted!=self.language)

    def set_input_state(self,muted,echo_cancellation=None):
        if self.closed:raise ValueError('Session is closed')
        changed=muted!=self.input_muted
        self.input_muted=muted;self.capture_echo_cancellation=echo_cancellation
        if changed:
            while not self.input_audio.empty():self.input_audio.get_nowait()
            self.input_pending=np.zeros(0,np.float32)
            self.input_run_start=None
            self.input_resampler=soxr.ResampleStream(RATE,16000,1,dtype='float32',quality='HQ')
            if self.translator:self.translator.discard_input_buffer()
        self.input_events.append(dict(time_ms=self.now_sample()*1000/RATE if self.epoch else 0,
            muted=muted,echo_cancellation=echo_cancellation))

    def bind_source_window(self,start_epoch_ms):
        if self.closed or self.source_window is None:raise ValueError('No active finite source window')
        if type(start_epoch_ms) is not int or abs(start_epoch_ms-int(time.time()*1000))>10000:
            raise ValueError('Invalid source presentation epoch')
        if self.first_source_speech_ms is not None or self.source_window_epoch_ms is not None:
            raise ValueError('Bind the source epoch once before speech')
        self.source_window_epoch_ms=start_epoch_ms;self.source_window_applied=False
        if self.video_source_anchor is not None:self.apply_source_window(self.video_source_anchor[1])
        return dict(bound=True)

    def apply_source_window(self,source_sample):
        if self.source_window is None or self.source_window_applied:return
        end=source_sample+sum(self.source_window)*RATE//1000
        if self.source_window_epoch_ms is not None:
            if self.video_source_anchor is None:return
            pts,sample=self.video_source_anchor
            end=sample+(self.source_window_epoch_ms-pts+sum(self.source_window))*RATE//1000
        self.slots.limit_source(end);self.source_window_applied=True

    async def forward_input(self,data,source_sample=None):
        if self.input_muted:
            self.counts['muted_audio_packets']+=1
            return
        if source_sample is not None:
            expected=None if self.input_run_start is None else self.input_run_start+self.input_run_received
            if expected is None or abs(source_sample-expected)>RATE//100:
                self.input_resampler=soxr.ResampleStream(RATE,16000,1,dtype='float32',quality='HQ')
                self.input_pending=np.zeros(0,np.float32)
                self.counts['input_run_resets']+=1
                self.input_run_start=source_sample;self.input_run_received=self.input_run_sent=0
            self.input_run_received+=len(data)//2
        converted=self.input_resampler.resample_chunk(np.frombuffer(data,'<i2').astype('f4')/32768)
        self.input_pending=np.concatenate((self.input_pending,converted))
        while not self.input_muted and len(self.input_pending)>=320:
            block,self.input_pending=self.input_pending[:320],self.input_pending[320:]
            pcm=np.rint(np.clip(block,-1,1)*32767).astype('<i2').tobytes()
            if hasattr(self.translator,'send_at'):
                await self.translator.send_at(pcm,self.input_run_start+self.input_run_sent*3)
            else:await asyncio.wait_for(self.translator.send(pcm),2)
            self.input_run_sent+=320
            self.counts['provider_input_samples']+=320

    async def provider_input_pump(self):
        while True:
            data,source_sample=await self.input_audio.get()
            await self.forward_input(data,source_sample)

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
            if self.input_muted and self.provider=='palabra' and not isinstance(self.translator,SlottedTranslation):
                await self.translator.send(bytes(640))
                self.counts['provider_silence_samples']+=320
            await asyncio.sleep(.020)

    async def receive(self):
        while True:
            kind,capture,present,a,b,data=await self.source.receive()
            generation=self.source_clock.resets
            source_sample=self.source_clock.sample(capture,self.now_sample(),kind)
            if self.source_clock.resets!=generation:
                # Outlier packets were mapped to receipt time, so old buffered
                # positions remain valid. Re-anchoring must not discard the
                # next four seconds of already-buffered body frames or speech.
                self.counts['source_clock_reanchors']+=1
                if getattr(self.args,'progressive_appearance',False):self.source_quiet.clear()
            if kind==1:
                quiet_sample=source_sample
                if self.source_audio_cursor is None or abs(source_sample-self.source_audio_cursor)>RATE//4:
                    self.source_audio_cursor=source_sample
                    self.counts['source_audio_clock_anchors']+=1
                source_sample=self.source_audio_cursor
                self.source_audio_cursor+=len(data)//2
                if (a,b)!=(RATE,1):raise ValueError('Unexpected source PCM format')
                if getattr(self.args,'progressive_appearance',False):self.source_quiet.add(quiet_sample,data,known=not self.input_muted)
                samples=np.frombuffer(data,'<i2').astype('f4')/32768
                self.source_audio_rms=float(np.sqrt(np.mean(samples*samples))) if len(samples) else 0.0
                if self.first_source_speech_ms is None and self.source_audio_rms>.005:
                    self.first_source_speech_ms=source_sample*1000/RATE
                if self.input_muted:self.counts['muted_audio_packets']+=1
                else:
                    if self.input_audio.full():
                        self.input_audio.get_nowait();self.counts['input_audio_drops']+=1
                    self.input_audio.put_nowait((data,source_sample))
                self.counts['source_audio_packets']+=1
            else:
                if (a,b)!=(self.width,self.height):raise ValueError('Native video normalizer resolution mismatch')
                sdk_sample=source_sample
                clock_event=None
                minor_correction=False
                period=round(float(np.mean(self.video_periods))) if self.video_periods else RATE//self.fps
                predicted=self.video_last_sample+period if self.video_last_sample is not None else sdk_sample
                if present>1_000_000_000_000:
                    if self.video_source_anchor is None:self.video_source_anchor=(present,source_sample)
                    # Preserve original cadence through small SDK callback jitter,
                    # but never rebase the whole stream on corrupt metadata. The
                    # common audio/video SDK clock bounds its allowed deviation.
                    metadata_sample=self.video_source_anchor[1]+(present-self.video_source_anchor[0])*48
                    step=metadata_sample-self.video_last_sample if self.video_last_sample is not None else 0
                    cadence_ok=abs(metadata_sample-predicted)<=RATE//100
                    last_metadata=self.video_clock_previous
                    sdk_agrees=(last_metadata is not None and present>last_metadata[0]
                        and abs((present-last_metadata[0])*48-(sdk_sample-last_metadata[1]))<=RATE//10)
                    if abs(metadata_sample-sdk_sample)<=2*RATE and (self.video_last_sample is None or cadence_ok or sdk_agrees):
                        source_sample=metadata_sample
                        # Still-image transport can lower its FPS during warm-up.
                        # Do not learn that long gap as the active-video cadence.
                        if RATE//45<=step<=RATE//20:self.video_periods.append(step)
                        if last_metadata is None or present!=last_metadata[0]:self.video_clock_previous=(present,sdk_sample)
                    else:
                        self.counts['video_metadata_clock_disagreements']+=1
                        clock_event=dict(source_id=self.counts['source_frames'],sdk_ms=sdk_sample*1000/RATE,
                            metadata_ms=metadata_sample*1000/RATE,predicted_ms=predicted*1000/RATE,period_ms=period*1000/RATE)
                        if self.video_sdk_last_sample is not None and sdk_sample<self.video_sdk_last_sample:
                            source_sample=max(sdk_sample,self.video_last_sample+RATE//1000)
                        else:
                            source_sample=predicted if abs(predicted-sdk_sample)<=2*RATE else sdk_sample
                self.video_sdk_last_sample=sdk_sample
                if self.video_last_sample is not None and source_sample<=self.video_last_sample:
                    source_sample=self.video_last_sample+RATE//1000
                    self.counts['video_pts_minor_corrections']+=1
                    minor_correction=True
                self.video_last_sample=source_sample
                if clock_event is not None:
                    clock_event['chosen_ms']=source_sample*1000/RATE
                    self.video_clock_events.append(clock_event)
                self.apply_source_window(source_sample)
                self.last_input_video=time.monotonic()
                now=source_sample*1000/RATE
                if getattr(self.args,'progressive_appearance',False):
                    self.source_quiet.note_video(self.counts['source_frames'],clock_event is None and not minor_correction and abs(source_sample-sdk_sample)<=RATE//10)
                item=(now,self.counts['source_frames'],data)
                self.video.append(item)
                self.counts['source_frames']+=1

    def model_read_until(self):
        """Commit silence where no translated audio arrived, through the model's read horizon."""
        until=model_horizon(self.now_sample(),self.headroom_ms)
        # Publication can stall independently of inference. Bound the model's
        # read-ahead by retained PCM capacity, keeping one quantum of reserve.
        # Do not enlarge the buffer, overwrite PCM or skip either reader.
        capacity=min(reader.sample for reader in self.ledger.readers.values())+max(0,self.ledger.limit-MODEL_QUANTUM)
        if until>capacity:
            until=capacity;self.counts['model_backpressure_cycles']+=1
        self.commit_audio(until)
        return until

    def received_slot_audio(self,pcm):
        samples=np.frombuffer(pcm,'<i2').astype('f4')
        if len(samples) and np.sqrt(np.mean(samples*samples))>12 and self.first_translated_audio_ms is None:
            self.first_translated_audio_ms=self.now_sample()*1000/RATE

    def commit_audio(self,until):
        if not isinstance(self.translator,SlottedTranslation) or (self.source_window is not None and not self.source_window_applied):
            self.ledger.silence_until(until)
            return
        start=self.ledger.tail
        if until<=start:return
        pcm=self.slots.commit(start,until)
        self.ledger.append(pcm)
        self.activity.append(pcm,start)
        voiced=np.flatnonzero(np.frombuffer(pcm,'<i2'))
        if len(voiced):
            self.audio_tail=start+int(voiced[-1])+1
            self.counts['translated_samples']+=len(voiced)
            if self.first_translated_playout_ms is None:
                self.first_translated_playout_ms=(start+int(voiced[0]))*1000/RATE

    def source_video_at(self,output_ms):
        cutoff=output_ms-self.source_video_delay_ms
        return next((item for item in reversed(self.video) if item[0]<=cutoff),None)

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
            self.commit_audio((index+1)*480)
            pcm=self.ledger.read('publisher',480)
            if self.first_published_energy_sample is None:
                block=np.frombuffer(pcm,'<i2').astype('f4')
                self.published_energy_run=self.published_energy_run+1 if np.sqrt(np.mean(block*block))>160 else 0
                if self.published_energy_run>=2:self.first_published_energy_sample=(index-1)*480
            stamp=self.epoch_ms+index*10
            await self.output.send(1,pcm,stamp,stamp,RATE,1)
            self.counts['audio_samples']+=480;index+=1

    async def prepare_video(self):
        previous=-1;last_observed_ms=-10000
        region=getattr(self.visual,'region',None)
        inner=self.visual.inner if region else self.visual
        while True:
            earliest=self.now_sample()*1000/RATE-self.source_video_delay_ms+self.headroom_ms+100
            item=next((row for row in self.video if row[1]>previous and row[0]>=earliest),None)
            if item is None:
                await asyncio.sleep(.002);continue
            source_ms,source_id,raw=item;previous=source_id
            # Rendering starts behind the source delay. Do not spend the entire
            # warm-up tracking 30fps while waiting for rendered calibration.
            reference_warmed=self.source_kind=='reference' and source_id-self.calibration_source_after>=12
            if (self.calibration_ready or reference_warmed) and source_ms-last_observed_ms<100:continue
            last_observed_ms=source_ms
            bgr,landmarks,elapsed,tracking_counts=await asyncio.wait_for(asyncio.get_running_loop().run_in_executor(self.tracking_pool,
                source_tracking.observe,raw,self.width,self.height,source_id,self.fps,region,(inner.width,inner.height),False),10 if not self.observations else 2)
            for key,value in tracking_counts.items():self.counts[key]=value
            self.observations[source_id]=(bgr,landmarks)
            self.counts['tracked_frames']+=1
            self.tracking_timings.append(elapsed)
            for key in list(self.observations):
                if key<source_id-240:del self.observations[key]

    async def video_render(self):
        previous=-1
        while True:
            item=next((row for row in self.video if row[1]>previous),None)
            if item is None:
                await asyncio.sleep(.002);continue
            source_ms,source_id,raw=item
            scene_generation=self.scene_generation
            ms=source_ms+self.source_video_delay_ms
            await asyncio.sleep(max(0,self.epoch+(ms-self.headroom_ms)/1000-time.monotonic()))
            previous=source_id
            if source_id<self.calibration_source_after:continue
            if self.now_sample()*1000/RATE>ms-10:
                self.counts['missed_render_deadlines']+=1
                continue
            observation=self.observations.get(source_id)
            references=[]
            if self.calibration_ready:
                # Future source observations are already inside the fixed video
                # buffer. Track their pixels BACK to this exact current frame;
                # never overlay a neighbour's skin, jaw or background pixels.
                times={row[1]:row[0] for row in self.video if abs(row[1]-source_id)<=6}
                nearby=[(abs(times[key]-source_ms),key,value) for key,value in self.observations.items()
                    if key in times and key>=self.calibration_source_after and value[1] is not None and abs(times[key]-source_ms)<=150]
                references=[row[2] for row in sorted(nearby,key=lambda row:row[0]) if row[1]!=source_id][:3]
            if observation is None and not references:
                self.counts['missed_tracking_deadlines']+=1
                continue
            batch,self.pending_marks=self.pending_marks,[]
            speaking=self.activity.active(round(ms*RATE/1000))
            # Quiet evidence belongs to this source frame. The owner samples the
            # current controls once, after any queued live setting changes.
            source_quiet=self.source_quiet.video_quiet(source_id,round(source_ms*RATE/1000)) if not self.input_muted else None
            def render():
                if scene_generation!=self.scene_generation or source_id<self.calibration_source_after:return None
                t=time.perf_counter()
                skin_enabled=getattr(self.args,'progressive_appearance',False)
                self.appearance_history.capture(self.visual.worker,source_ms)
                self.visual.push_marks(batch)
                from .current_observation import current_landmarks
                bgr=observation[0] if observation is not None else self.colour.decode(raw) if self.colour else decode_i420_fast(raw,self.width,self.height)
                region=getattr(self.visual,'region',None)
                def focus(image):
                    if not region:return image
                    x,y,w,h=region;inner=self.visual.inner
                    return cv2.resize(image[y:y+h,x:x+w],(inner.width,inner.height))
                admit=getattr(self.visual.worker,'accepts_observation',lambda points:True) if self.calibration_ready else lambda points:True
                # Full detections remain authoritative. Never promote this flow
                # result into the reference store: chained estimates drift.
                landmarks,tracked,attempts=current_landmarks(focus(bgr),observation[1] if observation is not None else None,
                    ((focus(before),points) for before,points in references),admit)
                self.visual.worker.prepared_observation=(round(source_id*1000/self.fps),landmarks)
                t1=time.perf_counter()
                visual_kwargs=dict(source_time_ms=source_id*1000/self.fps,speech_active=speaking)
                if getattr(self.visual.worker,'mouth_lab',None) is not None or skin_enabled:
                    visual_kwargs.update(appearance_time_ms=source_ms,appearance_skip=tracked)
                if skin_enabled:visual_kwargs.update(source_quiet=source_quiet)
                frame,state=self.visual.render(bgr,source_id,ms,**visual_kwargs)
                if skin_enabled:state['appearance_source_quiet']=source_quiet
                t2=time.perf_counter()
                encoded=encode_i420_composite(raw,frame,self.visual.composite_alpha) if state.get('mouth_replaced') else raw
                t3=time.perf_counter()
                matte=Matte.capture(self.visual.composite_alpha) if state.get('mouth_replaced') else None
                return encoded,dict(state,identity_revision=self.visual.identity_revision,source_frame_id=source_id,tracked_from_nearby=tracked,tracking_attempts=attempts),(t3-t)*1000,dict(decode=(t1-t)*1000,visual=(t2-t1)*1000,encode=(t3-t2)*1000),tracked,matte
            result=await self.owner(render)
            if result is None or scene_generation!=self.scene_generation or source_id<self.calibration_source_after:
                self.counts['stale_scene_renders_discarded']+=1
                continue
            frame,state,elapsed,stages,tracked_observation,matte=result
            if getattr(self.args,'progressive_appearance',False):
                quiet_label={True:'quiet',False:'speech',None:'unknown'}[state.get('appearance_source_quiet')]
                self.counts['appearance_source_'+quiet_label]+=1
            self.render_lateness.append(self.now_sample()*1000/RATE-ms)
            if self.render_lateness[-1]>0:self.counts['renders_finished_after_publication']+=1
            if tracked_observation:
                self.counts['current_flow_render_frames']+=1
            self.counts['registration_retry_attempts']+=max(0,state.get('tracking_attempts',0)-1)
            if state.get('tracking_attempts',0)>1 and state.get('mouth_replaced'):self.counts['registration_retry_recoveries']+=1
            self.stage_timings.append(stages)
            newest=state.get('newest_mark_ms')
            if newest is None or newest<ms:self.counts['pose_late_frames']+=1
            lab_report=state.pop('appearance_lab',None)
            if lab_report is not None:self.appearance_state=lab_report
            self.frames[source_id]=(frame,state)
            self.frame_mattes[source_id]=matte
            self.timings.append(elapsed);self.last_render_state=state
            if self.calibration_revision!=state['identity_revision']:
                self.calibration_revision=state['identity_revision'];self.calibration_ready=False
            if 'samples' in state:self.calibration_ready=state['samples']>=8
            self.render_reasons[state.get('reason') or state['state']]+=1
            self.counts['rendered_frames']+=1
            for key in list(self.frames):
                if key<source_id-96:
                    del self.frames[key];self.frame_mattes.pop(key,None)

    def set_video_recovery(self,mode):
        if self.closed:raise ValueError('Session is closed')
        self.video_recovery.mode=validate_mode(mode)
        return dict(mode=self.video_recovery.mode)

    async def set_appearance(self,settings):
        from .appearance_settings import parse_options
        if self.closed or self.visual is None:raise ValueError('No active renderer')
        options=parse_options(settings,self.appearance_options)
        def configure():
            if self.closed or self.visual is None:raise ValueError('No active renderer')
            previous=self.visual.worker.appearance_applied_revision
            self.visual.worker.configure_appearance(options)
            changed=self.visual.worker.appearance_applied_revision!=previous
            if changed:self.visual.sync_appearance_revision()
            self.appearance_options=options;self.args.progressive_appearance=options.skin
            self.args.appearance_mode=options.mode if options.mode!='mesh' else 'colour' if options.colour else 'progressive_skin' if options.skin else 'baseline'
            return (self.visual.worker.mouth_lab.report() if self.visual.worker.mouth_lab else {}),changed
        self.appearance_state,changed=await self.owner(configure)
        if changed:
            self.video_recovery.clear()
            if self.continuity is not None:self.continuity.update_neutral(None,self.visual.identity_revision)
        return dict(options=options.report(),state=self.appearance_state)

    async def clear_scene(self):
        if self.closed or self.visual is None:
            raise ValueError('Scene is unavailable')
        self.scene_generation+=1
        self.calibration_source_after=self.counts['source_frames'];self.calibration_ready=False
        self.video_recovery.clear();self.frame_mattes.clear()
        def clear():
            self.appearance_history.clear();self.appearance_state={}
            return self.visual.clear_scene()
        revision=await self.owner(clear)
        if self.closed:raise ValueError('Session is closed')
        if self.continuity is not None:self.continuity.update_neutral(None,revision)
        self.calibration_revision=revision
        self.counts['scene_clears']+=1
        return dict(cleared=True)

    async def video_publish(self):
        previous=-1
        while True:
            source=next((row for row in self.video if row[1]>previous),None)
            if source is None:
                await asyncio.sleep(.002);continue
            source_ms,source_id,raw=source
            ms=source_ms+self.source_video_delay_ms
            await asyncio.sleep(max(0,self.epoch+ms/1000-time.monotonic()))
            previous=source_id
            frame,state=self.frames.pop(source_id,(None,None))
            matte=self.frame_mattes.pop(source_id,None)
            identity=getattr(self.visual,'identity_revision',0)
            if source_id<self.calibration_source_after or frame is None or not state or not state.get('mouth_replaced') or state.get('source_frame_id')!=source_id or state.get('identity_revision')!=identity:
                # The current source is the base image. An unavailable, invalid
                # or stale overlay must never replace it with a synthetic cover.
                frame,recovery=self.video_recovery.fallback(raw,source_id,source_ms,identity)
                state=dict(state='degraded',reason=(state or {}).get('reason') or 'render_deadline_missed',
                    mouth_replaced=False,source_frame_id=source_id,
                    samples=(state or {}).get('samples',0),face_detected=(state or {}).get('face_detected',False),**recovery)
                key='held_overlay_frames' if state.get('overlay_held') else 'frozen_video_frames' if state.get('whole_frame_held') else 'source_passthrough_frames'
                self.counts[key]+=1
                self.counts['longest_visual_hold_ms']=max(self.counts['longest_visual_hold_ms'],state.get('held_age_ms',0))
            else:
                self.video_recovery.remember(raw,frame,matte,source_id,source_ms,identity)
                state=dict(state,mouth_hidden=True,neutral_hold=False)
            stamp=self.epoch_ms+round(ms)
            await self.output.send(2,frame,stamp,stamp,self.width,self.height)
            self.record_frame(state,ms)
            self.latest_state=state;self.states[state['state']]+=1
            self.counts['output_frames']+=1
            if state.get('mouth_replaced'):self.counts['replacement_frames']+=1
            # Keep a small recent window for the render worker, never resample or
            # skip received source frames merely to fit a separate output FPS grid.
            while self.video and self.video[0][1]<source_id-3:self.video.popleft()
            for key in list(self.observations):
                if key<source_id-3:del self.observations[key]
            for key in list(self.frames):
                if key<source_id:
                    del self.frames[key];self.frame_mattes.pop(key,None)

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
            latency['first_playout_after_source_ms']=round(self.first_translated_playout_ms-onset,1) if self.first_translated_playout_ms is not None else None
            measurable=self.first_translated_audio_ms>=onset
            latency['onset_status']='measured' if measurable else 'provider_preroll_before_source_speech'
            latency['first_playout_within_video_delay']=(0<=self.first_translated_playout_ms-onset<=self.source_video_delay_ms) if measurable and self.first_translated_playout_ms is not None else None
        if self.translated_preroll_rms:
            latency['pre_source_rms_median']=round(float(np.median(self.translated_preroll_rms)),1)
            latency['pre_source_rms_p95']=round(float(np.percentile(self.translated_preroll_rms,95)),1)
        timing=self.slots.evidence()
        deadline=None if self.slots.source_end is None else self.slots.source_end+self.source_video_delay_ms*RATE//1000
        timing.update(first_published_energy_ms=self.first_published_energy_sample*1000/RATE if self.first_published_energy_sample is not None else None,
            committed_voice_end_ms=self.audio_tail*1000/RATE if self.audio_tail is not None else None,
            finite_window_enforced=self.source_window_applied and deadline is not None and (self.audio_tail is None or self.audio_tail<=deadline))
        timing['translation_voice']=getattr(self.translator,'voice_name',None)
        timing['source_language_hint']=getattr(self.translator,'source_hint',None)
        if isinstance(self.translator,SlottedTranslation):
            timing['provider_streams']=dict(counts=dict(self.translator.counts),drops=dict(self.translator.dropped),errors=list(self.translator.errors),source_utterances=list(self.translator.source_utterances))
        timing['video_clock_events']=list(self.video_clock_events)
        return dict(video_recovery=dict(mode=self.video_recovery.mode),render_finish_lateness_p95_ms=float(np.percentile(self.render_lateness,95)) if self.render_lateness else None,id=self.id,provider=self.provider,language=self.language,latency=latency,epoch_ms=getattr(self,'epoch_ms',None),source_timing=timing,source_publish_offset_ms=self.video_source_anchor[1]*1000/RATE-(self.video_source_anchor[0]-self.epoch_ms) if self.video_source_anchor is not None and self.epoch_ms is not None else None,tracking_delegate=getattr(self.args,'landmark_delegate','cpu'),tracking_flow_frames=self.counts['tracking_flow_frames'],source_clock_fallbacks=self.source_clock.fallbacks,source_clock=self.source_clock.evidence(),render_fps=self.render_fps,video_fps=self.fps,language_switch=self.language_state(),source_kind=self.source_kind,appearance_mode=getattr(self.args,'appearance_mode','progressive_skin' if getattr(self.args,'progressive_appearance',False) else 'baseline'),appearance_history=self.appearance_history.report(),appearance_options=self.appearance_options.report(),appearance_lab=self.appearance_state,
            source_audio_rms=self.source_audio_rms,input_muted=self.input_muted,capture_echo_cancellation=self.capture_echo_cancellation,input_events=list(self.input_events),
            limit_seconds=self.limit_seconds,remaining_seconds=round(self.remaining_seconds(),2),elapsed_s=round(elapsed,2),source_age_s=round(time.monotonic()-self.last_input_video,2) if self.last_input_video else None,
            calibration_samples=self.last_render_state.get('samples',0) if self.last_render_state.get('identity_revision')==self.calibration_revision else 0,
            counts=dict(self.counts),audio_delivery=list(self.audio_delivery),processing_region=getattr(self.args,'processing_region',None) if self.source_kind in ('channel','reference') else None,render_headroom_ms=self.headroom_ms,audio_continuation_ms=0,provider_input_chunk_ms=getattr(self.translator,'input_chunk_ms',None),source_video_delay_ms=self.source_video_delay_ms,translation_model=getattr(self.translator,'model',None) or getattr(self.translator,'model_name',None),state=self.latest_state,states=dict(self.states),
            first_replacement_ms=self.first_replacement_ms,reset_counts=self.last_render_state.get('reset_counts',{}),render_reasons=dict(self.render_reasons),published_reasons=dict(self.published_reasons),
            replacement_window_pct=100*sum(self.replacement_window)/len(self.replacement_window) if self.replacement_window else 0,
            post_activation_replacement_pct=100*self.counts['post_activation_replacements']/self.counts['post_activation_frames'] if self.counts['post_activation_frames'] else None,
            events=list(self.events),last_source_return=self.last_source_return,
            tracking_p95_ms=float(np.percentile(self.tracking_timings,95)) if self.tracking_timings else None,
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

    def release_media_buffers(self):
        """Closed reports retain evidence, never the decoded/queued media heap."""
        self.video.clear();self.frames.clear();self.observations.clear()
        self.frame_mattes.clear();self.pending_marks.clear();self.ledger.parts.clear()
        self.source_quiet.clear()
        self.input_pending=np.zeros(0,np.float32)
        while not self.input_audio.empty():self.input_audio.get_nowait()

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
            if getattr(self,'reference_source',None):await self.reference_source.close()
            for task in self.tasks:task.cancel()
            await asyncio.gather(*self.tasks,return_exceptions=True)
            self.video_recovery.clear();self.frame_mattes.clear()
            if self.translator:
                with suppress(Exception):await self.translator.close()
            self.slots.close()
            for t in self.transports:
                with suppress(Exception):await t.close()
            with suppress(Exception):await source_tracking.shutdown(self.tracking_pool,self.tracking_started)
            # Queue cleanup even when startup's executor future was cancelled:
            # the queued builder may still assign its objects after cancellation.
            with suppress(Exception):await self.owner(self.close_visual)
            with suppress(Exception):
                await asyncio.get_running_loop().run_in_executor(self.audio_pool,self.close_audio)
            self.pool.shutdown(wait=True);self.audio_pool.shutdown(wait=True)
            report=self.report();report.pop('captions',None)
            try:(self.work/'report.json').write_text(json.dumps(report,indent=2))
            except OSError:self.error='ReportWriteError'
        finally:
            self.release_media_buffers()
            self.finished=True
