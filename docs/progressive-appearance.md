# Progressive appearance and paired visual replays

## Current scope

The separate [browser appearance-history diagnostic](browser-pipeline-test.md#appearance-history-tab)
collects locally registered exterior texture candidates and exposes bounded revisions
for before/after inspection. It uses visual gates only. A default-off option can apply
an exterior candidate to the [browser mouth prototype](browser-mouth-composite.md) on
a later frame; this does not replace the native experiment's source-audio quiet,
identity or activation guards. Candidate pixel changes are not a demonstrated gain.

This is a default-off experiment, available in the controlled replay harness and as an explicit reference-only
`appearance_mode: progressive_skin` Start option. Baseline remains the default. It refines calibrated exterior skin texels; the lip core and inner-lip seam are protected. It does not reconstruct teeth, train a person-specific model or change identity geometry. Accepted live recordings and the submission presentation remain untouched. The separate interior trial changes existing cavity-fill/tooth-highlight material settings only.

`progressive_appearance.py` owns the bounded linear-colour statistics and source-time motion gate. `PassiveMouth.refine_appearance` samples the current admitted source frame after rendering; a new material revision can affect only later frames. `PassiveCompositor` defaults the option off and requires explicit source-audio quiet context. Unknown context rejects learning. The operator-only `--progressive-appearance` CLI flag can supply source-time quiet context in a controlled live experiment; the hosted reference selector can explicitly enable it for that session. Camera/channel
Start requests cannot enable the experiment.

## Sampling and identity

- Initial neutral reference/shape remains the existing eight-sample calibration. Geometry, anchor shape, sample count and patch identity remain frozen during refinement.
- Source audio, not translated output speech, supplies the quiet gate. The lab uses a 33ms original-audio RMS threshold of 160 plus a sustained natural closure/motion dwell; it is not semantic VAD.
- A bounded 150–300ms source-time trend measures aligned cheek/rigid-anchor movement, avoiding single-frame derivative noise. Learning requires closed mouth, low cheek-expression deviation and registration residual, sufficient sharpness and 250ms eligible dwell. Attempts are capped at 2Hz before expensive UV remapping.
- Only calibrated, visible texels enter the atlas. Inner-lip seam, moving lip core and locally deforming areas are excluded. Skin anchors must retain majority coverage; clipped/dark samples and large/incoherent colour changes are rejected.
- Small global exposure gain is estimated against the initial skin baseline, then removed before updating identity colour. This is a conservative normalization, not a full current-frame relighting solution. Pose-dependent shading or subtle expression can still enter; a dedicated pose/illumination model and richer occlusion tests remain gates before live rollout.
- Updates use linear colour, at most two sRGB levels per attempt, with total drift capped at ±12 sRGB levels and ±0.035 linear from the original reference. Bounded statistics replace an image collection; no image dataset is accumulated.
- Clear scene clears the atlas learner and motion history. Tracking loss or unknown/speaking source pauses sampling without clearing calibration. Loop boundaries in the replay reset dwell/motion evidence, retaining identity statistics.
- A single bounded CPU material worker receives one copied source observation at a time. It owns atlas statistics while busy; the render owner applies sparse changed texels and re-renders the cached pose with its existing weights, avoiding an extra articulation sample. No GL operation leaves the render owner. Generation and identity checks discard obsolete work, and source-time checks prevent application to the sampled frame or an earlier frame. Neutral caches are invalidated only for applied revisions. A worker failure disables sampling until explicit Clear scene. Initialization still requires warm-up; this is not a live deadline guarantee.
- The experimental live quiet timeline retains only bounded 10ms RMS decisions, stamped with the shared media clock before translator cursor smoothing and queried against the original source sample clock over a complete preceding 250ms window. It does not retain audio or infer silence across missing/overlapping packets. Received-while-muted blocks remain unknown after unmute. Missing context and currently muted input refuse sampling. Tracking and articulation clocks keep their existing roles; appearance has a separate explicit source-time argument.
- Media-clock re-anchors clear quiet evidence. Repaired video timestamps, clock disagreements, source/SDK skew beyond 100ms refuse persistent learning. Flow-derived observations
never supply persistent texture samples. Verified quiet flow frames skip sampling
without resetting dwell; full detections at gaps up to 150ms own the observations.
Longer full-observation gaps, speech and unknown context reset the dwell. Per-session `appearance_source_quiet`, `appearance_source_speech` and `appearance_source_unknown` counters expose whether usable context exists. These conservative clock checks can make learning inert; do not relax them without a paced source-clock test.

## Controlled comparison workflow

Use the locked environment (`uv sync --frozen`) and run all workers inside the existing two-core `mouth-live.slice`. No provider calls are made. The supplied normalized source must be full-frame 640×360 at 30fps, at most 40s. The external A2C model remains at its authorized private path from `.env`; no model is copied.

```bash
uv run python scripts/prepare_visual_replay.py \
  --source .run/reviews/ben2-20261219/source.mp4 \
  --source-audio ~/ben2.mov \
  --translated .run/reviews/ben2-20261219/buffer6-fit15-palabra-fr.mp4 \
  --cache .run/appearance-lab

uv run python scripts/replay_visual_trial.py \
  --source .run/reviews/ben2-20261219/source.mp4 \
  --cache .run/appearance-lab --cycles 3 \
  --variant baseline --out .run/reviews/ben2-appearance-20261226
```

Repeat the replay with `--variant progressive` and `--variant interior`, sequentially. Build the short comparison page with:

```bash
uv run python scripts/build_visual_review.py \
  --out .run/reviews/ben2-appearance-20261226
```

The cache manifest binds source, task, observation arrays and PCM. Mark caches bind body PCM, model, frontend code and padding parameters; shared audio filenames bind PCM content. Original video/audio clock and frame size/rate are checked. Warm-up uses 12 clones of source frame zero (400ms) with 19,200 zero PCM samples. This defines the same frame-zero neutral reference in every variant, not eight independent captures. Model input includes that padding and trailing lookahead; body PCM is the common soundtrack. The complete model input has its own hash.

The source is repeated, not replaced with invented observations. Comparing a later pass tests bounded accumulation toward the same source observation; it does not establish improvement over a longer natural call. The progressive comparison builder refuses a result with zero accepted updates. Frames, poses, PCM and rigid-transform traces support pairing checks; visual naturalness still requires human A/B review.

Each page clip is ten seconds. The top row preserves the whole camera scene, with before/candidate alongside; the bottom row is an explicitly labeled detail crop. The same audio is used once. Posters load passively, playback pauses other clips, and the page retains the existing site login. Full replays and private diagnostics remain ignored. Separately encoded clips can differ due to compression; do not treat MP4 pixel differences as raw renderer accuracy measurements.

For inspectable stills, run `uv run python scripts/build_appearance_frames.py --out .run/reviews/ben2-appearance-20261226` inside the same slice. The authenticated `frames.html` page exports matched decoded frames with enlarged lower-face crops, a same-position before/candidate toggle and full-frame context. It ranks the three largest regional pixel changes per trial, at least 2.5 seconds apart; this is change selection, not a naturalness or improvement score. No sharpening, contrast boost or generated detail is applied. PNG export avoids further compression but cannot undo the MP4 encoding. The measured strongest-frame regional changes are approximately 1.9–2.2 sRGB levels out of 255, with zero change in the sampled background region. This does not establish a perceptual improvement.

The source mouth is only about 27 pixels wide in the normalized full scene. Repeating the same short input supplies little independent learning evidence. A stronger next fixture is a longer, closer natural recording with several quiet, closed-mouth pauses, mild head turns and controlled lighting variation; reserve later observations for evaluation. Retain the existing clip as a regression case rather than magnifying tiny differences into a quality claim.

## Headroom and interior diagnostics

`scripts/measure_appearance_headroom.py` enumerates quiet/closed opportunities before learning, using the complete preceding 250ms of original-source audio and a fixed lip-gap gate. This is an opportunity screen, not the complete motion/expression/admission gate. The Ben clip contains one sustained window, frames 8–18 (0.367s), plus two windows shorter than 0.14s. It cannot provide four separated sustained windows for a useful adaptation/held-out split. That screen is a predeclared heuristic, not a statistical power guarantee; do not loosen it or reuse a repeated observation as independent evaluation. The additional motion/dwell requirements can make the stricter live experiment accept no update on this short clip.

Decoded baseline/source differences in the screened cheek/chin regions average approximately 5–6 sRGB levels per channel. The headroom report includes an untouched forehead codec/control region and actual opaque composite fraction for each sampled region, plus source-audio quiet/speech/unknown counts. Initial audio context is intentionally unknown until the full preceding window exists. It verifies source/cache hashes, frame mapping, shape and counts before sampling. Differences include rendering, warping and separate MP4 compression; they are photometric mismatch, not naturalness or a guaranteed amount of correctable error. A small short-source error cannot justify more aggressive identity drift. No perceptual exterior improvement is established.

The forehead control averages approximately2.32/255, demonstrating a nonzero untouched-region floor; do not subtract it as a universal codec error. Composite support was saved for17 of18 screened frames; missing support remains explicitly unknown and is excluded only from the support average, not silently counted as opaque.

`scripts/build_interior_diagnostic.py` renders three fixed recorded poses with baseline, midpoint and candidate cavity-fill/tooth-highlight settings. Identical geometry and articulation isolate material changes in enlarged canonical mouth crops. A separate native-detail crop from the supplied original VFR recording is a visual reference at the selected source time; its articulation and anatomy differ, and it is not a pixel target or a segmented teeth sample. Crop luma quantiles include lips and nearby skin. The diagnostic neither personalizes teeth nor chooses the lightest variant as the best.

Both scripts require explicit source/cache/output paths and run inside `mouth-live.slice`. Their results and images are served in the separate [progress gallery](https://sa-dev.agora.io/live-dub/review/ben2-progress-20261226/), while the first appearance comparisons remain preserved. Next appearance work needs independent neutral observations, controlled light/occlusion negatives and a higher-detail source path with pixel-scale thresholds audited. The native original is variable frame rate; associate high-detail samples by source PTS, rather than treating original and normalized frame indices as interchangeable.

The gallery presents four workstreams: placement, browser integration, mouth interior and exterior skin. The synthetic moved-still clip is nested under Placement and labelled as a tracking-error control; it is not an appearance or learning demonstration. Interior material alternatives are shown directly, while exterior refinement explicitly reports that no visible gain is established. Use the gallery builder's `--page-only` option to update this explanation without regenerating shared movies/posters; HTML replacement is atomic.

## First measured trial and next gates

[The first review page](https://sa-dev.agora.io/live-dub/review/ben2-appearance-20261226/) compares cavity lighting and progressive exterior refinement. Three repetitions of the 20.867s source total 62.6s. Three accepted updates use source frame 13 on each pass: repeated evidence, not independent observations. Geometry and every applied mouth-pose weight match the baseline, and all full-variant AAC packet hashes/timestamps match.

These are bounded steps toward an observation, not convergence. Maximum stored drift was 5.916 sRGB levels / 0.02723 linear. The first experiment is deliberately subtle and makes no verified naturalness or lip-sync improvement claim. Original-only frames are source frame 191 on all three passes, for the same frontal-registration rejection; replacement and reason sequences match per frame. Selected source seconds 8–18 avoid that shared fallback and retain continuous generated replacement throughout the comparison excerpts.

The synchronous reference trial reached 445.6ms render-owner work (483.7ms in an earlier run). Sparse CPU work reduced a subsequent maximum to 158.1ms; moving CPU sampling/statistics to the bounded worker produced a paired three-cycle body measurement of 6.65ms median, 8.60ms p95, 10.28ms p99 and 15.81ms maximum. It retained the same three accepted observations and identical per-frame source, rigid transforms, articulation weights and replacement/reason sequence. Sparse projection rounding changed the observed texel count by one (61,791); it is not a bit-identical material result. Initialization occurs in excluded warm-up, so these body measurements do not characterize startup. These are shared-host offline replay measurements, not paced live capacity or client-device performance.

Learning remains off by default. Before promoting it beyond the explicit reference trial: validate source-PTS quiet association, worker scheduling and identity/revision guards in a paced native trial; characterize startup; add richer pose/occlusion and held-out appearance validation; and establish a perceptual benefit. Longer natural footage and movement are needed for useful progression and placement tests. The browser work remains governed by [the next-phase plan](next-phase-plan.md).

The post-hardening three-cycle repeat retained the same three updates and capped drift, with a 17.81ms body maximum under the shared slice. Worker completion determines material activation frames, so the harness does not claim deterministic activation timing; source, geometry and pose inputs remain fixed. New replay reports separately record total startup and warm-up render costs: one cached single-cycle trial measured 6.28s startup, a 317.53ms warm-up render maximum and a 16.66ms body maximum. This does not remove the pre-warming requirement. The initial worker review identified clock regression, repeated failed preparation and audio-context risks; the experiment now invalidates regressed tickets and disables learning until Clear scene, latches failed preparation, preserves paused dwell across pending work and retains muted source context as unknown. The wrapper forwards experimental clock keywords and OpenCV remains capped to one thread.

Fable 5.2 reviewed the code twice. The follow-up found no blocker to default-off experimental code or these controlled comparisons, while explicitly withholding live/visual-quality approval. Its drift, calibrated-mask, cache, motion-gate, pose-sampling and valid-denominator findings were addressed. Remaining limitations above are retained, rather than recast as passing evidence.

The separate worker review and follow-up confirmed no remaining blocker to landing the default-off worker in the code supplied. It did not run tests, assess visual quality or approve live deployment. Additional review cautions led to conservative source-clock/flow rejection, quiet-context counters, owner-error latching and explicit one-byte GL upload alignment. The paced native integration remains unvalidated; the hosted service is not enabled by these reviews.

## Hosted material history

The [server reference lab](server-reference.md#appearance-lab) records at most 48
combined source-photo and neutral canonical renderer previews per session. Material
previews are recorded once per identity/applied revision.
The initial image is calibrated render material, not a source observation. New images
require a genuinely applied skin revision and an available neutral render cache.
JPEGs stay in private session storage with authenticated fixed-index and scene-generation access. The page
keeps up to 48 loaded images across runs; Clear history affects only the display.
No teeth/interior reconstruction is implied, and zero revisions is not an improvement.

The [server mouth lab](server-mouth-lab.md) now combines this protected exterior
experiment with independent open/closed photo capture, interior colour matching,
photo placement and freeze controls. Source-photo history does not mean exterior
material was updated. Baseline can collect without applying any changes.
