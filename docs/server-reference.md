# Live server reference clip

The main studio offers **Ben reference clip · server generation** when its fixed
private fixture is prepared. The [reference link](https://sa-dev.agora.io/live-dub/?source=reference)
preselects it without starting media. Select Palabra Delta2 and French, Spanish or
German, then press Start. No camera or microphone permission is requested.

The original pane starts the local, silent MP4 immediately and loops while the server
warms up. It is labelled as a local preview. A small fullscreen control at the bottom-right of the dubbed pane expands the full
picture without cropping; click it again or press Esc to return. Fullscreen does not
start media or change its timing. The dubbed pane receives newly translated,
server-generated video and audio through Agora; it does not play a saved dub.
The [approved recordings](https://sa-dev.agora.io/live-dub/review/ben2-palabra-selected-20261220/)
remain unchanged for comparison. Browser rendering R&D is currently parked.

## Source and timing

An independent spawned worker publishes no-B-frame H.264 and 48kHz mono PCM into
a fresh private Agora input channel. The normal subscriber, source-slot ledger,
translation provider, A2C and server GPU compositor produce the output channel.
The complete camera scene remains visible; the internal face-processing region
changes tracking detail, not displayed framing. Reference mode retains the configured landmark
delegate and GPU renderer. Reference tracking uses at most the first twelve
source frames at full cadence after Start/Clear scene, then full observations at
about 10Hz with independently verified current-frame recovery. It does not track
every warm-up frame while waiting for delayed rendered calibration.

The source has three seconds of silent calibration lead, then loops the complete
20.884-second clip within the three-minute session limit, including startup. The
original preview continues during startup. Its playback position is sent when the
server publisher starts; the server enters that phase on the preceding video IDR
during warm-up, and sends source audio from that phase after warm-up. The preview
uses the acknowledged epoch/offset for bounded drift correction. This is approximate
preview alignment, not a measured output lip-sync guarantee.

Reference mode uses eight seconds of source delay and two seconds of render headroom.
Source video and translated slots share that fixed delay. It does not change camera
or channel defaults and cannot guarantee complete translated speech. First dubbed
playback also waits for per-session model/RTC startup; first translated speech adds
the source calibration lead. A roughly twenty-second cold start is consistent with
these stages, but the running source/output delay is eight seconds. Cross-session
model prewarming is not implemented. The optional
API setting `reference_loop: false` retains finite EOF commitment; the studio loops
and omits a finite source window. The worker has a bounded lifetime in either mode.

Change a Palabra target while running. Its new connection is prepared during the
current source phrase, then handover uses a natural source pause. Earlier utterances
retain their own provider streams and original audio slots, so playback does not
need to drain before preparing/admitting the next target. No loop boundary is used.
If preparation misses a whole source phrase, that input is counted as skipped rather
than resumed in the middle of a word. The selected target still reaches the output
through the fixed eight-second delay. Neither video nor calibration restarts. Gemini
retains its starting target. Stop closes the source publisher and session.
Clear scene explicitly recollects calibration without restarting translation.

The source worker uses spawn/IPC rather than command-line credentials. Its native
private files retain 0600 permissions. The API accepts no arbitrary input file,
channel, token or path for reference mode.

## Appearance lab

**Baseline** preserves the established renderer and freezes material after calibration.
**Progressive skin experiment** is an explicit reference-only Start option. It uses
source-timed quiet/neutral full observations to refine bounded exterior skin; lip core,
teeth, cavity and geometry remain protected. There is no established perceptual gain.
See [progressive appearance](progressive-appearance.md) for its guards.

Appearance history contains actual neutral canonical rendered material previews,
keyed by identity and applied revision: initial calibration, then accepted skin
updates if any. It is not a source-thumbnail bank or a score. Zero updates is a valid
result. Up to 24 JPEGs are kept per session behind authenticated routes; the page
retains up to 48 loaded thumbnails across runs until Clear history/reload. Clear
history affects the display only. Clear scene creates a new identity.

The Techniques tab separates implemented skin refinement from future photographed
mouth banks and interior reconstruction. Gaussian splats remain parked. Replaying
the same clip supplies repeated evidence, not new detail or proof of improvement.

## Preparation and verification

Run `scripts/prepare_media_trial.py --source <operator-video> --encoded-source --lead 3`
inside `mouth-live.slice`. Fixed `.run/ben2-fixture/{audio.pcm,padded.h264,preview.mp4}`
remain outside Git. The preview is the normalized original. `/api/config` reports
`reference_available`; missing installations disable the option. Authenticated,
same-origin `POST /api/session/{id}/reference` starts the publisher after the output
viewer joins, accepting only an optional bounded `preview_position_ms`.

Assess both visible panes, original looping, received generated frames, replacement
counts, original-return runs, clock resets, provider drops and repeat Start/Stop.
Transport FPS alone is not a quality pass. Inspect mouth and boundary pixels and
compare fixed source times. All native/Chrome workers share the host's two-core
slice; a headless local viewer competes with server work. Run browser/native trials
sequentially and disclose those conditions.

## Earlier finite-source measurement

An isolated encoded-source/native-receiver French Palabra check at eight-second delay
received 987 frames, with 977 fresh replacements in 980 post-calibration frames
(99.69%), no media error and seven admitted source utterances. About 68ms of tail
samples were discarded. This predates looping and is a transport/counter check,
not independent STT, complete speech or proof of equal subjective quality to the
approved recordings. Lower-delay failures remain private.

## Looping reference verification

The isolated native French Palabra loop test received 1,022 video frames and
1,975,200 audio samples. It reported 998 fresh replacements in 998 post-calibration
frames, one source-audio clock anchor and no media error. Median render time was
28.6ms. This GPU-tracker trial verifies one bounded loop run and generated-frame ownership on this host;
it does not establish translation completeness, lip-sync accuracy or a progressive
appearance gain. A headless Chrome viewer in the same two-core slice substantially
reduced coverage, so its successful controls/preview checks are not a capacity result.

Shutdown explicitly releases queued source frames, decoded observations, pending
composites/mattes, model marks, input audio and retained PCM after media readers
stop. Closed reports keep counters and reader hashes. This prevents the next run
from retaining the previous media heap under the shared memory limit. Before the next model/renderer loads, the controller drops the closed session,
collects its task cycles and returns unused glibc heap pages where supported.
Reference mode retains its configured delegate and ordinary tracking guard.

The selected cleanup path completed consecutive native baseline/progressive runs
without a session error. Baseline received 868 frames, switched French to Spanish
and reported 92.94% post-calibration fresh replacements (100% in its final window).
The following short progressive run received 337 frames with 100% post-calibration
fresh replacements. Each supplied its actual initial material preview; neither
established an accepted skin update or perceptual gain. These are bounded shared-host
trials, not a guarantee of continuous replacement or complete translated speech.

The authenticated browser check also completed two consecutive sessions: immediate
original preview, original wrap, actual RTC video in the dubbed pane, loaded material
JPEGs and a French-to-Spanish change. Its same-host Chrome workload had very low
fresh-replacement coverage, so this is a controls/lifecycle check only. The history's
calibration count comes from the current identity's renderer state, independently
of a transient original-only published frame.
