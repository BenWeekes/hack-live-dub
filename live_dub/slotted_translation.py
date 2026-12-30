"""Utterance-owned provider streams for fixed source-clock deadlines.

Isolated connections associate Gemini audio with its source without guessing
from transcript arrival. Both providers share the same explicit source policy.
"""
import asyncio
from collections import Counter, deque
from dataclasses import dataclass, field
import time
import numpy as np
import soxr
from .source_slots import RATE, DELAY
from .palabra_translate import TargetRefused


@dataclass(eq=False)
class Connection:
    adapter: object = None
    receiver: object = None
    key: object = None
    source_start: int = 0
    source_end: int = 0
    voice_end: int = 0
    voiced: bool = False
    resampler: object = field(default_factory=lambda:soxr.ResampleStream(24000,RATE,1,dtype='float32',quality='HQ'))
    queue: object = field(default_factory=lambda:asyncio.Queue(maxsize=64))
    sender: object = None
    closed: bool = False
    last_warm_silence: float = 0
    cleanup: object = None


class SlottedTranslation:
    """Two warm streams plus bounded active/draining streams, all explicitly owned.

    Source VAD ends at a 300ms pause, input gap, or eight-second source limit.
    Every stream belongs to exactly one source utterance and has its own resampler.
    """
    def __init__(self, factory, slots, language, now_sample, on_caption):
        self.factory,self.slots,self.language=factory,slots,language
        self.now_sample,self.on_caption=now_sample,on_caption
        self.connections=[];self.warm=[];self.current=None;self.opening=None
        self.serial=0;self.quiet=0;self.closed=False;self.switching=False;self.drain_for_switch=False;self.wait_source_pause=False;self.switch_quiet=0;self.switch_input_midphrase=False
        self.counts=Counter();self.dropped=Counter();self.heard=deque(maxlen=3)
        self.errors=deque(maxlen=16)
        self.source_utterances=deque(maxlen=64)
        self.model=self.model_name=None;self.input_chunk_ms=20
        self.retry_after=0.;self.failures=0

    async def create(self,language,pending_target=False):
        if len(self.connections)>=12:
            self.counts['connection_bound_drops']+=1
            return None
        c=Connection()
        async def audio(samples,last=False):
            if c.closed or c.key is None:return
            if not c.voiced:
                first=None
                for pos in range(0,len(samples),240):
                    block=samples[pos:pos+240]
                    if len(block) and np.sqrt(np.mean(block*block))>.001:
                        first=max(0,pos-240);break
                if first is None:return
                samples=samples[first:];c.voiced=True
            converted=c.resampler.resample_chunk(samples,last=last)
            if last:c.resampler=soxr.ResampleStream(24000,RATE,1,dtype='float32',quality='HQ')
            self.slots.audio(c.key,np.rint(np.clip(converted,-1,1)*32767).astype('<i2').tobytes(),last=last)
        async def caption(kind,text):
            if c.key is not None:await self.on_caption(kind,text)
        c.adapter=self.factory(language,audio,caption)
        self.connections.append(c)
        started=time.monotonic()
        try:
            await asyncio.wait_for(c.adapter.start(),5)
            if self.closed or (language!=self.language and not pending_target):
                await self.dispose(c);return None
            c.receiver=asyncio.create_task(c.adapter.receive())
            c.sender=asyncio.create_task(self.sender(c))
            self.model=getattr(c.adapter,'model',None)
            self.model_name=getattr(c.adapter,'model_name',None)
            self.voice_name=getattr(c.adapter,'voice_name',None)
            self.source_hint=getattr(c.adapter,'source_hint',None)
            self.input_chunk_ms=getattr(c.adapter,'input_chunk_ms',20)
            self.counts['warmup_ms_total']+=round((time.monotonic()-started)*1000)
            self.counts['connections_ready']+=1
            return c
        except BaseException:
            await self.dispose(c)
            raise

    async def start(self):
        self.ensure_warm()
        await asyncio.shield(self.opening)
        if not self.warm:raise RuntimeError('Provider warm-up failed')

    async def sender(self,c):
        deadline=time.monotonic()
        while True:
            try:pcm=await asyncio.wait_for(c.queue.get(),.02)
            except asyncio.TimeoutError:
                if c.key is None and not getattr(c.adapter,'paced_warm_input',True):
                    if time.monotonic()-c.last_warm_silence<2:continue
                    c.last_warm_silence=time.monotonic()
                # Ordinary arrival jitter must not insert silence into live speech.
                if c is self.current and self.now_sample()-c.source_end<RATE//10:continue
                pcm=bytes(640)
                self.counts['synthetic_silence_chunks']+=1
            await asyncio.sleep(max(0,deadline-time.monotonic()))
            await c.adapter.send(pcm)
            deadline=max(deadline+.02,time.monotonic()-.04)

    def ensure_warm(self):
        if not self.closed and not self.switching and len(self.warm)<2 and self.opening is None and time.monotonic()>=self.retry_after:
            self.opening=asyncio.create_task(self.prepare())

    async def prepare(self):
        try:
            while not self.closed and len(self.warm)<2:
                c=await self.create(self.language)
                if c is None:break
                self.warm.append(c)
        except asyncio.CancelledError:raise
        except Exception as error:
            self.record_error('warmup',error)
            self.counts['warmup_failures']+=1;self.failures+=1
            self.retry_after=time.monotonic()+min(2.,.25*2**min(self.failures,3))

    def record_error(self,stage,error,key=None):
        code=getattr(error,'code',None)
        self.errors.append(dict(stage=stage,type=type(error).__name__,
            http_code=code if type(code) is int and 100<=code<=599 else None,source_utterance=key))

    def finish(self):
        c,self.current=self.current,None
        if c is not None:self.slots.progress(c.key,c.source_end,final=True)
        self.quiet=0;self.heard.clear()

    def set_switch_pending(self,pending):
        if self.drain_for_switch and not pending and self.current is None and self.switch_input_midphrase:
            self.wait_source_pause=True;self.switch_quiet=0
        self.drain_for_switch=bool(pending)

    async def send_at(self,pcm,source_sample):
        if self.closed:return
        c=self.current
        if c is not None and (source_sample-c.source_end>RATE*3//10 or source_sample-c.source_start>=8*RATE):
            self.counts['source_gap_or_duration_splits']+=1
            self.finish();c=None
        samples=np.frombuffer(pcm,'<i2').astype('f4')
        voiced=bool(len(samples) and np.sqrt(np.mean(samples*samples))>160)
        if c is None and (self.drain_for_switch or self.wait_source_pause):
            self.heard.clear();self.dropped['language_switch_input_samples']+=len(samples)*3
            if voiced:self.switch_input_midphrase=True;self.switch_quiet=0
            else:
                self.switch_quiet+=len(samples)*3
                if self.switch_quiet>=RATE*3//10:self.switch_input_midphrase=False
            if self.wait_source_pause and not self.drain_for_switch:
                if self.switch_quiet>=RATE*3//10:self.wait_source_pause=False
            return
        self.heard.append((source_sample,pcm,voiced))
        if c is None and sum(item[2] for item in self.heard)>=2:
            source_start=next(item[0] for item in self.heard if item[2])
            self.serial+=1;key=self.serial
            self.slots.open(key,source_start)
            c=self.warm.pop(0) if self.warm else Connection(closed=True)
            c.key=key;c.source_start=source_start;c.source_end=source_sample
            self.source_utterances.append(dict(key=key,language=self.language,
                source_start_ms=source_start*1000/RATE,scheduled_output_ms=(source_start+self.slots.delay)*1000/RATE))
            self.current=c;self.quiet=0
            if c.closed:self.dropped['unready_source_utterances']+=1
            else:
                for _,block,_ in self.heard:c.queue.put_nowait(block)
            self.heard.clear()
        elif c is not None and not c.closed:
            if c.queue.full():self.dropped['provider_input_drops']+=1
            else:c.queue.put_nowait(pcm)
        if c is not None:
            c.source_end=source_sample+len(samples)*3
            if voiced:c.voice_end=c.source_end
            self.slots.progress(c.key,c.source_end)
            self.quiet=0 if voiced else self.quiet+len(samples)*3
            if self.quiet>=RATE*3//10:self.finish()
        if self.current is None:self.slots.extend_latest(source_sample+len(samples)*3)
        self.ensure_warm()

    def discard_input_buffer(self):self.finish()
    def phrase_open(self):
        return self.current is not None or any(c.key is not None and not c.closed and getattr(c.adapter,'phrase_open',lambda:False)() for c in self.connections)
    async def wait_command_slot(self):pass

    async def set_target(self,language,still_wanted=None):
        # Utterances already own independent provider streams. Prepare the new
        # target while the source phrase finishes; old streams/PCM may drain
        # normally after the handover on the unchanged source clock.
        self.switching=True;prepared=None;applied=False
        try:
            if self.opening:
                task,self.opening=self.opening,None
                task.cancel();await asyncio.gather(task,return_exceptions=True)
            prepared=await self.create(language,pending_target=True)
            if prepared is None:raise TargetRefused('send_failed')
            while self.current is not None or self.switch_input_midphrase:
                if self.closed:raise asyncio.CancelledError
                if still_wanted is not None and not still_wanted():return False
                await asyncio.sleep(.01)
            if still_wanted is not None and not still_wanted():return False
            old_warm=self.warm
            self.warm=[prepared];self.language=language
            self.drain_for_switch=False;self.wait_source_pause=False;self.switch_quiet=0
            applied=True
            for c in old_warm:self.begin_dispose(c)
            return True
        except asyncio.CancelledError:raise
        except Exception as error:raise TargetRefused('send_failed') from error
        finally:
            if prepared is not None and not applied:await self.dispose(prepared)
            self.switching=False;self.ensure_warm()

    async def receive(self):
        while not self.closed:
            if self.opening and self.opening.done():
                task,self.opening=self.opening,None
                if not task.cancelled():await task
            if self.current is not None and self.now_sample()-self.current.source_end>RATE//2:
                self.counts['source_watchdog_splits']+=1;self.finish()
            for c in list(self.connections):
                if c.closed:continue
                dead=any(task is not None and task.done() for task in (c.receiver,c.sender))
                if dead:
                    for stage,task in [('receive',c.receiver),('send',c.sender)]:
                        if task is not None and task.done() and not task.cancelled():
                            error=task.exception()
                            if error is not None:self.record_error(stage,error,c.key)
                    self.counts['connection_failures']+=1
                    if c.key is not None:
                        slot=self.slots.slots.get(c.key)
                        if slot is None or not (slot.pcm or slot.cursor):self.slots.drop(c.key,'provider_failure')
                        else:self.counts['preserved_failure_utterances']+=1
                    if c is self.current:self.finish()
                    if c in self.warm:self.warm.remove(c)
                    await self.dispose(c)
                elif c is not self.current and c not in self.warm and c.key is not None and self.now_sample()>=min(c.voice_end+self.slots.delay+2*RATE,(self.slots.source_end+self.slots.delay) if self.slots.source_end is not None else c.voice_end+self.slots.delay+2*RATE):
                    await self.dispose(c)
            self.ensure_warm()
            await asyncio.sleep(.02)

    async def dispose(self,c):
        # Receive, target switching and shutdown can discover the same closed
        # stream together. One owner closes the adapter; callers share completion.
        await asyncio.shield(self.begin_dispose(c))

    def begin_dispose(self,c):
        if c.cleanup is None:
            c.closed=True
            c.cleanup=asyncio.create_task(self.dispose_once(c))
        return c.cleanup

    async def dispose_once(self,c):
        for task in (c.receiver,c.sender):
            if task:task.cancel()
        await asyncio.gather(*(t for t in (c.receiver,c.sender) if t),return_exceptions=True)
        if c.adapter:
            try:await asyncio.wait_for(c.adapter.close(),2)
            except Exception:self.counts['close_failures']+=1
        if c in self.connections:self.connections.remove(c)

    async def close(self):
        self.closed=True
        if self.opening:
            self.opening.cancel();await asyncio.gather(self.opening,return_exceptions=True)
        await asyncio.gather(*(self.dispose(c) for c in list(self.connections)))
        self.warm.clear()
