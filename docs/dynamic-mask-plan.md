# Dynamic mask matching and simple playback

## Goal and delivery boundary

A single full-frame video with a vertical mask-history column on the right is the
primary review view. History follows the played source timestamp and identifies
captured samples versus actually applied material. The earlier paired comparisons
remain available for diagnostics. Page load never starts playback or media capture.

The watch page is a simpler presentation of the existing verified keyframe recording;
it does not claim new dynamic lighting, cheek registration or live ingest analysis.
The changes below are the next rendering experiment, subject to their validation gates.
Browser rendering work remains parked. No shared driver/firmware changes are part of
this plan; software replay is labelled and cannot prove live processing capacity.

## Diagnosis and current timing

The current calibrated identity is placed with a rigid similarity transform. At
review 13s (Daniel source 33s), the tracked viewer-left cheek landmark is around
x=135.8, while the transformed calibrated cheek is around x=156.1 at 540px width.
The resulting inset is about 20px. The opposite side is outside the tracked outline
and gets clipped. `current_lower_support` limits paint to the face but cannot expand
or register an undersized/misaligned side. Stretching the whole mouth or dilating
alpha alone would move articulation or expose invalid texture; neither is a fix.
Outside alpha the original cheek is valid skin, so measure visible seam/motion rather
than treating every uncovered skin pixel as a hole. Log yaw and per-side residuals
through 12–14s; a perspective error affecting the central mouth requires separate
pose/registration work and cannot be declared fixed by hiding its outer edge.

The existing keyframe replay observes source pixels after rendering that source
frame and only permits application to a later sequence. Quiet/stable closure takes
250ms before capture; attempts are limited to 1Hz. Selection waits for a better
view/light match for 400ms, then crossfades over 600ms. These are policy delays,
not measured extraction/UV-upload costs. In the verified fixture, two typical samples
first contribute after 0.467s and reach full weight after 1.067s/1.333s; one later
lighting sample first contributes after 1.9s. A capture may never be selected.

The reference live source has an eight-second video delay; other source/provider
settings use their configured fixed delay. Appearance currently consumes the delayed
render owner's source frame, so it does not exploit the ingest-to-display interval.
Adding a buffer does not establish enough sustained processing throughput.

The watch history uses exported, verified per-source-frame weights and capture
metadata, indexed by video media time plus the 20s source offset. It does not infer
application from the bounded capture/select event list. No eviction or fade-completion
event is assumed; reported frame weights and resident IDs determine actual use.

## 1. Analyse before delayed presentation

Create a bounded ingest-side appearance job carrying source sequence/PTS, session
clock generation and explicit identity revision. Sample only authorized current
source frames with reliable original timestamps and known source-audio context.
A job for source time t must finish before rendering that same frame at t + D minus
render headroom. Discard obsolete, foreign-generation and missed-deadline jobs; do
not increase D, move video PTS or accumulate an unbounded queue to hide misses.

Future frames may confirm a decision, but never supply its picture pixels. Keep
this preparation path in a separate class; do not weaken `AppearanceKeyframes.capture`
or its strict earlier-sequence selection contract for the current replay.

Separate "observed on ingest" from "presented". The current after-render capture guard
must remain intact for the existing replay and be replaced only by a distinct,
tested ingest-preparation contract. A same-frame prepared observation may inform
that frame's material; photos from source times later than the presented frame may
not. Bind each output to its exact appearance/light snapshot so later captures cannot
mutate already prepared frames or cause a lighting change to appear early.

The delay hides analysis and decision time, not every visible policy duration. Keep
the 250ms quiet/closure gate for slow identity learning; fast light correction must
not depend on it. Within available lookahead, 400ms persistence can confirm an older
compatible material choice before presentation. A 600ms identity-material crossfade
may remain within one lighting epoch; it must not delay correction of an abrupt
illumination boundary. Do not automatically centre a fade across that boundary.

Before a live claim, measure arrival-to-analysis completion, preparation-to-render
submission, texture application and final presented PTS on a healthy renderer. Report
p50/p95/max, deadline misses, queue occupancy, generated/original/held coverage and
source/audio sync. Offline source-time dwell values are not compute benchmarks.

## 2. Match lighting per source frame

Separate slow identity-texture learning from fast illumination. Quiet closed-mouth
samples may refine exterior identity colour; a lamp/exposure change must not wait
for the next quiet capture to adjust current rendered lighting.

Start with bounded per-side RGB gains, not an arbitrary spatial lighting model.
Explicitly convert source/render sRGB values with the standard piecewise sRGB transfer
function before gain estimation and convert back after shading. Existing 8-bit log
ratios classify scene change; they do not implement linear-light correction. Richer
gradients require additional registered regions and separate validation.

Use robust, registered left/right skin regions from source t and the corresponding
rendered material to estimate bounded linear-colour illumination. Require adequate
unoccluded skin evidence and reject clipping, insufficient coverage or inconsistent
changes. Unknown/occluded evidence retains the last supported estimate with an
explicit status. A scene/background monitor corroborates changes but is not required
for a supported local face-light correction. Distinguish local shading from a global
scene event. Freeze identity geometry and keep albedo learning from accumulating
per-frame light changes.

