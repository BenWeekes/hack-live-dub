# Browser-generated mouth composite

The [browser test](https://sa-dev.agora.io/live-dub/browser-test.html) has an explicit
**Render personalized mouth** mode. Select Ben reference clip, Start, and allow eight
neutral observations for calibration. The fullscreen control appears over the output
on hover/focus (or on touch). The complete scene stays visible. Reference audio is optional.
Disable the mouth mode to reproduce the earlier video-pass-only benchmark.

## Implemented scope

Tracking, identity fitting, captured texture preparation, mesh morphing, mouth/interior
shading, jaw correction and compositing execute locally. The right canvas contains a
real generated mesh after calibration; it is not the accepted server-rendered movie.
The left picture remains the original scene. Missing/unusable fits draw that same
tracked original bitmap without a generated cover. Before calibration, output is original.

The default reference uses the supplied 1080p Ben recording, normalized to zero-start
30fps and paired with the existing French soundtrack. Its articulation is the cached
French coefficient sequence. `prepare_browser_languages.py` prepares French, Spanish,
German and original English audio with matching offline articulation from the operator's
separately supplied model. No model weights are exported. Web Audio decodes the four
tracks once and follows the unchanged video's media time, resynchronizing after a
loop/seek or language selection. Language switching replaces soundtrack and articulation
together without reloading video or clearing identity. A mid-word manual switch cuts
the previous reference language; this is not a live phrase scheduler. **This reference
is not browser A2C inference, new translation or live provider timing.** Camera, file
and Agora inputs currently receive a neutral mouth; a live local audio driver remains
to be connected. The optional local-model benchmark remains independent.

## Frame and identity ownership

The page transfers one source bitmap at a time. The worker defaults to a coarse 640-pixel-wide pass plus native-source face-crop
refinement (or the selected full-frame detail), and returns the unchanged bitmap, up to 1920 pixels wide, with normalized landmarks,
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

Atlas capture and final output also use an independent **current-frame source support**:
the observed lower-face contour with a tapered central upper-neck extension. An inward
margin of at least 1.5 source pixels or 4% of mouth width protects the silhouette, with
a further inward feather. Capture refuses pixels outside this support; uncaptured atlas
alpha remains transparent. Both jaw-warp destination and sampling coordinates must stay
inside it. Outside the current support, the exact current original pixel is returned
without warping. This prevents a neutral calibration outline or the broad jaw-warp
cylinder from moving the wall/room behind a cheek. A source-space bounding box avoids
running polygon checks over the rest of the picture. This is a landmark-based guard,
not person segmentation: profile, hands, hair, neckline and inaccurate contours still
need validation. Neck support is explicitly narrower than the jaw extension.

The default [detailed tracking mode](browser-tracking.md) refines the coarse full-frame
detection on a native-source face crop. Full-frame 640/960/1280 modes and CPU/GPU
delegates remain selectable for device comparisons. It improves measured consistency,
not a demonstrated equivalence with the native server's full pipeline.

The appearance-history learner remains a separate, conservative exterior experiment.
The short Ben clip can have only an initial history image and zero later candidates.
**Apply exterior candidate to mesh** is an explicit, default-off preview option; it
does not establish improvement or enable teeth/interior learning. Reports separate
calibration texture count, generated/original frame counts and later appearance revisions.

## Progressive source mouth colours

`browser-materials.js` samples the exact tracked source bitmap at most twice per source
second. Outer/inner lip polygons identify a lip ring and visible oral region. Frontal,
crop, native-mouth-width (32 pixels), motion and detail gates precede heuristic colour
classification of relatively bright, less-red teeth, dark cavity and reddish lower oral
tissue. The tooth gate includes upper and lower oral bands and warm/shaded colours;
it does not require near-white RGB or a fixed 120-luma floor. Tooth candidates are
excluded from cavity/tissue estimates so the same pixels do not train multiple regions.
These are colour estimates, not segmentation ground truth, teeth/tongue tracking or new
anatomy. Occlusions and unusual lighting can still contaminate a sample.

The Appearance history tab shows the best source crop per region, RGB swatches and the
latest 18 accepted observations. The best-source RGB and smoothed renderer tooth-base
RGB are shown separately. Best crops require a 2.5% evidence-score increase;
acceptable later colours use .15 averaging with observation differences clipped to 12
byte levels. The experimental, enabled-by-default colour option applies estimates on
a later observed frame: lip delta within ±10 byte levels under a canonical lip-ring
mask, oral tissue gains .88–1.12 and bounded warm cavity fill. Tooth adaptation uses the
observed smoothed RGB directly (each channel bounded to 32–245), replacing the generic
tooth base rather than multiplying already-darkened texture by a small tint gain. The
generic tooth texture supplies relative linear-luminance shading clamped to .7–1.25;
its neutral-tooth median is measured once at initialization, restricted to used mesh UV
texels so unused texture background cannot bias the reference. Pink tissue is excluded
from the tooth mask. No accepted source tooth estimate means the original generic
material stays active. The source swatch is the base colour, not a promise that every
shaded output tooth pixel has identical RGB.
Neutral atlas geometry and translated articulation stay unchanged. Clear resets both
material and exterior histories; Stop keeps them for inspection. Copied reports contain
metadata only. Perceptual improvement is unproven; use the checkbox for comparison.

Clip/file playback defaults to **Loop until Stop**, with **Full clip once** and timed
diagnostic options. Loops retain calibration and histories. Observation time remains
monotonic while source time wraps for audio/articulation. A bounded frame-index set
prevents the same clip frame counting as new learning evidence. Replaying the same
recording cannot manufacture new anatomy or detail. Live camera/Agora tests are bounded
to 60 seconds; tab hiding and page exit stop every mode.

## Assets and lifetime

`scripts/prepare_browser_mouth.py` prepares the same authorized demonstration reference
assets covered by `NOTICE.md`; it does not import a sibling renderer, proprietary A2C
weights, training material or provider credentials. Existing reference geometry is used
with a 512-pixel mouth-interior texture; original generic skin textures are not delivered.
Reference rig data is about 1.5MB. The 1080p reference movie is about16MB. The former local
26MB generic-avatar bundle remains unserved and retains its separate experiment boundary.
This demo does not grant rights to reuse/redistribute assets for other purposes.

Only authenticated allowlisted `/browser-mouth/` paths (base assets, `languages.json`,
`language-{fr,es,de,en}.json` and `audio-{fr,es,de,en}.m4a`) are served from ignored
`.run/browser-mouth/`. Length/hash checks bind downloaded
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

`check_browser_face_quality.cjs` samples the same authorized clip across its duration,
requires an actual source tooth observation, and renders matched source times at 1s,
12.633s and 14.767s against the earlier renderer from this repository. An independent
two-colour tooth-material fixture must change real generated tooth pixels, rather than
only a report field. These fixture colours are not published as human-quality evidence.
`build_browser_face_review.py` rejects unequal original pixels or any updated output
change outside current source support, then prepares the authenticated
[matched-frame review](https://sa-dev.agora.io/live-dub/review/ben2-browser-quality-20261229/).
The source swatch and smoothed tooth base differ slightly by design; rendered shading
remains separate. The regression proves colour plumbing and geometric scene preservation,
not reconstructed teeth, naturalness or paced browser throughput. Previous accepted
server-rendered recordings are preserved.
