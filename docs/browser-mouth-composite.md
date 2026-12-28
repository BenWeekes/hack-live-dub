# Browser-generated mouth composite

The [browser test](https://sa-dev.agora.io/live-dub/browser-test.html) has an explicit
**Render personalized mouth** mode. Select Ben reference clip, Start, and allow eight
neutral observations for calibration. **Full screen composite** preserves the complete
scene while making the face easier to inspect. French reference audio is optional.
Disable the mouth mode to reproduce the earlier video-pass-only benchmark.

## Implemented scope

Tracking, identity fitting, captured texture preparation, mesh morphing, mouth/interior
shading, jaw correction and compositing execute locally. The right canvas contains a
real generated mesh after calibration; it is not the accepted server-rendered movie.
The left picture remains the original scene. Missing/unusable fits draw that same
tracked original bitmap without a generated cover. Before calibration, output is original.

The default reference uses the supplied 1080p Ben recording, normalized to zero-start
30fps and paired with the existing French soundtrack. Its articulation is the cached
French coefficient sequence already bound to the accepted audio in the replay evidence.
Both use one video's media time; no second audio clock is introduced. **This reference
is not browser A2C inference, new translation or live provider timing.** Camera, file
and Agora inputs currently receive a neutral mouth; a live local audio driver remains
to be connected. The optional local-model benchmark remains independent.

## Frame and identity ownership

The page transfers one source bitmap at a time. The worker tracks a 640-pixel-wide copy
and returns the unchanged bitmap, up to 1920 pixels wide, with normalized landmarks,
source time and scene generation. The compositor consumes that exact bitmap with its
observation, rather than applying an old pose over a newer picture. Its latency includes
local tracking. Busy tracking/render work is skipped and counted; slower output can
hold a previous canvas frame. This is not a fixed-delay live publication scheduler.

Admitted calibration frames populate a 512-square canonical texture atlas on the GPU.
Two textures alternate while averaging source pixels through a canonical landmark map.
At most eight captures contribute; aligned neutral landmark shapes form a component-wise
median. Current mouth/jaw landmarks do not drive the generated articulation. Weighted
eye/nose similarity fitting owns current rigid pose, with frontal/residual/physical-size
checks. Source chin position is used only for bounded inverse jaw/neck correction under
the generated overlay. Clear calibration invalidates tracking results from the old scene
generation, clears atlas contents and starts a new identity; transient tracking loss
does not clear calibration.

Morphing and interior materials adapt the existing demonstration rig. A supersampled
1024-square canonical render retains perspective depth and lip/teeth occlusion. A local
personalized Delaunay map is rasterized into a bounded inverse texture around the lower
face; the final shader samples rendered pixels through it, applies current rigid pose
and an inward-feathered cheek/chin/upper-neck outline, and preserves the source scene.
Warm interior shadow fill also applies to the mouth bag. The reference remains frontal and needs
more testing for hands, occlusions, changing light, expression leakage and boundary wobble.
Teeth are reference anatomy, not reconstructed from the participant. Native-renderer
appearance parity is unproven; a generated-frame count does not prove good lip sync or
continuous acceptable replacement.

The appearance-history learner remains a separate, conservative exterior experiment.
The short Ben clip can have only an initial history image and zero later candidates.
**Apply exterior candidate to mesh** is an explicit, default-off preview option; it
does not establish improvement or enable teeth/interior learning. Reports separate
calibration texture count, generated/original frame counts and later appearance revisions.

## Assets and lifetime

`scripts/prepare_browser_mouth.py` prepares the same authorized demonstration reference
assets covered by `NOTICE.md`; it does not import a sibling renderer, proprietary A2C
weights, training material or provider credentials. Existing reference geometry is used
with a 512-pixel mouth-interior texture; original generic skin textures are not delivered.
Reference rig data is about 1.5MB. The 1080p reference movie is about16MB. The former local
26MB generic-avatar bundle remains unserved and retains its separate experiment boundary.
This demo does not grant rights to reuse/redistribute assets for other purposes.

Only authenticated `/browser-mouth/{manifest.json,rig.json,reference.json,reference.mp4}`
paths are served from ignored `.run/browser-mouth/`. Length/hash checks bind downloaded
assets; they are not signed supply-chain authentication. Loading the page downloads none
of these assets and starts no media. Explicit Start initializes them. Stop, duration/end,
hidden-state and page exit release workers, GPU resources, RTC/media and object URLs.
GPU work is bounded to two frames in flight. Captured face textures stay in the browser.

## Checks and reproduction

Use the locked environment and existing combined two-core `mouth-live.slice` for every
worker, including preparation and Chrome:

```bash
uv run python scripts/prepare_browser_mouth.py --source-video ~/ben2.mov
uv run python -m unittest tests.test_server tests.test_browser_mouth -q
LIVE_DUB_BROWSER_TESTS=1 PLAYWRIGHT_MODULE=/path/to/playwright \
  CHROME_BINARY=/path/to/chrome node scripts/check_browser_mouth.cjs
```

Preparation checks the prior replay/media binding and the new movie's frame count,
zero start and 30fps. The opt-in browser check uses 720p output and a deliberately slowed
source with software WebGPU to admit real observations under the host CPU limit. It
checks passive load, real local identity fitting, non-warmup frames, strong French jaw
and open-mouth poses, unchanged pixels outside the face, Clear returning to exact source,
Stop and cancellation during asset download. Matched source/output GPU readbacks stay under ignored runtime storage
for visual/pixel inspection. Software timings are not Mac/device performance evidence.
The browser geometry check compares rigid fitting, neck controls and a Delaunay fixture
with native math; HTTP checks enforce authentication, range support, path bounds and private-file
exclusion. Real-device sustained1080p throughput, received RTC sync and broader appearance
evaluation remain gates before calling this a complete browser LiveDub implementation.
