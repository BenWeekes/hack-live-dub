# Appearance samples, material keyframes and lighting

An **appearance sample** is a captured source observation. A **material keyframe**
is an accepted appearance state mapped into the calibrated atlas. The **atlas** is
the UV texture used by the renderer. These are separate from identity geometry,
head placement and translated mouth articulation.

The [keyframe review](https://sa-dev.agora.io/live-dub/review/daniel-keyframes-20270102/)
is an explicit offline experiment built on the revised stable mesh. It compares a
fixed material against updating exterior skin, with synchronized source samples,
canonical material previews, actual applied weights and lighting events. The prior
[stable comparison](https://sa-dev.agora.io/live-dub/review/daniel-motion-fix-20261231/)
intentionally freezes its appearance. Its lack of growing history is expected.

## Simple playback and next matching work

The [single-video watch page](https://sa-dev.agora.io/live-dub/review/daniel-keyframes-20270102/watch.html)
shows the same verified recording with mask history in a vertical right-hand column.
One player owns playback and native fullscreen. A recording selector is inside Details;
switching pauses playback. History is ordered newest first. Captured samples, neutral material previews and actual
applied weights retain the source-time rules below. On small phones history moves
below the video. This presentation change does not fix lighting or placement.

[Dynamic matching plan](dynamic-mask-plan.md) owns ingest preparation inside the video
delay, per-frame illumination, outer-cheek registration and staged interior matching.
`scripts/build_mask_watch.py` checks source report/timeline/raw frames, copies the
verified AAC soundtrack and validates complete 600-frame/20-second movies. The
separate watch report identifies these as viewing encodes of existing raw render
frames, with no new rendering algorithm. Build success is invalidated before reading
inputs; all movies/posters stage privately and success is published last. Card hashes
are recorded, not independently verified photographs.

The short `scripts/check_mask_watch.cjs <prepared-watch-url>` check requires explicit
`LIVE_DUB_BROWSER_TESTS=1`, Chrome and Playwright (`CHROME_BINARY` and
`PLAYWRIGHT_MODULE` can select installed tools). Run it within the shared slice. It
checks the prepared Daniel fixture's single-player seek/history, passive switches,
right-hand desktop column and phone layout without starting capture/providers. On
loopback it uses the documented local proxy-auth test identity; public tests use
private `LIVE_DUB_TEST_USERNAME`/`LIVE_DUB_TEST_PASSWORD` environment settings.

## What can change

`appearance_keyframes.py` owns a bounded collection of six packed exterior materials.
Source samples require an admitted current overlay, quiet source audio, at least
250ms sustained visual closure and stable head pose. Capture is limited to 1Hz,
requires valid skin coverage and rejects clipped colour. Candidate texels come from
the current native source, with the established pixel-centre conversion. The applied
keyframe is a bounded colour residual from the seed, not a direct photograph transfer.
Depth-tested, previously observed skin and the actual jaw contour bound the updates.
An inward contour feather protects lateral neck areas; an eligibility feather avoids
steps beside unavailable UV samples. Dynamic updates never extrapolate missing colour. Partial captures require at least
80% of available mapped reference refinement weight and 1,024 visible texels; unavailable areas retain
the seed, with a feather around the valid capture domain.
Roll-aware mouth and central-column protection leave the mouth, top/side boundaries and chin/neck unchanged;
per-channel residuals are capped at 20/255 to limit baked shadows or occluder detail. Mouth/lip
core and interior remain the seed material; identity shape, registration and audio
clocks never update. Appearance learning is not an automatic Clear scene.

Selection uses normalized nose offset, nose/eye height and roll proxies, plus both
cheek colours and available background colour. These are relative view descriptors,
not measured 3D angles. A better compatible match must persist for 400ms and improve
the score by a margin. Switches are at least one second apart and crossfade for
600ms. Texture uploads occur at most 10Hz, rerendering the exact cached articulation
weights rather than advancing the mixer. Active/from/target materials are protected
from eviction, as is the initial reference. Unsupported views retain the material;
ordinary overlay validity guards still decide whether the current original is shown.

The bank stores packed skin texels, not full video frames. Keyframe values and
view/light descriptors are copied. Source sequence and identity checks reject
reordered or foreign samples. A sample must precede a rendered frame before it can
be selected. Capturing a thumbnail is not evidence that its material was applied,
and neither capture nor pixel change proves a perceptual improvement.

## Visible history

The review shows two images per accepted keyframe: the real source appearance sample
and a normalized canonical material preview with the same protected mouth. Source face
cards preserve aspect ratio; normalized material cards inspect colour, not geometry. The preview
is an inspection image, not a reconstructed photograph. It restores both actual
material and cached articulation after rendering. A collection-only control must
retain raw equality with its fixed reference despite capture/preview work.

Review CSP permits same-origin connections so the player can load authenticated
`timeline.json`; external connections remain excluded by the default policy.
History advances with the video. Only samples with an earlier source sequence appear;
rewinding hides later evidence. Green outlines and numeric weights indicate actual
committed material on generated frames. Original-only frames are labelled and have
no applied-material highlight. Inspecting a thumbnail does not alter the recorded
render. Resident material count and captured-history count remain distinct; retired
samples can remain visible as history. Test changes pause playback and never start
capture or playback automatically.

## Scene/camera illumination assessment

Both cheeks are compared with three fixed upper-background tiles outside an expanded
current head rectangle. Tile medians tolerate individual pixel changes; at least two
valid tiles are needed. Sustained face and background changes corroborate a scene or
camera illumination change. A face-only change is reported separately as a possible
shadow or pose change. Missing background evidence cannot confirm a scene change.
A 500ms dwell filters brief changes. Events and reasons remain inspectable.

This cannot distinguish a lamp change from automatic camera exposure/white balance,
camera movement or changing background content. It is not a physical light estimator,
segmentation guarantee or occlusion detector. Descriptors are conservative heuristics.

The controlled case dims/warms the complete source for review 3–13s (source 23–33s),
then restores it. Natural-source tracking observations are reused to isolate material
response; tracker performance under new illumination is not tested. Updated material
can wait for an eligible quiet sample. Returning to a previous view/light can reuse an
earlier keyframe without resetting the scene or relearning geometry.

## Reference fixture evidence

The Daniel fixture yields four keyframes including the calibration seed. The natural
case commits 63 texture uploads and the controlled-light case 49; this counts actual
material uploads, not perceptual improvements. The collection-only control retains
raw equality over all 660 context frames. Updating materials preserve every cached
pose and geometry/support fingerprint, including original-only frames.

The 20-second viewing copy has 566 generated and 34 original-only frames on both
sides. The accepted 6–8s head-turn window remains 60/60 generated; the matched first
13 seconds remain 379/390. These figures describe this offline replay, not continuous
live replacement. Natural lighting produces no corroborated scene events; the
synthetic dim/return case produces events at review 3.50s and 13.50s.

Software/reference comparison over the accepted 390-frame overlap measures mean
channel differences of 0.017/255 over the frame and 0.212/255 in the mouth crop.
Controls within this page share the same software backend. Small shader differences
from the earlier GPU recording are declared rather than treated as bit identity.
Visual inspection establishes functioning updates, with subtle natural-clip colour
differences; an overall appearance improvement has not been established.

## Reproduce and verify

Run all workers in `mouth-live.slice`, keeping its existing two-core and memory limits:

```bash
uv run python scripts/replay_appearance_keyframes.py \
  --cache .run/daniel-appearance-continuous-cache \
  --previous .run/reviews/daniel-motion-fix-20261231 \
  --out .run/reviews/keyframes-new-trial
uv run python scripts/build_keyframes_review.py \
  --cache .run/daniel-appearance-continuous-cache \
  --root .run/reviews/keyframes-new-trial
```

The normal replay requires raw equality with the accepted frozen GPU reference over
source 20–33s. An explicit `--software` trial requires a llvmpipe context; it measures
rather than assumes equality with that GPU recording. Software selection is per
process (`LIBGL_ALWAYS_SOFTWARE=1`, `EGL_PLATFORM=surfaceless`, Mesa EGL vendor file,
`LP_NUM_THREADS=2`); global GPU libraries and drivers remain unchanged. Its pairs use
the same software reference, and the report retains backend/reference differences.

Rendering starts at source 18s for material context; the viewing copy starts at 20s
to match the prior stable comparison and ends at 40s. Earlier admitted samples are
available at the start; subsequent samples appear as their source time passes.

The five cases are natural fixed, natural collection-only, natural updating skin,
controlled-light fixed and controlled-light updating skin. Checks bind source/PCM/
processed poses, compare cached articulation and geometry/support fingerprints,
protect all non-skin material, and preserve current video outside generated/jaw
support. Collection-only must match every fixed raw frame. An updating export without
actual commits is refused. Reports are unverified until all required exports pass.
Media, source samples, poses, captions and private runtime caches stay out of Git.

This is a same-clip R&D replay, not deployed live adaptation or evidence of live
capacity. Browser mouth work remains parked. Preserve accepted recordings and evaluate
these material changes visually before integrating selection into the live pipeline.

Direct single-frame transfer can imprint neck shadows, clothing or a hard boundary
around the protected mouth. The trial therefore uses spatially feathered, amplitude-
bounded cheek refinements. It is not a complete albedo/lighting reconstruction;
large exposure changes can remain only partly corrected. Capture quality currently
uses a native sharpness proxy, not an independently validated perceptual skin score.
Current contour and observed-texel guards are conservative rather than full dynamic
occlusion segmentation. Stronger occlusion handling and a dedicated exterior quality
score remain requirements before live integration.
