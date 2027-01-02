# Server mouth appearance lab

The studio's appearance controls are explicit experiments over the established server
renderer. They work with the reference clip, camera or selected Agora publisher.
The default baseline keeps calibrated material and articulation unchanged, with
evidence collection off. Selecting an experiment enables collection; Baseline may
also collect when its checkbox is explicitly enabled. The lab can collect
source evidence while baseline renders, then change modes live without restarting
translation, video or calibration. Loading the page starts no media.

## Controls and history

- **Baseline**: existing mesh and material. Collection may remain enabled for comparison.
- **Progressive skin**: existing quiet-source, protected exterior-material refinement.
- **Colour-matched mesh**: earlier source tooth/cavity/tissue colour estimates applied to
  existing interior material; geometry and texture shadows remain.
- **Real mouth photos**: one stable dentition donor, with translated-rig geometry.
- **Blend lips**: up to three photographed lip rings; the interior still has one donor.
- **Fitted lips + lighting**: bounded lip-thickness fitting and simple light compensation.
- **Auto**: mesh until compatible evidence covers closed and diverse open states, then
  arms at a target closure. Unsupported states use the mesh.

Independent toggles combine interior colour, protected exterior refinement, lighting,
photo mode and opening-range fitting. Best/average colour estimates, texture contrast
and opening trim are bounded. Opening fitting remains separate from appearance A/Bs.
Selecting Baseline resets visual controls; collection can continue without changing pixels.

History distinguishes native **source photographs** (open or closed, with visible
colour regions) from **rendered neutral material revisions**. It shows effective source
detail and last-applied donor badges. It does not call captures improvements. The bank
holds at most 24 states. History holds at most 48 images, retaining the initial neutral
render and active donors while older captures are displaced. Clear history affects
loaded display copies; Clear scene resets identity, bank, colour/range learning and
current-session source history. Stop releases GPU/CPU work; loaded images from previous
runs remain bounded in the page until Clear history/reload.

Freeze holds the bank, source colour observations and learned opening statistics under
one snapshot ID. It does not freeze video/articulation or disable current-view safety
checks. Manual controls remain usable for comparison. Clear scene discards a frozen
prior identity too; old image generations cannot serve a new identity.

## Source evidence and clocks

`mouth_evidence.py` stores copied native mouth crops, never views pinning full frames.
A depth-one CPU worker analyses at most two source observations per second. Only
admitted current full detections supply persistent evidence; derived-flow estimates
may render but do not teach the bank. Native pixel width undoes internal crop scaling.
Very large crops are downsampled to at most 384×288; small crops are not upsampled.
At most 24 CPU/GPU photo copies plus two bounded overlay buffers are retained.

Every observation carries identity and monotonically increasing source-frame sequence.
Donors, colour evidence and source-opening samples must precede the rendered source
sequence. Capture runs on the delayed render owner's current source image, not the
live ingest head. Thus the eight-second reference buffer cannot supply future source
images to an earlier presented frame. Current-light/view descriptors come from that
same presented source. Target-only lookahead reads already processed translated
marks for selection; it never ticks the articulation mixer twice or reads future
source pictures. Loops retain earlier donors but identical content is not new evidence.

Capture checks frontal geometry, effective detail, crop bounds, contrast, clipping and
mouth-motion rate. These are heuristic gates, not a complete hand/microphone/tongue
occlusion detector. Opening/width bins provide diversity. Sharper candidates can replace
weaker ones, while stale-light entries can be displaced even when sharp. Applied and
reserved episode donors are protected from replacement. Clear scene is the explicit
identity boundary; automatic exposure changes do not reset identity geometry.

The small Ben reference mouth has about 19–27 native pixels at this server's 640×360
input. Its closed and open photos are real but limited in detail. An eroded oral region
and minimum pixel/observation counts can leave tooth colour unknown; generic tooth
material then remains. A closer face or better input supplies more usable evidence.
Repeated replay does not recover the browser's 1080p detail or reconstruct unseen teeth.

## Rendering and fallback

`RigContours` binds canonical lip landmarks to the existing rig. Upper/lower centres
use independent vertices, with bounded corner-continuous corrections. Photo lip-ring
thickness comes from calibrated neutral human contours; nearby skin-vertex movement
is not allowed to inflate the photographed lip ring. Translated PCM
and the one existing A2C/mixer chain own articulation. Source lip motion supplies range
and appearance evidence only; it does not drive the current translated mouth.

