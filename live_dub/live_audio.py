"""Chunk-fed A2C for the opt-in browser experiment (docs/product-lab.md).

This uses the existing mel frontend/model. Mark times are relative to the first supplied
sample; the RTC runtime maps them to the final PCM ledger's epoch.
"""
import numpy as np
import soxr

from .a2c52 import A2CModel, MelStream, SR, FPS


class LiveAudio:
    def __init__(self, model_path, sample_rate):
        self.model = A2CModel(model_path)
        self.sample_rate = sample_rate
        self.reset()

    def reset(self):
        self.model.reset()
        self.mel = MelStream()
        self.next_mark = 0
        self.resampler = (soxr.ResampleStream(self.sample_rate, SR, 1, dtype='float32', quality='HQ')
                          if self.sample_rate != SR else None)

    def push(self, samples, final=False):
        samples = np.asarray(samples, np.float32)
        if self.resampler is not None:
            samples = self.resampler.resample_chunk(samples, last=final)
        out = []
        for window in self.mel.push(samples):
            out.append({'t_ms': self.next_mark * 1000 / FPS,
                        'weights': self.model.step(window).tolist()})
            self.next_mark += 1
        return out
