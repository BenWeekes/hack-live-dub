"""Source-clock speech slots. Late audio never moves a later utterance."""
from collections import Counter, OrderedDict, deque
from dataclasses import dataclass, field
import time
import numpy as np
from .limits import SOURCE_VIDEO_DELAY_MS

RATE = 48000
DELAY = RATE*SOURCE_VIDEO_DELAY_MS//1000
FADE = RATE // 100


@dataclass
class Slot:
    start: int
    end: int
    pcm: bytearray = field(default_factory=bytearray)
    cursor: int = 0
    admitted: bool = False
    dropped: bool = False
    finished: bool = False
    first_audio_sample: object = None
    rate: object = None
    provider_finished: bool = False
    received: int = 0
    received_voice: int = 0
    max_required_rate: float = 1.
    max_applied_rate: float = 1.
    rate_input: int = 0
    hard_end: object = None
    quiet_run: int = 0
    quiet_removed: int = 0
    last_voiced_arrival: object = None


class SourceSlots:
    """One event-loop owner; staged PCM becomes immutable only at commit().

    End is a rolling source-progress fence until VAD closes the utterance. Each
    connection owns exactly one utterance, so provider arrival order is irrelevant.
    All positions count 48kHz samples on the same delayed source clock as video.
    """
    def __init__(self,max_rate=1.,base_rate=1.,delay_ms=SOURCE_VIDEO_DELAY_MS):
        if type(delay_ms) is not int or not 1000<=delay_ms<=8000:raise ValueError("Invalid source delay")
        self.delay=RATE*delay_ms//1000
        if not 1<=base_rate<=max_rate<=2.5:raise ValueError('Invalid speech rate limits')
        if max_rate>1:
            from .speech_rate import library
            library()
        self.max_rate=float(max_rate);self.base_rate=float(base_rate);self.completed=OrderedDict()
        self.slots = OrderedDict()
        self.counts = Counter()
        self.events = []
        self.on_audio = None
        self.clock=None
        self.lookahead_samples=0
        self.source_end=None

    def limit_source(self,sample):
        self.source_end=int(sample)
        for slot in self.slots.values():slot.end=max(slot.start,min(slot.end,self.source_end+self.delay))

    def extend_latest(self,source_end):
        if self.slots:
            key=next(reversed(self.slots))
            self.progress(key,source_end)

    def open(self, key, source_start):
        if key in self.slots:raise ValueError('Duplicate source slot')
        start = int(source_start) + self.delay
        for slot in self.slots.values():
            if slot.start < start:
                slot.end = min(slot.end, start)
                slot.hard_end=start if slot.hard_end is None else min(slot.hard_end,start)
        self.slots[key] = Slot(start, start)
        self.counts['utterances'] += 1
        if len(self.slots) > 32:
            old_key,old_slot=self.slots.popitem(last=False)
            self.remember(old_key,old_slot)
            self.counts['slot_overflow_drops']+=1

    def drop(self,key,reason):
        slot=self.slots.get(key)
        if slot is not None:
            slot.dropped=True;slot.pcm.clear()
            if slot.rate:slot.rate.close();slot.rate=None
            self.counts[reason+'_utterances_dropped']+=1

    def progress(self, key, source_end, final=False):
        slot = self.slots.get(key)
        if slot is None:return
        following = [s.start for s in self.slots.values() if s.start > slot.start]
        if self.source_end is not None:following.append(self.source_end+self.delay)
        slot.end = max(slot.start, min([int(source_end)+self.delay] + following))
        slot.finished |= bool(final)

    def audio(self, key, pcm,last=False):
        if self.on_audio and pcm:self.on_audio(pcm)
        slot = self.slots.get(key)
        count=len(pcm)//2
        voice=0;blocks=[]
        for pos in range(0,len(pcm),960):
            data=pcm[pos:pos+960]
            block=np.frombuffer(data,'<i2').astype('f4')
            rms=float(np.sqrt(np.mean(block*block))) if len(block) else 0
            if rms>160:voice+=len(block)
            blocks.append((data,len(block),rms))
        if slot is not None:
            slot.received+=count;slot.received_voice+=voice
            if voice>=480 and self.clock:slot.last_voiced_arrival=self.clock()*1000/RATE
            if pcm:slot.provider_finished=False
            slot.provider_finished|=bool(last)
        elif key in self.completed:
            self.completed[key]['received_pcm_ms']+=count*1000/RATE
            self.completed[key]['received_voice_ms']+=voice*1000/RATE
            if voice>=480 and self.clock:
                row=self.completed[key];row['last_voiced_arrival_ms']=self.clock()*1000/RATE
                row['last_voiced_delivery_after_commit_ms']=row['last_voiced_arrival_ms']-row['commit_deadline_ms']
        if slot is None or slot.dropped:
            self.counts['late_samples_dropped'] += len(pcm)//2
            return
        if len(pcm)%2:raise ValueError('Whole PCM16 samples required')
        if self.max_rate>1:
            kept=[]
            for data,size,rms in blocks:
                if rms<32:
                    count=min(size,max(0,RATE//5-slot.quiet_run))
                    slot.quiet_run+=size;slot.quiet_removed+=size-count
                    kept.append(data[:count*2])
                else:
                    slot.quiet_run=0;kept.append(data)
            pcm=b''.join(kept)
        if slot.first_audio_sample is None and self.clock:slot.first_audio_sample=self.clock()
        # A provider burst cannot build an unbounded backlog within a long utterance.
        if len(slot.pcm)+len(pcm)>(self.delay+RATE)*2:
            self.drop(key,'backlog')
            return
        available = max(0, (self.delay+RATE)*2-len(slot.pcm))
        slot.pcm.extend(pcm[:available])
        self.counts['overflow_samples_dropped'] += max(0,len(pcm)-available)//2

    def fitted_read(self,slot,wanted,position):
        """Fit only uncommitted speech. Neither ledger reader can see rewrites."""
        from .speech_rate import SpeechRate
        result=bytearray()
        for _ in range(32):
            if slot.rate:
                result.extend(slot.rate.read(wanted-len(result)//2))
                if len(result)//2>=wanted:break
                if slot.rate.finished:
                    slot.rate.close();slot.rate=None
            if not slot.pcm:
                if slot.rate and slot.provider_finished and not slot.rate.finished:
                    slot.rate.process(np.zeros(0,'f4'),final=True)
                    continue
                break
            # A shallow first chunk must play at the fixed onset, rather than
            # wait for the time stretcher's analysis window to fill.
            if slot.rate is None and len(slot.pcm)//2<8192:
                count=min(wanted-len(result)//2,len(slot.pcm)//2)
                result.extend(slot.pcm[:count*2]);del slot.pcm[:count*2]
                break
            deadline=slot.hard_end
            if self.source_end is not None:deadline=min(deadline,self.source_end+self.delay) if deadline is not None else self.source_end+self.delay
            required=1.
            # A rolling source-progress fence is not a final duration target.
            # Avoid bogus huge ratios in the last sub-100ms of a slot.
            reserve=min(RATE//5,max(0,(deadline-slot.start)//4)) if deadline is not None else 0
            remaining=(deadline-reserve-position-len(result)//2) if deadline is not None else 0
            if remaining>=RATE//10:
                required=(len(slot.pcm)//2)/remaining
                slot.max_required_rate=max(slot.max_required_rate,required)
            speed=min(self.max_rate,max(self.base_rate,required))
            slot.max_applied_rate=max(slot.max_applied_rate,speed)
            if slot.rate is None:slot.rate=SpeechRate(speed)
            else:slot.rate.set_speed(speed)
            take=min(1024,len(slot.pcm)//2)
            samples=np.frombuffer(bytes(slot.pcm[:take*2]),'<i2').astype('f4')/32768
            del slot.pcm[:take*2];slot.rate_input+=take
            slot.rate.process(samples,final=slot.provider_finished and not slot.pcm)
        if slot.rate and len(result)//2<wanted:result.extend(slot.rate.read(wanted-len(result)//2))
        return bytes(result)

    def remember(self,key,slot):
        reserve=min(RATE//5,max(0,(slot.end-slot.start)//4)) if self.max_rate>1 else 0
        deadline=(slot.end-reserve-self.lookahead_samples)*1000/RATE
        self.completed[key]=dict(source_start_ms=(slot.start-self.delay)*1000/RATE,
            source_duration_ms=(slot.end-slot.start)*1000/RATE,
            received_pcm_ms=slot.received*1000/RATE,received_voice_ms=slot.received_voice*1000/RATE,
            played_ms=slot.cursor*1000/RATE,max_required_rate=slot.max_required_rate,
            max_applied_rate=slot.max_applied_rate,rate_input_ms=slot.rate_input*1000/RATE,
            queued_quiet_removed_ms=slot.quiet_removed*1000/RATE,
            commit_deadline_ms=deadline,last_voiced_arrival_ms=slot.last_voiced_arrival,
            last_voiced_delivery_after_commit_ms=slot.last_voiced_arrival-deadline if slot.last_voiced_arrival is not None else None)
        if len(self.completed)>64:self.completed.popitem(last=False)
        if slot.rate:slot.rate.close();slot.rate=None

    def commit(self, start, until):
        if until < start:raise ValueError('Clock moved backwards')
        output = np.zeros(until-start, '<i2')
        for key, slot in list(self.slots.items()):
            if slot.end <= start and slot.finished:
                self.counts['tail_samples_dropped'] += len(slot.pcm)//2+(len(slot.rate.pending)//2 if slot.rate else 0)
                self.remember(key,slot)
                self.slots.pop(key)
                continue
            end=slot.end
            if self.max_rate>1:
                hard=slot.hard_end
                if self.source_end is not None:hard=min(hard,self.source_end+self.delay) if hard is not None else self.source_end+self.delay
                reserve=min(RATE//5,max(0,(hard-slot.start)//4)) if hard is not None else 0
                if hard is not None and end>=hard:end=max(slot.start,hard-reserve)
            if until <= slot.start or start >= end:continue
            lo, hi = max(start,slot.start), min(until,end)
            if hi<=lo:continue
            if not slot.admitted and not slot.dropped:
                if start > slot.start or not slot.pcm:
                    slot.dropped = True
                    self.counts['missed_start_utterances'] += 1
                    slot.pcm.clear()
                else:
                    slot.admitted = True
                    self.counts['admitted_utterances'] += 1
                    self.events.append(dict(source_start_ms=(slot.start-self.delay)*1000/RATE,
                        playout_start_ms=slot.start*1000/RATE,
                        first_audio_margin_ms=(slot.start-self.lookahead_samples-slot.first_audio_sample)*1000/RATE if slot.first_audio_sample is not None else None))
                    self.events = self.events[-64:]
            if slot.dropped:continue
            if self.max_rate>1:
                cpu_started=time.thread_time_ns()
                raw=self.fitted_read(slot,hi-lo,lo)
                self.counts['speech_fit_cpu_ns']+=time.thread_time_ns()-cpu_started
                count=len(raw)//2
            else:
                count=min(hi-lo,len(slot.pcm)//2)
                raw=bytes(slot.pcm[:count*2]);del slot.pcm[:count*2]
            if count:
                samples = np.frombuffer(raw,'<i2').astype('f4')
                positions = np.arange(lo,lo+count)
                gain = np.minimum(1., np.maximum(0,positions-slot.start)/FADE)
                # Fade only at a known final boundary; rolling progress is not a cut.
                if slot.finished:
                    gain = np.minimum(gain,np.clip((end-1-positions)/FADE,0,1))
                output[lo-start:lo-start+count] = np.rint(samples*gain).astype('<i2')
                slot.cursor += count
                self.counts['played_samples'] += count
            if count < hi-lo:self.counts['in_slot_silence_samples'] += hi-lo-count
        return output.tobytes()

    def evidence(self):
        return dict(policy='source_slots',delay_ms=self.delay*1000//RATE,provider_budget_ms=(self.delay-self.lookahead_samples)*1000/RATE,counts=dict(self.counts),
            starts=list(self.events),source_window_end_ms=self.source_end*1000/RATE if self.source_end is not None else None,pending_utterances=len(self.slots),
            speech_rate=dict(base=self.base_rate,maximum=self.max_rate,deadline_reserve_ms=200 if self.max_rate>1 else 0,utterances=[dict(row,
                received_duration_ratio=row['received_pcm_ms']/max(1,row['source_duration_ms']),
                voiced_duration_ratio=row['received_voice_ms']/max(1,row['source_duration_ms'])) for row in self.completed.values()]))

    def close(self):
        for slot in self.slots.values():
            if slot.rate:slot.rate.close();slot.rate=None


class MediaClock:
    """Map the subscriber SDK's common render clock to the session clock once.

    No per-frame arrival retiming: burst delivery cannot speed up/slow down video.
    Missing SDK timestamps explicitly fall back to receipt time.
    """
    def __init__(self):
        self.offset = None
        self.fallbacks = 0
        self.resets=0;self.outliers=0;self.arrival_deltas={}

    def sample(self, capture_ms, now_sample, kind=0):
        if capture_ms is None or capture_ms <= 0:
            self.fallbacks += 1
            return int(now_sample)
        value = int(capture_ms)*48
        if self.offset is None:self.offset = int(now_sample)-value
        mapped=value+self.offset
        if mapped>now_sample+RATE//4 or mapped<now_sample-RATE:
            self.outliers+=1
            if self.outliers>=3:
                self.offset=int(now_sample)-value
                mapped=int(now_sample);self.resets+=1;self.outliers=0
            else:
                mapped=int(now_sample);self.fallbacks+=1
        else:self.outliers=0
        self.arrival_deltas.setdefault(kind,deque(maxlen=120)).append((now_sample-mapped)*1000/RATE)
        return mapped

    def evidence(self):
        return dict(fallbacks=self.fallbacks,resets=self.resets,
            receipt_minus_source_median_ms={str(k):float(np.median(v)) for k,v in self.arrival_deltas.items()})


def validate_source_window(value,source_kind):
    if value is None:return None
    if source_kind!='channel' or not isinstance(value,dict) or set(value)!={'lead_ms','duration_ms'}:
        raise ValueError('Invalid finite source window')
    lead,duration=value['lead_ms'],value['duration_ms']
    if type(lead) is not int or type(duration) is not int or not 0<=lead<=10000 or not 0<duration<=40000:
        raise ValueError('Invalid finite source window')
    return (lead,duration)
