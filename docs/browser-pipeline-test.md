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

Next implement the personalized rig/atlas/mask stage and the full-frame mouth composite,
then validate its appearance against the accepted native output using matching audio,
source timestamps and identity. Keep each stage's failures visible. API presence,
decoded FPS and a passthrough GPU video pass do not establish generated-mouth coverage.
