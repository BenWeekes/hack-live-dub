# Local browser render replay

The separate [client-side pipeline diagnostic](browser-pipeline-test.md) now exercises
real browser tracking, neutral capture, video rendering and optional local-model
inference. Its hosted URL is usable without the local replay asset bundle below.
The newer [browser mouth composite](browser-mouth-composite.md) adds local identity
fitting, texture capture and a generated mesh over the original scene. It uses a minimal
demonstration rig and cached French motion, not the generic replay bundle described below.

## Product integration target

Keep LiveDub standalone in this repository. Extract or adapt only the needed rendering, morph, material and timing pieces from the authorized Trulience client reference; do not embed or depend on the whole client. The product target is a live Agora subscription with the personalized lower face rendered **entirely in the receiving browser**, over the complete original scene, matching the accepted server appearance. The canonical replay below is a component diagnostic, not that product.

Use a browser-first pipeline:

- Subscribe to source video/audio using Agora's public track APIs.
- Track each source video frame locally, fit the reusable rig and prepare its captured texture, UV/identity mapping and mask locally.
- Use WebGPU for rendering and suitable image/atlas compute. JavaScript/WASM may own small numerical fits, supported tracking libraries, audio processing and scheduling; those are still client-side.
- Test the supplied A2C model locally with ONNX Runtime Web, comparing WebGPU and WASM, including the exact mel/resampling frontend and recurrent output state. No claim of model compatibility or client performance is made before running it.
- Maintain bounded local video delay and one translated-audio/animation timeline. Cloud translation is a provider dependency, distinct from the location of visual processing.

**Server assistance is a measured fallback, not the initial assignment.** Test the local implementation on the target browser/device first. Record the concrete failure (model operator/format, sustained deadline misses, memory pressure, tracking/appearance regression or an unsupported browser capability), the source/model configuration and attempted local alternatives. Offload only the affected stage when that evidence justifies it. A WebGPU limitation should first be compared with a local WASM/WebGL alternative where appropriate.

Existing LiveDub calibration combines a canonical 3D rig with a personalized 2D identity mapping. The standalone browser implementation must preserve camera conventions, fitted mapping, feathered cheek/chin coverage, source-jaw/neck correction and interior shading. Texture upload alone does not reproduce those operations. Reuse the rig; do not generate a new anatomical model every frame or claim unseen teeth can be recovered from a closed-mouth observation.

Use one source timeline for buffered video and its local tracking observations, and the committed translated-audio timeline for A2C. Each observation needs a source frame/timestamp and identity generation; each asset revision has an activation boundary. Clear scene invalidates old calibration without resetting continuing translated audio. Tracking loss retains calibration and follows an explicit original/held recovery policy. Do not feed source-mouth movement into translated articulation or apply a mixer/filter/offset chain twice.

Acceptance: compare full-frame client composite against the server reference using the same source, committed translated PCM, articulation and identity. Inspect mouth/skin appearance, chin boundary, rigid placement and missing-tracking behavior, then record the independently received output. A generic avatar beside the video does not meet this target.

## Implemented boundary

The experimental WebGL2 page renders demonstration mesh morphs and interior materials in desktop Chrome from cached, server-produced articulation outputs. It selects poses using `requestVideoFrameCallback` media time from one element containing the source video and accepted French audio. This is a **browser render replay**, not browser execution of the live pipeline: it does not track a camera, perform registration, replace Ben's lower face, infer A2C, translate speech or publish to Agora.

No trained weights or provider credentials enter the bundle. The exporter hashes the actual source and raw PCM against replay evidence, then checks the supplied AAC packet stream against a fresh encode of that PCM. It refuses mismatches. Pose outputs, demonstration reference geometry/textures and media are bound to the verified report; browser media and bundle hashes are checked before playback. This detects accidental artifact mismatch; it is not a signed supply-chain trust mechanism. Export also checks zero video start, constant30fps and matching frame count; browser pose selection rounds decoded frame media time to that timeline.

## Local-only assets and lifecycle

The export stays outside `.run/reviews`, which the authenticated controller serves, in a mode0700 directory. The exporter refuses that public review directory, and the page refuses non-loopback hosts. Reference assets retain the separate terms in `NOTICE.md`; the plan's client-distribution permission gate remains open. Code publication does not authorize a client asset package. The shared progress page contains a rendered recording and measurements, not the mesh, pose bundle or proprietary model.

Loading the page fetches no bundle or media and starts no playback. Explicit Play loads the local bundle/media, allocates GPU resources and starts replay. Stop, media end, error, page exit, hidden-state handling and context loss release owned resources. Stop cancels the frame callback and in-flight fetches, stops canvas capture tracks, revokes the media Blob URL and deletes GPU buffers/textures/programs. Resuming requires another explicit Play.

The uncompressed local JSON bundle is approximately 26MB and retains full demonstration textures; it is a functional experiment, not an acceptable product download budget. Geometry/texture deduplication and compression, bounded delivery and real-client memory measurements precede a shipping format.

## Reproduce

Run every worker, including Chrome and the loopback file server, inside the shared `mouth-live.slice`. Prepare with:

```bash
uv run python scripts/export_browser_render_lab.py \
  --report .run/reviews/ben2-appearance-20261226/baseline.json \
  --source .run/reviews/ben2-20261219/source.mp4 \
  --audio .run/reviews/ben2-appearance-20261226/replay-fr-c2ddbdd3b3a61e6d.m4a \
  --out .run/browser-render-lab

uv run python -m http.server 8891 --bind 127.0.0.1 \
  --directory .run/browser-render-lab
```

