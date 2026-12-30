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
latest 18 accepted observations. **Best source samples** is the default colour reference:
the teeth, cavity and oral-tissue renderer targets equal those history swatches, bounded
to 8–245 per channel. **Recent accepted average** instead uses .15 averaging with each
observation difference clipped to 12 byte levels. Best crops require a 2.5% evidence-score
increase. Target RGB is displayed for all three interior regions, separately from the
source image and its complete colour variation. Lip delta remains bounded to ±10 byte
levels under the canonical lip-ring mask.

Static material masks identify the authorized reference atlas's dentition strip
(`material_regions.teeth_u_max=.245`), oral tissue and cavity. The tooth texture has
baked brown lighting, so brightness/neutrality cannot reliably identify its teeth.
The current fixed demonstration rig uses this layout if older prepared metadata omits
it; another rig needs explicit atlas annotation. The mouth bag is wholly cavity,
including clamped/repeated UVs. UV coverage restricts material reference statistics,
not semantic-mask edges: eroding skinny UV triangles would leave tooth surfaces without
a usable mask. Classification of non-dental tissue/cavity remains heuristic.

**Colour match** defaults to 100%. It replaces generic interior hues with the selected
source palette. **Texture contrast** defaults to 35% and adds neutral luminance detail
around each region's reference median, bounded to ±.06 times contrast in sRGB (about
±5.4 byte levels at the default). At 0% contrast, fully covered illuminated material pixels use the
target directly. Dark tooth surfaces retain shading toward the observed cavity colour
instead of becoming a flat bright tooth row. Soft edges, subpixel teeth and occlusion still mix colours. Generic
tooth anatomy and detail remain; this does not reconstruct the participant's dentition.
Missing source regions retain generic shading. A 350ms source-time transition, activated
only after its observation, softens newly accepted targets. The Apply checkbox and
colour strength allow live A/B comparison without restarting source or audio.

Clear resets material, exterior and opening profiles; Stop retains inspection metadata.
Copied reports contain no texture images. Perceptual improvement and anatomical identity
remain unproven even when a rendered palette matches its recorded RGB targets.

## Natural opening range

The Appearance history controls include **Fit opening range to speaker** and a live
**Mouth opening** trim (50–150%, default 100%). Only vertical non-neutral rig displacement
is scaled; rest geometry, cached coefficients, source/video time and translated audio
remain unchanged. CPU chin projection and GPU vertex deformation use the same factor.
Silent zero coefficients therefore retain the calibrated closed mouth.

Source aperture is the inner-lip gap perpendicular to the mouth-corner axis, normalized
by native mouth width. Single-face, frontal and ≥32-pixel-mouth gates precede sampling
at up to 10Hz. The last 160 observations bound memory; repeated clip PTS cannot teach
new source samples. Eight admitted neutral captures estimate the source rest gap.
The driver window measures projected inner-lip bindings against the fitted neutral rig;
it retains the translated articulation rather than following the source's current mouth.
The default waits for 30 source/driver observations and eight active observations in
each range, then matches their 95th-percentile active opening above rest.

Personalized mapping is nonlinear, so nine bounded bisection steps fit a representative
translated pose geometrically, rather than assuming aperture scales linearly. Automatic
gain ramps at at most .2 per source second; large source-time jumps cannot make it jump.
Automatic gain and the combined manual trim are bounded to .5–2. A language change
relearns the translated-driver window while retaining the source identity/range and
current gain. Looping keeps the learned profile; explicit Clear/Start resets it.

Reports distinguish source/driver range, geometry target, effective scale and sample
counts. These are projected rig estimates, not independently labelled aperture truth.
The fit adjusts a speaker's overall opening range; English and translated phonemes need
different instantaneous poses. Large expressions, perspective, occlusion and broader
speakers still require visual evaluation.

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
The legacy comparison retains its original settings; current controls additionally allow
literal history targets. Rendered shading remains separate. The regression proves colour plumbing and geometric scene preservation,
not reconstructed teeth, naturalness or paced browser throughput. Previous accepted
server-rendered recordings are preserved.

