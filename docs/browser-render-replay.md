# Local browser render replay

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
3. Port frozen identity mapping, lower-face/jaw support and coverage rejection into browser compositing; compare exact full-frame output, not merely the canonical rig.
4. Add full-detection browser tracking with explicit source-PTS/identity association and measured 478-to-468 parity.
5. Establish one committed audio/sample owner, epoch handling and independent Agora receiver recording before claiming a live hybrid browser pipeline.