Visit `http://127.0.0.1:8891/browser-lab.html` locally. For the short opt-in browser check, supply an existing Playwright installation and Chrome binary through `PLAYWRIGHT_MODULE` and `CHROME_BINARY`, set `LIVE_DUB_BROWSER_TESTS=1`, and run `node scripts/check_browser_render.cjs`. It enforces the shared cgroup and same-origin requests, atomically exports three PNGs, and checks passive loading, tampered bundle/media rejection, Stop during fetch, restart, capture-track cleanup, a simulated hidden-state event and actual WebGL context loss. Run `uv run python scripts/check_browser_parity.py --root .run/browser-render-lab` for the declared bounded pixel comparison. Headless tab switching did not establish an actual visible-to-hidden transition; verify that on real clients separately.

## Evidence and limits

Three cached poses compared against the native ModernGL renderer had mean absolute RGB error about 0.032/255 and p99 error 1/255, with approximately 93.8% of pixels exactly equal. This is not bitwise parity: pose 166 had 11 pixels with channel error above 10/255, maximum 227/255; one was inside the eroded foreground mask. Most differences are small, but rare boundary/interior differences remain a parity investigation gate.

Those gate figures cover the whole frame, including black background. Foreground-only mean error is approximately0.079/255 with p99 also1/255. Blank all-black render pairs fail the comparator rather than receiving a perfect score. Browser and parity reports include the bundle hash; synthetic pass/fail and stale-bundle unit checks accompany the comparator.

The local canvas capture produced video and released tracks on Stop/context loss. A source-audio capture exposed an invalid Opus packet; the shared proof is intentionally silent and makes no audio-capture or A/V-sync claim. Headless Chrome used SwiftShader under the combined two-core budget. These results establish functionality only; they do not represent desktop/mobile device throughput, stable memory, cold-start experience or independent received RTC synchronization.

The shared proof is normalized to30fps for MP4 playback; normalization can repeat captured frames and does not establish30fps browser rendering.

The AAC binding compares packet payloads, not edit-list/sample timing, and depends on the installed ffmpeg encoder build; a different build can fail closed. It does not establish A/V synchronization. The zero-start video check separately validates every sorted video packet PTS against `i/30`, not merely the average rate.

## Next gates

1. Investigate worst parity pixels, compress/deduplicate the bundle and measure real-client startup, GPU memory and sustained rendering.
2. Confirm permission for client reference assets and model-output streaming before a hosted interactive bundle.
3. Build the standalone live Agora-to-local-tracking/calibration/composite slice in this repo, preserving lower-face/jaw support and coverage rejection; compare complete source-frame output with the server reference.
4. Measure actual browser/device startup, stage deadlines, generated replacement, memory, thermal stability, hidden-state behavior and appearance. Identify local limits before proposing any server stage.
5. Establish one committed audio/sample owner, epoch handling and independent Agora receiver recording before claiming a synchronized live browser pipeline.

## WebGPU feasibility and practical boundaries

WebGPU can implement mesh morphing, skin/interior shading, alpha/mask compositing, image warps and atlas accumulation. Its external-texture API accepts decoded video/VideoFrames. Agora subscription, media decoding, audio timing, networking and device lifecycle remain responsibilities of other browser APIs, not GPU shaders. [MDN external video textures](https://developer.mozilla.org/en-US/docs/Web/API/GPUDevice/importExternalTexture), [Agora remote tracks](https://api-ref.agora.io/en/video-sdk/web/4.x/interfaces/iremotevideotrack.html).

Browser face tracking is supported by MediaPipe, but that does not establish a WebGPU backend or equivalent quality/performance for our input. Preserve input resolution, model/delegate, topology and temporal state when comparing; source compression, blur and occlusion cannot be repaired merely by changing GPU APIs. [Face Landmarker Web](https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker?tab=Web).

ONNX Runtime Web's WebGPU provider supports a subset of operators; WASM supports a broader set. Test the actual model and full recurrent stream rather than assuming native ORT success proves browser success. Lightweight inference may be faster on local WASM than after GPU dispatch/copy overhead. [ORT Web](https://onnxruntime.ai/docs/tutorials/web/), [WebGPU execution](https://onnxruntime.ai/docs/tutorials/web/ep-webgpu.html).

Existing custom GLSL/Three.js `ShaderMaterial` and `onBeforeCompile` code does not directly run under `WebGPURenderer`; adapt the required effects to WGSL/TSL or retain a local WebGL path while comparing. This is porting work, not a reason to send rendering to a server. [Three.js migration boundary](https://threejs.org/manual/pages/webgpurenderer).

The likely system bottlenecks are decoded-frame movement, fixed-delay buffer memory, audio/video clock mapping, tracking/inference concurrency and sustained mobile/background behavior. Six seconds of720p RGBA at30fps alone is approximately633MiB; compare bounded encoded and GPU-buffer designs before concluding that a server is required. WebGPU API availability is not a sustained frame-rate or cross-browser guarantee.

The authenticated progress gallery offers an explicit **Check this browser** button. It queries local GPU-adapter/API availability and reports selected allocation limits; it starts no media, creates no subscription and uploads nothing. It does not benchmark the pipeline, validate a model or determine free GPU memory. Worker API exposure and codec configurations are not tested. The shared host's headless Chrome exposes the WebGPU API but returned no adapter in this check; local WebGL2 was available. That is evidence about the headless host configuration, not a reason to offload visual work from a target user's browser. The UI check verifies no media start, no upload/network request and no page error.
