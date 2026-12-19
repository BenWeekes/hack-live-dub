"""Bounded immutable production PCM with independent publisher/model readers."""
from collections import deque
from dataclasses import dataclass, field
import hashlib

RATE = 48000


@dataclass
class Reader:
    sample: int = 0
    digest: object = field(default_factory=hashlib.sha256)
    checkpoints: dict = field(default_factory=dict)


class PcmLedger:
    """One writer, PCM16 mono, explicit silence; all indices count 48 kHz samples.

    Readers can have different packet sizes. Retain bytes until every reader has
    consumed them; compare cumulative hashes at equal positions or a final drain.
    Thread ownership belongs to the session's event loop.
    """
    def __init__(self, readers=('publisher', 'model'), max_seconds=8):
        if not readers or len(set(readers)) != len(readers):
            raise ValueError('Unique reader names required')
        self.readers = {name: Reader() for name in readers}
        self.limit = int(max_seconds*RATE)
        self.tail = 0
        self.parts = deque()
        self.verified_sample = 0
        self.verified_sha256 = hashlib.sha256().hexdigest()

    def append(self, pcm, start=None):
        pcm = bytes(pcm)
        if len(pcm) % 2:
            raise ValueError('PCM16 requires whole samples')
        start = self.tail if start is None else int(start)
        if start < self.tail:
            raise ValueError('Committed PCM cannot be overwritten')
        end = start+len(pcm)//2
        if end-min(r.sample for r in self.readers.values()) > self.limit:
            raise ValueError('PCM ledger retention limit exceeded')
        if start > self.tail:
            self.parts.append((self.tail, bytes((start-self.tail)*2)))
        if pcm:
            self.parts.append((start, pcm))
        self.tail = end
        return start

    def silence_until(self, sample):
        if sample > self.tail:
            self.append(b'', sample)

    def read(self, name, count):
        if count < 0:
            raise ValueError('Negative read')
        reader = self.readers[name]
        start, end = reader.sample, reader.sample+count
        if end > self.tail:
            raise ValueError('Cannot read uncommitted PCM')
        data = bytearray(count*2)
        for offset, pcm in self.parts:
            if offset >= end:
                break
            lo, hi = max(start, offset), min(end, offset+len(pcm)//2)
            if hi > lo:
                data[(lo-start)*2:(hi-start)*2] = pcm[(lo-offset)*2:(hi-offset)*2]
        result = bytes(data)
        # Common 10 ms checkpoints allow different reader packet sizes without
        # declaring unread or unpublished tails verified.
        position = start
        while position < end:
            boundary = min(end, (position//480+1)*480)
            reader.digest.update(result[(position-start)*2:(boundary-start)*2])
            position = boundary
            if position % 480 == 0:
                reader.checkpoints[position] = reader.digest.hexdigest()
        reader.sample = end
        common = set.intersection(*(set(r.checkpoints) for r in self.readers.values()))
        for checkpoint in sorted(common):
            values = {r.checkpoints[checkpoint] for r in self.readers.values()}
            if len(values) != 1:
                raise AssertionError('PCM reader hash mismatch')
            self.verified_sample, self.verified_sha256 = checkpoint, values.pop()
            for r in self.readers.values():
                del r.checkpoints[checkpoint]
        oldest = min(r.sample for r in self.readers.values())
        while self.parts and self.parts[0][0]+len(self.parts[0][1])//2 <= oldest:
            self.parts.popleft()
        return result

    def evidence(self):
        readers = {name: {'samples': r.sample, 'sha256': r.digest.hexdigest()}
                   for name, r in self.readers.items()}
        equal_positions = len({r.sample for r in self.readers.values()}) == 1
        identical = equal_positions and len({r.digest.hexdigest() for r in self.readers.values()}) == 1
        return {'rate': RATE, 'committed_samples': self.tail, 'readers': readers,
                'verified_identical_through_sample': self.verified_sample,
                'verified_sha256': self.verified_sha256,
                'equal_positions': equal_positions, 'identical_pcm': identical}
