# Live server reference clip

The main studio offers **Ben reference clip · server generation** when its fixed
private source fixture is prepared. The [reference link](https://sa-dev.agora.io/live-dub/?source=reference)
preselects it without starting media. Select Palabra Delta2 and French, Spanish or
German, then press Start. No camera or microphone permission is requested.

This is new cloud translation, local server A2C and server GPU compositing over real
Agora media. It is separate from the browser test's cached articulation/audio replay
and from the [approved recordings](https://sa-dev.agora.io/live-dub/review/ben2-palabra-selected-20261220/).
Those recordings remain unchanged and are the appearance comparison, not the studio's
source or generated output.

## Source and timing

An independent spawned worker publishes the prepared no-B-frame H.264 source and
48kHz mono PCM into a fresh private Agora input channel. The normal native subscriber,
provider, source-slot ledger, model, renderer and output publisher handle it. The
browser subscribes to the original and generated channels. Only the full scene is
shown; the configured internal face-processing region remains active.

The source has ten seconds of silent, still calibration lead, then the complete
20.884-second input, and a silent last-frame tail. Reference mode uses an eight-second
source delay and two seconds of rendering headroom; the tail includes two extra seconds
past that delay. Source onset, translated slots and video timestamps keep the same
clock. The finite source window limits speech commitment at the known EOF. This
longer buffer is specific to reference mode and does not change camera/channel defaults.
It is not a provider-latency or complete-translation guarantee.

Each Start creates one replay; choose the next language and start again after it ends.
Clear scene retains translation but recollects calibration, so it is best used before
speech. Stop, reset, cancellation, disconnect, startup failure and the session lifetime
own both the source worker and its native publisher. The parent uses spawn/IPC rather
than command-line credentials; native private files retain the existing 0600 policy.
No path, file, channel, credentials or alternate source can be supplied to this mode.

## Preparation and verification

Run the existing `scripts/prepare_media_trial.py --source <operator-video> --encoded-source --lead 10`
inside `mouth-live.slice`. The fixed `.run/ben2-fixture/audio.pcm` and
`padded-lead10.h264` must agree in duration and remain outside Git. `/api/config`
reports `reference_available`; unavailable installations keep the source option disabled.
The authenticated same-origin `POST /api/session/{id}/reference` starts it only after
the viewer has joined. Start alone creates no reference playback.

Use replacement counts, original-return runs, missed deadlines, source-clock resets,
provider output and received frames to assess a test. A successful RTC connection or
30 received FPS is not a quality pass. Preserve approved recordings, inspect actual
mouth/boundary pixels and compare fixed source times. On the shared two-core host,
a headless Chrome client competes with the server; run browser and native trials
sequentially and disclose the client/resource conditions.

## Measured reference run

The isolated encoded-source/native-receiver French Palabra check at eight-second delay
received 987 video frames and achieved 977 fresh replacements in 980 frames after
calibration (99.69%), with no media error. All seven source utterances were admitted;
about 68ms of tail samples were discarded. This is a received-output/counter check,
not independent STT, a complete-speech guarantee or proof of equal subjective quality
to the approved six-second recordings. The lower-delay trials had substantially worse
coverage and remain private failures rather than selected quality results.
