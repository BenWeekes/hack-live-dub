"""A2C.5.2 from audio: the client's mel front end and its autoregressive model, mark by mark.

The model is the client's (`Speech.A2VExtraOptions.modelPath`, an ORT file): one 64 x 60 mel
window and the previous output in, 11 blendshapes out, run closed loop from zeros at stream
start (a2c4-training CLIENT_INTEGRATION.md 2, 4). The mel front end is a streaming port of
a2c4-training `audio_preprocess.MelSpectrogramExtractor`, itself the port of the client's
MelSpecCore.js, with the A2C.5.2 geometry stored beside the deployed model (its mel cache
config). Fed the whole signal it gives exactly what `extract()` gives; fed in chunks, the same.

Timing (a2c4-training MEL_SPEC_ANALYSIS.md): mark i belongs to audio time 40 i ms. Its window
needs STFT frame 4 i + 12, i.e. the audio up to 40 i ms + `LOOKAHEAD_MS` (~136 ms), so a live
mark can only exist that long after its time."""
import hashlib
import math
from pathlib import Path

import numpy as np

# A2C.5.2 mel geometry (the deployed mega model's mel cache config: 64 mels, 60 columns, hop
# 160 = 10 ms, window 512 = 32 ms, frame_index_offset 12 -> 480 ms history, 120 ms look-ahead)
SR = 16000
WINDOW, HOP = 512, 160
N_MELS, MEL_WINDOW = 64, 60
FRAME_INDEX_OFFSET = 12
INITIAL_PADDING = 256                 # MelSpecCore.js numPadding = windowSize / 2
FPS = 25
SPEC_HOP = (1.0 / FPS) / (HOP / SR)   # 4.0 STFT frames per mark
FMIN, FMAX = 55.0, 7600.0
REF_LEVEL_DB, MIN_LEVEL_DB, MAX_ABS = 20.0, -100.0, 4.0
PREEMPHASIS = 0.97
N_OUT = 11                            # lipsH0 ... lipsJawDown, the bsOrder of A2C.5


def _hz_to_mel(f):
    """Slaney mel scale (librosa's default, htk=False)."""
    f = np.asarray(f, np.float64)
    f_sp, min_log_hz = 200.0 / 3, 1000.0
    min_log_mel, logstep = min_log_hz / f_sp, math.log(6.4) / 27.0
    log_part = min_log_mel + np.log(np.maximum(f, 1e-10) / min_log_hz) / logstep
    return np.where(f >= min_log_hz, log_part, f / f_sp)


def _mel_to_hz(m):
    m = np.asarray(m, np.float64)
    f_sp, min_log_hz = 200.0 / 3, 1000.0
    min_log_mel, logstep = min_log_hz / f_sp, math.log(6.4) / 27.0
    return np.where(m >= min_log_mel, min_log_hz * np.exp(logstep * (m - min_log_mel)), f_sp * m)


