# Client-side pipeline diagnostic

Open [the authenticated browser test](https://sa-dev.agora.io/live-dub/browser-test.html)
in Chrome on the target device. Loading it starts no media, tracking, inference or
subscription. Press **Start local test**, then **Copy report** or **Download JSON**.
Reports stay in the tab until explicitly copied/downloaded; there is no upload endpoint.
The server only delivers page/runtime assets and the existing reference recording.
All visual computation in this diagnostic runs on the receiving device.

## What runs

| Stage | Execution and evidence |
| --- | --- |
| Source | Existing Ben clip, local file, camera, or selected live Agora publisher. Full source framing is preserved. Camera requests video only; Agora subscribes to video only. |
| Decode / cadence | Video frame callbacks record media-time intervals, wall-clock callback gaps and presentation skips separately. RAF fallback is declared in environment capabilities. This measures observed presentation, not decoder hardware time. |
| Tracking | MediaPipe Tasks Vision 0.10.21 in a classic worker, public Face Landmarker task, up to two faces. CPU or GPU delegate is selected explicitly. MediaPipe GPU is distinct from WebGPU. Full image is resized to at most 640 pixels wide with its aspect preserved. One transferable bitmap is in flight; busy frames are counted and skipped rather than queued. |
| Neutral capture | Eight stable, closed, frontal observations with adequate visible face size. Initial gates: mouth-width fraction ≥.035, lip-gap/width <.075, nose between .3 and .7 of eye span, maximum anchor movement ≤.012 of normalized image coordinates, chin above .94 image height. Samples are ≥100 ms apart in source time. The thumbnail uses the exact tracked bitmap. These heuristic gates need camera/pose validation; they are not fitted 3D identity or an atlas. |
| GPU rendering | Actual WebGPU external-video-texture full-frame pass. At most two submissions are in flight; busy frames are skipped and counted. CPU encoding/submission and sampled queue-completion latency are separate; neither is a hardware GPU timestamp. Missing API/adapter, validation failures and device loss are reported without hiding the original source. This does not execute a mesh or jaw warp. |
| A2C, optional | Local file selection for separately supplied A2C.5.2 weights and an audio/video file. Web Audio decodes/downmixes/resamples at most the first five seconds to 16 kHz. The worker computes the native-contract Hann/STFT/Slaney mel frontend and recurrent 11-coefficient inference with ONNX Runtime Web 1.22.0, single-thread WASM or requested WebGPU provider. No model is downloaded from this server. |

Rig fitting, personalized texture/UV/mask generation, generated-mouth compositing,
translated-audio scheduling and output RTC publication remain **not implemented** on
this page. It is a stage diagnostic, not a complete browser LiveDub demo. Source audio
is muted and not translated; the optional A2C test is independent of video playback.
The previously rendered review recordings and live server behavior are preserved.

## Appearance history tab

Select **Appearance history**, then Start. The original video remains visible across
tabs so switching panels does not hide the media element or stop its frame callbacks.
An admitted neutral calibration observation can seed the initial preview immediately,
subject to the same crop/skin-pixel checks as a later capture. This retains an image
already accepted by the frontal/size/motion/closure gates rather than discarding the
calibration window. It is a provisional preview while the eight-sample calibration is
incomplete, not a learned update or fitted rig. A rejected seed can be retried at the
next admitted calibration observation; these initial attempts are bounded by the eight
calibration admissions. A paused collection never seeds a reference.

Later learning still requires all eight calibration samples and 250 ms of visually
stable closed-mouth observations, without a tracking gap over 200 ms. Later texture
attempts are capped at two per source second after the existing frontal/size/motion
gates. If no calibration seed passes, the same full-calibration/dwell path can capture
an initial preview later.

The first admitted texture defines a fixed 128×128 lower-face comparison and eye-anchor
similarity mapping. Later source bitmaps are registered to that same reference; the
crop does not move during before/after viewing. Samples with missing crop coverage,
registration/expression error over .045 eye spans, dark/clipped skin, >8% mean lighting
change, detail below 85% of initial, or large local skin disagreement are rejected.
Those are heuristic diagnostics, not complete occlusion detection or naturalness scores.

Candidate updates touch only an eroded cheek/chin support mask. An enlarged lip-core
ellipse, all mouth-interior pixels and all unsupported pixels retain their initial
values. Exposure-normalized linear-colour averaging uses .12 weight, at most two byte
levels per attempt, ±12 byte levels and ±.035 linear from the initial reference (subject
to byte quantization). No changes are applied to geometry, articulation or the live
video pass. These are **exterior texture previews**, not an active personalized mouth
atlas. Source-audio quiet is not measured; a closed visual mouth is not proof of silence.
The native experiment's stricter audio/identity/activation gates still apply before any
real renderer integration.

The tab retains the initial image plus at most 23 later revisions, with source times,
mean/max pixel drift and rejection counts. **Follow latest** can be disabled by selecting
an older revision; **Show initial in selected view** gives a same-position toggle.
Uncheck **Collect texture candidates** to pause observation updates. Stop retains the
history for inspection; Start or explicit Clear calibration resets it. Images stay only
in bounded tab memory, never in localStorage, server storage or the copied JSON report.
The report includes metadata and update costs, never texture pixels.
It records the baseline's origin, calibration count/completion, collection state and
current stable-closure duration. The tab shows a closure progress indicator; Stop
reports an initial-only result or capture failure instead of an indefinite waiting
prompt. When only the initial texture exists, the candidate panel is replaced with an
explicit no-later-update message rather than a blank or duplicate candidate image.

The displayed native mouth-width estimate exposes low-detail source limits: enlarging
a 27-pixel mouth cannot recover missing anatomy. Averaging can reduce noise but can also
blur or learn residual expression; a sharpness proxy and pixel-change count do not prove
quality. The short speaking-heavy Ben fixture may produce no later candidates. Prefer
a longer close camera recording with natural neutral pauses and stable lighting for
evaluation. Teeth/tongue personalization and realistic interior shading remain separate
work, not inferred from exterior/closed-mouth samples.

## Lifetime, reports and privacy

Tests stop at 15/30/60 seconds of running time, media end, Stop, hidden tab or page exit.
Initialization has a separate 60-second bound. Model work has a 90-second bound and
cannot overlap a video test. Stop terminates workers, destroys GPU resources, cancels
callbacks, releases local camera tracks/object URLs and leaves Agora. Late camera or
join completions release their resources rather than restarting a stopped run.
Clear calibration is explicit; a missing face does not reset admitted samples.

Reports contain browser/API/GPU information, stage states, bounded timings/events,
counts and aggregate coefficient range. They exclude channel names, RTC tokens,
App IDs, local filenames, frames, model bytes, audio samples and coefficient sequences.
Users can inspect and remove device information before sharing. Script/runtime assets
use pinned public CDN versions (MediaPipe, ONNX Runtime, Agora); network/CDN/CSP failure
is an initialization error, not proof of an inference or GPU limitation.

A2C uses real selected audio, but runs sequentially rather than at a scheduled 25 Hz.
Its >40 ms count flags inference calls exceeding the per-mark budget; it does not
establish sustained pipeline feasibility. Web Audio resampling parity with native
soxr is unproven. The mel calculation is checked numerically against native windows.
Provider selection alone does not establish per-operator GPU placement. A model
format/operator failure must be captured and compared with local WASM before proposing
server assistance. No selected model means **not tested**, not an unsupported browser.

## Reproduce checks

Under the existing combined two-core `mouth-live.slice`, run the ordinary Python suite
and the opt-in browser script using an existing Playwright installation:

```bash
uv run python -m unittest tests.test_server tests.test_browser_audio -q
LIVE_DUB_BROWSER_TESTS=1 PLAYWRIGHT_MODULE=/path/to/playwright \
  CHROME_BINARY=/path/to/chrome node scripts/check_browser_pipeline.cjs
```

The default test uses the local controller with trusted loopback authentication.
For the public HTTPS route, supply `LIVE_DUB_TEST_USERNAME` and
`LIVE_DUB_TEST_PASSWORD` privately. The script checks passive load, real clip tracking,
Stop during landmark download, fake-camera cleanup, simulated hidden-state cleanup
and recovery after missing input. It writes an ignored headless report under
`.run/browser-pipeline/`. `LIVE_DUB_SOFTWARE_WEBGPU=1` requests software Vulkan/WebGPU
and requires actual render passes; software performance is not target-device evidence.
`LIVE_DUB_FULL_CLIP=1` waits for the automatic 15-second stop instead of stopping after
the first three tracking results.
`LIVE_DUB_MODEL_CONTRACT_TEST=1` also exercises audio decoding, mel extraction and
recurrent inference using an in-memory analytic ONNX Identity fixture with no trained
weights. This checks runtime plumbing, not compatibility or quality of the separately
supplied neural A2C model. `LIVE_DUB_TEST_AUDIO` can select another authorized local clip.

`node scripts/check_browser_appearance.cjs` with the same opt-in/tooling variables checks
tab keyboard handling, unchanged media visibility, no automatic media/upload, registered
canvas sampling, revision selection, pixel protection, pause, open-mouth/lighting
rejection and Clear using an explicitly synthetic skin-pattern fixture. It establishes
functionality only, not a visible improvement on a person. Python/Node numerical checks
cover eye mapping, immutable support, bounded drift and 24-entry retention.
The canvas regression also checks calibration seeding followed immediately by speech,
dark-seed rejection and an explicit initial-only stopped state. Run the pipeline check
with `LIVE_DUB_FULL_CLIP=1 LIVE_DUB_APPEARANCE_INITIAL_TEST=1` to require a real initial
reference from the Ben clip and verify that the captured canvas contains image pixels.

Next implement the personalized rig/atlas/mask stage and the full-frame mouth composite,
then validate its appearance against the accepted native output using matching audio,
source timestamps and identity. Keep each stage's failures visible. API presence,
decoded FPS and a passthrough GPU video pass do not establish generated-mouth coverage.
