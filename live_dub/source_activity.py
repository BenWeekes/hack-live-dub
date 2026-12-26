"""Bounded source-audio silence evidence, queried in the source sample clock."""
from collections import deque
import numpy as np


class SourceQuietTimeline:
    def __init__(self,rate=48000,history_seconds=15):
        self.rate=rate;self.history=round(rate*history_seconds);self.blocks=deque(maxlen=4096)
        self.video={}
    def clear(self):
        self.blocks.clear();self.video.clear()
    def note_video(self,frame_id,trusted):
        self.video[frame_id]=bool(trusted)
        while len(self.video)>512:self.video.pop(next(iter(self.video)))
    def video_quiet(self,frame_id,sample):
        return self.quiet(sample) if self.video.get(frame_id,False) else None
    def add(self,start,pcm,*,known=True):
        samples=np.frombuffer(pcm,'<i2');start=int(start)
        if not len(samples):return
        if self.blocks and start<self.blocks[-1][1]:return
        # Preserve actual packet boundaries; do not bridge an audio gap with silence.
        chunk=self.rate//100
        for i in range(0,len(samples),chunk):
            x=samples[i:i+chunk].astype('f4')
            self.blocks.append((start+i,start+i+len(x),bool(np.sqrt(np.mean(x*x))<160) if known else None))
        cutoff=start+len(samples)-self.history
        while self.blocks and self.blocks[0][1]<cutoff:self.blocks.popleft()
    def quiet(self,sample,window_ms=250):
        end=int(sample);begin=end-round(window_ms*self.rate/1000)
        cursor=begin
        for start,stop,quiet in self.blocks:
            if stop<=cursor:continue
            if start>cursor:return None
            if quiet is None:return None
            if not quiet:return False
            cursor=max(cursor,stop)
            if cursor>=end:return True
        return None