The opt-in `LIVE_DUB_MOUTH_STYLE_TEST=1` path in that script preserves its artifacts
under `.run/browser-mouth-style/` and compares against repository commit `0fc648c`
with detailed tracking in both versions. It prewarms two reference passes, checks manual
opening in actual GPU pixels (6 versus 18 interior pixels high at .7 versus 1.3 trim
in the tested pose), and samples additional real translated poses at 7.667s/15.433s.
`scripts/build_browser_mouth_style_review.py` exports the separate authenticated
[material/opening review](https://sa-dev.agora.io/live-dub/review/ben2-browser-mouth-style-20261229/).
Its colour measurement compares generic versus matched shading at identical fitted
geometry, using diagnostic template-region masks and actual output RGB medians.

At 100% match / 35% contrast, mean absolute RGB-channel error across the visible tested
poses fell from 16.78 to 5.00 for teeth, 18.00 to .50 for oral tissue and 8.17 to 5.00
for cavity, relative to the selected history targets. Counts, per-frame medians and
near-full-coverage handling are retained in the review JSON. Those are template-region
photometry checks, not anatomical segmentation accuracy or human naturalness scores.
The fitted gain was around 1.5 for this prewarmed clip. All updated matched-frame pixels
outside current face/upper-neck support remained unchanged. Other speakers, paced
device throughput and more complex lighting remain gates.

## Optional real-image candidates

Appearance history also offers a separate bounded real-mouth image bank, nearest and
blended image warps, and a candidate with fitted lip thickness and bounded lighting
adaptation. The current mesh remains the default. See the [image-bank owner](browser-mouth-bank.md)
for capture/fallback semantics, frozen-bank evaluation and comparison reproduction.

## Boundary and tooth-shadow conventions

Atlas averaging and canonical rendering use premultiplied RGBA. Skin sampling
unpremultiplies its captured colour before material adjustments, then writes it
premultiplied. The final composite unpremultiplies the filtered canonical colour
once before applying its alpha and boundary feather. Treating filtered RGB as
straight colour applies alpha twice and creates a dark fringe.

The tooth palette retains the reference texture's dark surface shading. Source tooth
colour is a target for illuminated surfaces, not a command to brighten occluded
back/side surfaces into another tooth row. The semantic texture's alpha channel stores
that tooth shadow factor; it is separate from coverage/opacity. Generic anatomy
remains, so this cannot reconstruct the photographed teeth or tongue.

Real-image collection is default-off and performs no pixel observation in the current
mesh mode until explicitly enabled. Selecting an image mode enables collection.
An authenticated [pinned previous browser](https://sa-dev.agora.io/live-dub/browser-baseline/9aae0fa/#appearance)
serves the visual code from repository commit `9aae0fa`, with the shared prepared
reference assets. Prepare it with `scripts/prepare_browser_baseline.py`; its explicit
Start policy, old renderer and old controls remain independent of new experiments.

`check_browser_regression.cjs` compares that code, the experimental `aee5b63` code
and current corrections using identical source bitmaps, shared tracking observations,
calibration, materials, French cached articulation and fixed opening gain. It checks
actual GPU pixels, equal geometry and protected scene pixels. This isolates renderer
changes; live-device tracking/pacing still requires the live page and device report.

The inverse raster uses the **same reference triangle connectivity** as the forward
map and CPU projection. Independently retriangulating the fitted source points creates
a different piecewise transform, so it is not the inverse of the atlas map. The GPU
mesh round-trip regression checks non-affine personalized coordinates.

Generated-mask coverage also bounds source jaw warping. Outside the actual generated
outline, invalid inverse coverage or zero generated alpha, output returns the original
source pixel without jaw sampling. Inside, jaw displacement fades with visible alpha.
An inward smooth feather avoids sampling the geometric mask's outermost edge. This
is stricter than only checking the wider current-face support polygon.

The [matched boundary/interior review](https://sa-dev.agora.io/live-dub/review/ben2-browser-boundary-20261230/)
compares four source times. The preceding two browser commits produced identical
default pixels for those shared inputs; that does not rule out live capture/calibration
or timing differences. Corrected stills preserve original pixels outside both source
support and the generated outline. The dark outline is reduced; remaining texture,
anatomy and live-placement limitations are not a browser/server parity pass.