Source-time lookahead may validate persistence only when a resulting correction is
still attached to its correct source frame/lighting boundary. Record both candidate
onset PTS and later confirmation PTS; use confirmed onset as the rendering boundary.
The current lighting watch records confirmation time about 500ms after onset and
must not be reused as though that timestamp marked the source change. Smooth noise within
an illumination epoch; never smear a known abrupt change backwards into frames from
the old lighting. Exposure and white balance may be indistinguishable from lamp
changes. Match spatial gradients and seam colour; global gain alone is insufficient
for directional lighting.

Interior colour needs its own material model: accepted open-mouth observations inform
teeth, tissue and cavity bases independently of skin. Apply current-frame illumination
with retained depth/occlusion shading. Do not multiply every material by skin brightness,
copy source lip motion, invent visible teeth, or paste the current source mouth into
translated articulation. If anatomy is unseen, retain the supported generic material
and label the estimate. More delay cannot reveal a mouth interior hidden at that time.

## 3. Register the outer cheeks to the current outline

First include a rigid-placement control with colour matching and a wider supported
skin feather, without a warp. Compare it with the proposed warp: outline expansion
alone is not evidence that texture/perspective is correct.

Keep the calibrated identity, translated audio/mixer and central articulated mouth
fixed. Test a bounded outer-skin inverse warp driven by the current tracked cheek/jaw
outline, with a protected oral region. Do not shift or scale the whole face to fill
the left-side gap. Use jaw-corrected boundary coordinates where appropriate; do not
transfer original speech/jaw motion into the translated central region.

Use eye span as the new warp/feather scale rather than current English lip width.
Initial trial limits: displacement <=0.10 eye span, local singular values 0.8–1.25,
positive triangle orientation, and no invalid sample under opaque alpha. These are
conservative experiment bounds; 13s may exceed them. A rejected optional cheek warp
retains the already valid rigid composite; only failure of existing base-mouth
guards returns the original. Do not relax bounds just to force a favourable frame.

Compose this registration with the existing colour inverse map to avoid repeated
resampling. Alpha, colour validity and source/generated mouth coverage guards must
refer to the same map. Audit affine-only paths explicitly: `warp_mask`/`warpAffine`,
`frame_points`, `generated_coverage` and `_direct_composite` inverse sampling. Sample
alpha through the composed inverse map, and assert exactly zero displacement over
the dilated source/translated mouth core and source mask. Reject folded triangles, unsupported/occluded texels, excessive
stretch, bad views and unknown geometry. Preserve current original pixels outside
valid generated/jaw support. An outline is a geometric boundary, not a semantic
skin/occlusion mask. Retain explicit original fallback on failed coverage.

Measure left/right coverage at several cheek heights, seam colour and temporal edge
motion around 12–14s and 6–8s. Add known-warp/rolled-face synthetic checks, jaw and
mouth-core invariance, invalid-domain/fold/occlusion failures and full-frame protected
pixel checks. Review raw stills and clips; increased alpha coverage is not proof of
anatomical correctness or a visually better result.

## Execution and gates

1. Deliver the single-video watch page and review current timing/coverage code.
2. Prototype outer-cheek registration on the unchanged audio/pose trace. Keep the
   accepted recordings; export a new trial, with matched stress-frame stills.
3. Prototype timestamp-bound illumination independently, using natural light plus
   labelled abrupt and gradual scene changes, head turns and local occlusion.
4. Combine only after each isolated trial preserves motion, protected pixels and
   source/audio clocks. Add material-specific interior matching after exterior
   illumination is validated. Benchmark ingest preparation separately before live use.

All workers, Chrome and encoders join the existing two-core `mouth-live.slice`.
Keep source photos, raw media, poses, trained assets and review transcripts in private
ignored runtime storage. Update owning implementation docs and L1 summaries with
actual narrower results; a reviewed plan is not a deployed feature or quality pass.

## Review status

Fable 5.2 returned **PASS AS EXPERIMENT PLAN** after reading the plan and current
keyframe/warp code. Its corrections are requirements above: diagnose seam versus
coverage and perspective, compare a no-warp feather control, specify bounded
speech-invariant registration and rigid fallback, separate lookahead decisions from
pixel causality, distinguish onset from confirmation, audit all affine mapping paths,
and use verified frame-weight history. This was a text review; it did not run code or
validate the source fixture measurements. The watch implementation receives a separate
code review and browser/media checks.

Fable's follow-up returned **PASS AS EXPERIMENT PLAN** and **PASS FOR WATCH CODE**.
It closed the optional-player seek and stale-verification blockers. The watch exporter
stages all media/posters, validates timestamps and payloads, hides an in-progress
page and writes success verification last. Input hashes bind parsed snapshots; card
hashes are recorded evidence, not independent validation of source photography.
The watch output is a lossy viewing encode of existing raw render frames, not a
newly rendered matching result. Source imagery, timeline and playback checks remain
separate from visual-quality approval.