def mel_filterbank(sr=SR, n_fft=WINDOW, n_mels=N_MELS, fmin=FMIN, fmax=FMAX):
    """librosa.filters.mel(sr, n_fft, n_mels, fmin, fmax) with its defaults (Slaney scale,
    Slaney area normalisation, float32), without librosa."""
    fftfreqs = np.linspace(0, sr / 2.0, 1 + n_fft // 2)
    mel_f = _mel_to_hz(np.linspace(_hz_to_mel(fmin), _hz_to_mel(fmax), n_mels + 2))
    fdiff = np.diff(mel_f)
    ramps = mel_f[:, None] - fftfreqs[None, :]
    w = np.zeros((n_mels, 1 + n_fft // 2), np.float32)
    for i in range(n_mels):
        lower = -ramps[i] / fdiff[i]
        upper = ramps[i + 2] / fdiff[i + 1]
        w[i] = np.maximum(0, np.minimum(lower, upper))
    enorm = 2.0 / (mel_f[2:n_mels + 2] - mel_f[:n_mels])
    w *= enorm[:, None]
    return w


class MelStream:
    """Audio in (16 kHz mono float32, any chunking), mel windows out, as
    MelSpectrogramExtractor.extract() makes them: INITIAL_PADDING zeros before the audio,
    pre-emphasis, STFT frame n = padded samples [n HOP, n HOP + WINDOW) once a sample past it
    exists, and mark i = columns floor((i - 12) 4) ... + 59, negative ones clamped to 0."""

    def __init__(self):
        self.basis = mel_filterbank()
        self.window = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(WINDOW) / WINDOW)  # periodic Hann
        self.amp_min = math.exp(MIN_LEVEL_DB / 20 * math.log(10))
        self.buf = np.zeros(0, np.float64)       # pre-emphasised samples not yet consumed
        self.prev = 0.0                          # last raw sample (pre-emphasis carries over)
        self.cols = []                           # mel columns kept
        self.removed = 0                         # columns dropped from the front of `cols`
        self.idx = 0                             # next mark
        self.padded = False

    def _column(self, frame):
        spec = np.abs(np.fft.rfft(self.window * frame))
        db = 20 * np.log10(np.maximum(self.amp_min, np.dot(self.basis, spec))) - REF_LEVEL_DB
        out = (2 * MAX_ABS) * ((db - MIN_LEVEL_DB) / -MIN_LEVEL_DB) - MAX_ABS
        return np.clip(out, -MAX_ABS, MAX_ABS)

    def _start(self, i):
        return int(math.floor(round((i - FRAME_INDEX_OFFSET) * SPEC_HOP * 1e9) / 1e9))

    def push(self, samples):
        """Feed audio; returns the mel windows ((N_MELS, MEL_WINDOW) float64) now complete."""
        x = np.asarray(samples, np.float32)
        if not self.padded:
            x = np.concatenate([np.zeros(INITIAL_PADDING, np.float32), x])
            self.padded = True
        if len(x) == 0:
            return []
        prev = np.concatenate([np.array([self.prev]), x[:-1].astype(np.float64)])
        self.prev = float(x[-1])
        self.buf = np.concatenate([self.buf, x.astype(np.float64) - PREEMPHASIS * prev])
        out = []
        while len(self.buf) > WINDOW:
            self.cols.append(self._column(self.buf[:WINDOW]))
            self.buf = self.buf[HOP:]
            start = self._start(self.idx)
            end = start + MEL_WINDOW
            if self.removed + len(self.cols) > end:      # one mark per STFT frame at most
                cols = [self.cols[max(0, start + c) - self.removed] for c in range(MEL_WINDOW)]
                out.append(np.stack(cols, axis=1))
                self.idx += 1
                keep = max(0, self._start(self.idx)) - self.removed   # never needed again
                if keep > 0:
                    del self.cols[:keep]
                    self.removed += keep
        return out


def samples_needed(i):
    """Audio samples (from the start of the audio) mark i needs: the STFT frame
    floor((i - 12) 4) + 60 must exist, which takes one sample past its window."""
    n = int(math.floor(round((i - FRAME_INDEX_OFFSET) * SPEC_HOP * 1e9) / 1e9)) + MEL_WINDOW
    return n * HOP + WINDOW + 1 - INITIAL_PADDING


LOOKAHEAD_MS = (samples_needed(0) / SR) * 1000.0      # audio past a mark's time it needs


class A2CModel:
    """The client's A2C.5.2 ORT model, closed loop: each call feeds the previous output back
    as `prev_blendshapes`, zeros at stream start."""

    def __init__(self, path):
        import onnxruntime as ort
        self.path = Path(path)
        so = ort.SessionOptions()
        so.intra_op_num_threads = 1                  # one small model, called once per mark
        so.inter_op_num_threads = 1
        # no spin-waiting after a call: it would take a core from the frame loop and ffmpeg
        so.add_session_config_entry('session.intra_op.allow_spinning', '0')
        so.add_session_config_entry('session.inter_op.allow_spinning', '0')
        with open(path, 'rb') as f:                  # the client's file has no extension, and
            head = f.read(8)                         # ORT picks the format by extension
        if head[4:8] == b'ORTM':
            so.add_session_config_entry('session.load_model_format', 'ORT')
        self.sess = ort.InferenceSession(str(path), so, providers=['CPUExecutionProvider'])
        ins = {i.name: i.shape for i in self.sess.get_inputs()}
        outs = self.sess.get_outputs()
        if (ins.get('mel_input') != [1, 1, N_MELS, MEL_WINDOW]
                or ins.get('prev_blendshapes') != [1, N_OUT] or outs[0].shape != [1, N_OUT]):
            raise SystemExit(f'{self.path.name} is not an A2C.5.2 model (expected mel_input '
                             f'[1, 1, {N_MELS}, {MEL_WINDOW}] and prev_blendshapes [1, {N_OUT}] '
                             f'in, [1, {N_OUT}] out; it has {ins} -> {outs[0].shape})')
        self.out_name = outs[0].name
        self.sha = hashlib.sha256(self.path.read_bytes()).hexdigest()
        self.reset()

    def reset(self):
        self.prev = np.zeros((1, N_OUT), np.float32)

    def step(self, mel):
        x = np.asarray(mel, np.float32)[None, None]
        y = self.sess.run([self.out_name], {'mel_input': x, 'prev_blendshapes': self.prev})[0]
        self.prev = y.astype(np.float32)
        return self.prev[0].copy()