The photo layer is placed **after** generated mesh compositing in final frame coordinates.
It is not a texture baked into UVs and then articulated again. Its interior receives a
bounded similarity transform and target-inner-lip clipping; dentition is not stretched
by lip triangulation. Only the lip/feather rings use piecewise affine deformation.
Slivers, reversals and excessive invalid area are refused. Pixels outside the current
opaque generated support remain untouched, preserving the surrounding scene and mask
boundary. All GPU operations remain on the render owner in its existing context.

At a translated closure, photo mode arms and lip opacity settles over 100ms. An
independent 80ms interior ramp and aperture-edge fade soften entry/exit; unsafe-view
fallbacks remain immediate. Photo/mesh transitions are counted separately. Open
photos cannot appear inside a closed target. An opening episode reserves one interior
donor, optionally using up to 200ms of already-buffered target poses to choose an
appropriate opening. It waits for compatible aperture before painting; unsupported
remaining portions of an episode use the mesh. It does not alternate donors on every
frame. Blending applies to lips only, avoiding cross-faded duplicate teeth. A forced
unsafe-view fallback is immediate; rearming requires another closure. This is photo
appearance with translated rig timing, not phoneme-faithful tongue/dentition inference.

Auto requires at least six compatible earlier observations, including closed and at
least two open ranges, in the current light/view. Each target still needs an eligible
donor, sufficient relative native detail and an aperture ratio in 0.8–1.25. View/light
mismatch returns to mesh while new observations accumulate. Lighting compensation is
bounded to 0.85–1.15 in linear RGB, with both cheeks constraining directional mismatch.
A seam residual check prevents a badly mismatched photograph from being pasted in.

Interior material uniforms use the authorized atlas's tooth strip (U < 0.245), tissue
and cavity regions. Source estimates are heuristic, require several earlier samples,
and preserve baked dark/occluded tooth shading. Texture contrast is bounded to 0.5–1.5.
Opening trim scales only non-neutral vertical morph displacement; neutral offsets
remain unchanged in CPU projection and GPU rendering. Quantile fitting requires enough
source/driver/active samples and stays within 0.5–1.5; clocks and coefficients do not
change. It does not fit paired source/translated phonemes. Source range statistics use admitted
photo observations, so the motion gate can bias them; treat fitted range as experimental.
The short frozen-bank replay has fewer than 30 source samples and tests manual 75%
trim only, not automatic opening-fit convergence.

A photo-cost guard disables photos when sustained overhead exceeds its budget; it
stays on mesh until an explicit mode change. Experimental exceptions latch a safe
mesh fallback and expose only a sanitized type. Clear scene or explicit reconfiguration
can retry. Neither fallback clears calibration nor synthesizes a black/grey cover.

## Interface and storage

`appearance_mode` presets are `baseline`, `progressive_skin`, `colour`, `nearest`,
`blend`, `personal`, `auto`. Optional `appearance` on Start overrides validated fields.
Authenticated, same-origin `POST /api/session/{id}/appearance` updates:

```json
{"mode":"auto","collect":true,"colour":true,"skin":false,"lighting":true,
 "opening_fit":false,"opening_gain":1.0,"palette":"best","contrast":1.0,"frozen":false}
```

Unknown fields, invalid modes, non-boolean toggles and nonfinite/out-of-range gains
are rejected. Reports separate requested options, stored evidence, readiness, applied
usage, material targets, guard/fault counters and photo/render costs. Runtime crops
stay in ignored private session storage, with authenticated no-store JPEG access and
scene-generation checks. No images, landmarks, credentials or arrays enter reports.
Review exports are explicit authorized recording comparisons, not automatic camera
uploads. Project export audits exclude runtime media and trained models.

## Controlled comparison

