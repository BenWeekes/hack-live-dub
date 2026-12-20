"""Source-clock speech slots. Late audio never moves a later utterance."""
from collections import Counter, OrderedDict, deque
from dataclasses import dataclass, field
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


class SourceSlots:
    """One event-loop owner; staged PCM becomes immutable only at commit().

    End is a rolling source-progress fence until VAD closes the utterance. Each
    connection owns exactly one utterance, so provider arrival order is irrelevant.
    All positions count 48kHz samples on the same delayed source clock as video.
    """
    def __init__(self):
        self.slots = OrderedDict()
        self.counts = Counter()
        self.events = []
        self.on_audio = None
        self.clock=None
        self.lookahead_samples=0
        self.source_end=None

    def limit_source(self,sample):
        self.source_end=int(sample)
        for slot in self.slots.values():slot.end=max(slot.start,min(slot.end,self.source_end+DELAY))

    def extend_latest(self,source_end):
        if self.slots:
            key=next(reversed(self.slots))
            self.progress(key,source_end)

    def open(self, key, source_start):
        if key in self.slots:raise ValueError('Duplicate source slot')
        start = int(source_start) + DELAY
        for slot in self.slots.values():
            if slot.start < start:slot.end = min(slot.end, start)
        self.slots[key] = Slot(start, start)
        self.counts['utterances'] += 1
        if len(self.slots) > 32:
            self.slots.popitem(last=False)
            self.counts['slot_overflow_drops']+=1

    def drop(self,key,reason):
        slot=self.slots.get(key)
        if slot is not None:
            slot.dropped=True;slot.pcm.clear()
            self.counts[reason+'_utterances_dropped']+=1

    def progress(self, key, source_end, final=False):
        slot = self.slots.get(key)
        if slot is None:return
        following = [s.start for s in self.slots.values() if s.start > slot.start]
        if self.source_end is not None:following.append(self.source_end+DELAY)
        slot.end = max(slot.start, min([int(source_end)+DELAY] + following))
        slot.finished |= bool(final)

    def audio(self, key, pcm):
        if self.on_audio and pcm:self.on_audio(pcm)
        slot = self.slots.get(key)
        if slot is None or slot.dropped:
            self.counts['late_samples_dropped'] += len(pcm)//2
            return
        if len(pcm)%2:raise ValueError('Whole PCM16 samples required')
        if slot.first_audio_sample is None and self.clock:slot.first_audio_sample=self.clock()
        # A provider burst cannot build an unbounded backlog within a long utterance.
        if len(slot.pcm)+len(pcm)>(DELAY+RATE)*2:
            self.drop(key,'backlog')
            return
        available = max(0, (DELAY+RATE)*2-len(slot.pcm))
        slot.pcm.extend(pcm[:available])
        self.counts['overflow_samples_dropped'] += max(0,len(pcm)-available)//2

    def commit(self, start, until):
        if until < start:raise ValueError('Clock moved backwards')
        output = np.zeros(until-start, '<i2')
        for key, slot in list(self.slots.items()):
            if slot.end <= start and slot.finished:
                self.counts['tail_samples_dropped'] += len(slot.pcm)//2
                self.slots.pop(key)
                continue
            if until <= slot.start or start >= slot.end:continue
            lo, hi = max(start,slot.start), min(until,slot.end)
            if hi<=lo:continue
            if not slot.admitted and not slot.dropped:
                if start > slot.start or not slot.pcm:
                    slot.dropped = True
                    self.counts['missed_start_utterances'] += 1
                    slot.pcm.clear()
                else:
                    slot.admitted = True
                    self.counts['admitted_utterances'] += 1
                    self.events.append(dict(source_start_ms=(slot.start-DELAY)*1000/RATE,
                        playout_start_ms=slot.start*1000/RATE,
                        first_audio_margin_ms=(slot.start-self.lookahead_samples-slot.first_audio_sample)*1000/RATE if slot.first_audio_sample is not None else None))
                    self.events = self.events[-64:]
            if slot.dropped:continue
            count = min(hi-lo, len(slot.pcm)//2)
            if count:
                samples = np.frombuffer(bytes(slot.pcm[:count*2]),'<i2').astype('f4')
                positions = np.arange(lo,lo+count)
                gain = np.minimum(1., np.maximum(0,positions-slot.start)/FADE)
                # Fade only at a known final boundary; rolling progress is not a cut.
                if slot.finished:
                    gain = np.minimum(gain,np.clip((slot.end-1-positions)/FADE,0,1))
                output[lo-start:lo-start+count] = np.rint(samples*gain).astype('<i2')
                del slot.pcm[:count*2]
                slot.cursor += count
                self.counts['played_samples'] += count
            if count < hi-lo:self.counts['in_slot_silence_samples'] += hi-lo-count
        return output.tobytes()

    def evidence(self):
        return dict(policy='source_slots',delay_ms=SOURCE_VIDEO_DELAY_MS,provider_budget_ms=SOURCE_VIDEO_DELAY_MS-self.lookahead_samples*1000/RATE,counts=dict(self.counts),
            starts=list(self.events),source_window_end_ms=self.source_end*1000/RATE if self.source_end is not None else None,pending_utterances=len(self.slots))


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
