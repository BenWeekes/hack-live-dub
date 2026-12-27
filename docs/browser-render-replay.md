# Local browser render replay

## Product integration target

Use the existing Trulience client video/mesh/A2C pipeline for the hybrid implementation. The standalone canonical replay below is a renderer diagnostic, not the desired user experience. The product target is the complete original camera view with the personalized lower-face mesh rendered over the speaker, with appearance comparable to the accepted server composite.

Start with both additional services on the server:

- **Live tracking:** produce current-frame pose, validity and source-frame/timestamp metadata. Use the client's existing frame-associated video metadata path rather than arrival-time placement. Its tracked video already drives the face transform; the required addition is live observations rather than prerecorded tracking.
- **Session personalization:** fit the existing rig and prepare its captured texture, UV/identity mapping and coverage mask from the admitted neutral observations. This is calibration of the reusable rig, not generation of a new mesh every frame. If geometric fitting or a per-session mesh export is needed for the client, compute it server-side first.

The browser receives the session assets and matched tracking metadata, then renders the mesh over video using translated-audio articulation. Translation, texture calculation and A2C inference may remain server-side initially. Moving tracking or calibration on-device is an optional optimization after visual parity, not an entry requirement.

The existing LiveDub calibration uses a canonical 3D rig plus a personalized 2D identity mapping. Its rigid observation transform is 2D; it cannot simply be renamed as the client's 3D face matrix. The adapter must define matching camera/coordinate conventions and preserve the fitted identity mapping, feathered cheek/chin mask, source-jaw/neck correction and interior shading. Texture upload alone does not reproduce those operations. Establish this conversion with matched source frames before enabling live transport.

Use one source timeline for delayed video and tracking, and the committed translated-audio timeline for A2C. Each metadata entry needs a source frame/timestamp and identity generation; each asset revision has an activation boundary. Clear scene invalidates old calibration without resetting continuing translated audio. Tracking loss retains calibration and follows an explicit original/held recovery policy. Do not feed source-mouth movement into translated articulation, or apply the client mixer/filter/offset chain a second time to already processed server weights.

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
3. Integrate server session calibration and frame-associated live tracking with the existing Trulience client renderer; compare the full-frame composite, including lower-face/jaw support and coverage rejection.
4. Evaluate browser tracking only after the server-tracked path matches visually, with explicit source-PTS/identity association and measured landmark parity.
5. Establish one committed audio/sample owner, epoch handling and independent Agora receiver recording before claiming a live hybrid browser pipeline.