[Authenticated paired clips](https://sa-dev.agora.io/live-dub/review/ben2-server-appearance-20261230/)
show the full scene and enlarged native mouth detail. The selector links to each
variant; Play comparison and frame stepping share one video/audio clock.

Run `scripts/replay_server_appearance.py` explicitly inside `mouth-live.slice` with the
prepared authorized Ben source, observation cache and previous final pose trace. It
learns only source 0–10s, freezes, and evaluates source 12–16s with identical processed
French pose coefficients and a shared soundtrack. Earlier-pass photos are not labelled
as new live learning. The source/pose hashes, frozen snapshot, actual photo frames,
protected-exterior changes and timing are reported separately. `collect_only` must
match the original renderer's raw frame hashes with all application controls off.

`scripts/build_server_appearance_review.py` builds passive paired full-frame/detail
pages with a single French soundtrack and frame stepping. It preserves accepted
recordings and requires explicit playback.

Run Python tests and export audit, then a short native RTC check separately from
headless Chrome. CPU/GPU pixel checks and frame counts do not establish perceptual
improvement. Inspect mouth details and full-scene clips; judge tooth plausibility,
lip seams, temporal donor changes and fallback frequency before promoting a variant.
Gaussian splats, new anatomical reconstruction and trained person-specific models
remain outside this experiment.

## Validation and review limits

Claude Fable 5.2's code follow-up returned **PASS FOR EXPERIMENT**, conditional on
passing tests and regenerated all-off frame identity. It reviewed supplied code and
diffs; it did not execute tests or assess images. The reviewed safeguards include
owner-atomic live controls, symmetric fitted lips, source causality, per-region colour
easing, closure/episode state and baseline cache invalidation. Runtime source crops
remain private; the review was text-only.

A native Agora trial exercised growing open/closed evidence, skin toggles during
rendering, Freeze, photo/mesh changes and Clear scene without an experiment fault.
It does not establish sustained replacement quality: photo cost guards can latch on
this shared two-core host, and Clear scene mid-speech needs new neutral observations.
The report exposes the latch/source sequence, actual photo and interior frame counts,
and mesh/photo transition counts. A latched replay is labelled unsuitable for photo
quality comparison. Full-frame and mouth-detail inspection remain acceptance gates.

## Close-up source fixture

[Daniel speaking English](https://wikitongues.org/videos/daniel_20250704_eng/) is a
2025 Wikitongues oral-history video. The primary publisher specifies
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/); preserve attribution,
identify changes and share edited footage under the same licence. The
[Wikimedia copy](https://commons.wikimedia.org/wiki/File:Daniel_speaking_English.webm)
is 1080×1920 portrait with original speech. A 30-second source 5–35s excerpt is
available on the [authenticated source preview](https://sa-dev.agora.io/live-dub/review/daniel-source-20261230/).
It is a source fixture, without generated mouth or translation; it does not replace
the shared live Ben reference or accepted recordings.

Private preparation uses `.run/source-candidates/daniel-2025/first45.webm`, a stream
copy of the original's first 45 seconds, and H.264/AAC transcodes the 5–35s excerpt
without cropping or resizing. Seven independent CPU landmark checks at source
5, 10, 15, 20, 25, 30 and 35 seconds find a single face; median native mouth width is
about 200px. Checks, credit/licence and changes are recorded in the preview's
`provenance.json`. Video and landmarks stay out of Git/export.

The face is close, with natural expression and some head movement; facial stubble
also provides a useful lip-boundary test. Keep native source detail available to
appearance capture, and compare mesh/photo variants on identical output geometry,
poses, audio and resolution. The larger native crop alone is not proof of improved
synthesis. Downscaling the complete portrait into the live server's 640×360 landscape
input would lose much of that advantage; a measured face-region rendering experiment
is needed before adopting it as a live fixture.


## Controlled portrait comparisons

The [Daniel comparison gallery](https://sa-dev.agora.io/live-dub/review/daniel-appearance-20261230/)
provides encoded side-by-side videos: usual server mesh on the left, selected
experiment on the right. Full-face and fixed mouth-detail versions each contain one
shared French soundtrack; playback does not depend on synchronizing two players.
Selection pauses playback and never starts it. Matched PNG stills retain uncompressed
render pixels; the source photo bank and original English excerpt remain inspectable.
The source attribution and share-alike licence above apply to the edited footage.

The twelve selectable alternatives are colour-matched mesh, averaged interior colours,
softer interior contrast, progressive exterior skin, native-resolution neutral capture,
nearest mouth photos, blended lips with one interior, fitted lips with lighting,
automatic compatible-photo selection, learned opening range, 85% opening trim, and
native skin with fitted photos/lighting/opening fit. Photo modes remain hybrids over
the mesh, with a rigid photographed interior when compatible; they are not complete
photographic mouth replacement. Gaussian splats remain outside this experiment.

The fixture is normalized to 40 seconds at 30fps. All outputs use 540×960 geometry,
while evidence retains the 1080×1920 source. Eight admitted neutral observations
precede explicit learning at source 1–18s. The bank/material/range snapshot is frozen;
source 18–20s supplies only target-closure context, and evaluation uses source 20–33s
(390 frames). No held-out photograph or opening observation can enter the bank.
One cached, fully processed French A2C pose trace supplies every variant. Opening
experiments change only the configured amplitude, not the input track or clocks.

The French soundtrack uses a continuous Palabra Delta2 capture. Exact provider
utterance IDs and source timestamps organize parts into fixed source slots, with
bounded optional 1.3× duration fitting. The same ledger samples feed playback and
model preparation. An eight-second offset is removed from both review streams.
This offline scheduling preserves a complete passage across short pauses; it does
**not** validate the deployed streaming controller's live commitment deadlines.
Raw provider capture is private and reusable only with matching source/language/model
bindings; a retry need not incur another service call.

Preparation and export, inside the existing `mouth-live.slice`:

```bash
uv run python scripts/prepare_portrait_appearance.py \
  --source .run/source-candidates/daniel-2025/first45.webm \
  --cache .run/portrait-observations --observations-only
uv run python scripts/capture_portrait_translation.py \
  --source-cache .run/portrait-observations --cache .run/portrait-french
uv run python scripts/prepare_portrait_appearance.py \
  --source .run/source-candidates/daniel-2025/first45.webm --cache .run/portrait-french
uv run python scripts/replay_portrait_appearance.py \
  --cache .run/portrait-french --out .run/reviews/portrait-new-trial --photo-budget-ms 30
uv run python scripts/build_portrait_appearance_review.py \
  --cache .run/portrait-french --root .run/reviews/portrait-new-trial
```

Use a new output directory for completed trials. Private caches, source images,
provider captions, model files and generated media stay outside Git/export. The
portrait export is currently labelled for French and rejects other language caches.
Hashes bind source, observations, model input and animation processing. Native skin
capture is a default-off Python experiment which samples the same calibration image
before resize, using pixel-centre-correct coordinates; identity geometry is unchanged.
It is not exposed as a new live studio default. The offline photo budget is explicitly
30ms; the live default remains 12ms. Offline timing is not proof of live capacity.

The report distinguishes actual photo/interior usage, original-only frames, cost
latches and accepted skin revisions. Collection-only must match all baseline raw
hashes, geometry must agree, and each alternative must preserve pixels outside the
union of generated support. In this fixture, 16 source states were collected and no
progressive exterior update passed the gates. Every mode generated 343/390 frames;
47 frames retained the original because frontal registration was unavailable. This
is a limitation, not continuous replacement. Independent Soniox transcription of the
selected French track matched both provider-captioned sentences (26 words), with no
clipped samples; that is an audio-integrity check, not a translation-quality score.
Fable 5.2 passed the supplied code for experiment, without executing it or judging
video quality. Perceptual benefit still requires inspecting the comparisons.

The enlarged matched photo stills expose lip-edge seams and uneven boundaries in
nearest/blended/fitted modes. Native-resolution neutral capture changes fine skin
sampling but is not an established visual gain. Keep these findings visible rather
than promoting a photo mode as the new baseline; future selection/placement work
must improve the failing close-ups as well as full-face playback.


## Quiet calibration and current face boundary

The [motion comparison](https://sa-dev.agora.io/live-dub/review/daniel-motion-fix-20261231/)
keeps the previous mesh/photo recordings on the left and revised mesh-only trials on
the right. Per-frame labels identify generated mesh, photographed lips/interior and
original-only output. The soundtrack, processed articulation and full source framing
remain identical. The earlier gallery and accepted Ben recordings remain available.

`scripts/replay_portrait_motion.py` selects eight earlier quiet, closed-mouth samples
using `calibration_samples.quiet_neutral_samples`. Admission requires 250ms of
consecutive visual closure, a quiet 16kHz PCM window, sufficient mouth resolution and
the existing nose/frontal bound. Uniform candidate quantiles choose the samples;
held-out images never choose them. This tests a different closed-mouth reference instead of treating the first eight
closures as a sufficient identity estimate. Quiet closure is not proof of emotionally
neutral expression. The whole calibration is frozen before evaluation, not changed
during speech. This is an explicit prewarmed offline study, not a deployed live
identity-refresh policy or a guarantee for every speaker.

The second trial enables `PassiveMouth.current_face_boundary` only for direct
lower-face compositing. It intersects generated alpha with an inward-feathered current
cheek/jaw/upper-neck outline, after the existing jaw correction. It limits skin
placement without allowing source lips to articulate the rig. Source/generated
opaque-mouth guards still reject exposed regions; the view and registration gates
are unchanged. Pixels outside generated/jaw support must match the current source.
The switch defaults off and is not in the public session API. Unsupported non-direct
colour paths reject the boundary option rather than painting unchecked colour.

Run within `mouth-live.slice`, using the same bound cache and preserved previous run:

```bash
uv run python scripts/replay_portrait_motion.py \
  --cache .run/daniel-appearance-continuous-cache \
  --previous .run/reviews/daniel-appearance-20261230 \
  --out .run/reviews/daniel-motion-new-trial
```

Output includes separate quiet-calibration and boundary trials, fixed mouth crops,
matched stress frames and per-frame diagnostics. Photo reconstruction remains parked
while placement is assessed: the revised side contains no photo layer. Earlier
photo-mode switching is real and includes mesh fallback as well as original-only
frames; it must not be described as continuous photographic replacement. Current
silhouette limiting cannot reconstruct unseen skin or correct arbitrary 3D poses.


A separate **skin edge** option replaces only nearby unobserved atlas colour with
its nearest captured colour within the same connected skin UV region, bounded to
32 atlas texels. The neutral-render mouth core and other materials are excluded,
and colours are never taken from another disconnected UV island. A marker render identified
the visible cheek stripe as unobserved template colour. `extend_capture_edges` leaves
all observed texels and all observation counts unchanged; the report identifies
these colours as extrapolated, not new evidence or recovered texture. This removes
a specific template-colour artifact without claiming new anatomical skin detail.
The boundary and edge-fill options are separate from the quiet-reference control.

The renderer runs the original first-eight reference through the same harness and
requires raw equality against every preserved baseline frame. Source decoding is
sequential, each source frame is bound to its cached observation, and both shape and
material hashes must stay frozen. Per-frame localized/adaptive alpha is asserted
below the current boundary. Reports include actual changed-frame counts, calibration
width/corner metrics and sample spread, and mesh/original transitions during 6–8s.
The previously compressed photo movie is disclosed as such; texture-sharpness claims
cannot be based on its comparison with raw new renders. The diagnostic was designed
after viewing this clip and is not an independent population test.

The captured-colour upload uses the renderer's shared calibration upload routine,
with unchanged clipping, quantization, BGR order and row flip; its byte contract is
unit checked. A current boundary that cuts through the source mouth mask must refuse
the complete overlay, even when the unclipped atlas could cover it. Verification
counts must equal generated-frame counts for every boundary trial. Frame-edge
insetting conservatively retains a small original-pixel border on a cropped face.

The final diagnostic has 379/390 generated frames versus 343/390 in the preserved
baseline. During 6–8s it has 60/60 generated frames versus 33/60, with no mesh/original
transition inside that window. Eleven original-only frames remain at comparison 5.50–5.83s; this
is not full head-turn coverage. Quiet-reference, boundary and edge-fill trials share
frozen geometry; boundary alone leaves the material unchanged. The same-harness
initial control matches all 390 previous raw hashes. Fable 5.2's final text review
returned PASS FOR EXPERIMENT after upload, UV-domain and alpha/coverage safeguards
were checked; it did not evaluate images or execute tests. The marker probe and
matched video inspection establish a specific stripe fix, not general realism.
Incomplete reports are marked unverified; verification is set only after rendering
checks and encoded exports finish. Per-frame source comparisons count any changes
outside generated/jaw support and reject them.

The allowed skin UV domain includes front-facing model surface texels that the
neutral depth test omitted. `uv_screen_table(depth_test=False)` is used only to
bound extrapolation; capture keeps its depth-tested default. This domain never
becomes a source observation, and the mouth core remains excluded. It is needed
because an uncaptured template texel can become visible beside the cheek even when
the current image-space boundary is valid.


## Updating appearance keyframes

An appearance sample is source evidence; an accepted material keyframe is an atlas
state, separate from the fixed rig. The [keyframe experiment](appearance-keyframes.md)
adds an offline replay with growing time-synchronized source/material previews,
view-conditioned material reuse, actual blend weights and background-corroborated
illumination assessment. It retains the revised geometry, lip/interior core and
processed articulation. This is distinct from photographed-mouth reconstruction and
from the previous frozen comparison. Live defaults remain unchanged.
