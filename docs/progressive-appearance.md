# Progressive appearance and paired visual replays

## Current scope

This is a default-off experiment, exposed to the controlled replay harness rather than the public Start API. It refines calibrated exterior skin texels; the lip core and inner-lip seam are protected. It does not reconstruct teeth, train a person-specific model or change identity geometry. Accepted live recordings and the submission presentation remain untouched. The separate interior trial changes existing cavity-fill/tooth-highlight material settings only.

`progressive_appearance.py` owns the bounded linear-colour statistics and source-time motion gate. `PassiveMouth.refine_appearance` samples the current admitted source frame after rendering; a new material revision can affect only later frames. `PassiveCompositor` defaults the option off and requires explicit source-audio quiet context. Unknown context rejects learning. Public live sessions do not supply it or enable this flag.

## Sampling and identity

- Initial neutral reference/shape remains the existing eight-sample calibration. Geometry, anchor shape, sample count and patch identity remain frozen during refinement.
- Source audio, not translated output speech, supplies the quiet gate. The lab uses a 33ms original-audio RMS threshold of 160 plus a sustained natural closure/motion dwell; it is not semantic VAD.
- A bounded 150–300ms source-time trend measures aligned cheek/rigid-anchor movement, avoiding single-frame derivative noise. Learning requires closed mouth, low cheek-expression deviation and registration residual, sufficient sharpness and 250ms eligible dwell. Attempts are capped at 2Hz before expensive UV remapping.
- Only calibrated, visible texels enter the atlas. Inner-lip seam, moving lip core and locally deforming areas are excluded. Skin anchors must retain majority coverage; clipped/dark samples and large/incoherent colour changes are rejected.
- Small global exposure gain is estimated against the initial skin baseline, then removed before updating identity colour. This is a conservative normalization, not a full current-frame relighting solution. Pose-dependent shading or subtle expression can still enter; a dedicated pose/illumination model and richer occlusion tests remain gates before live rollout.
- Updates use linear colour, at most two sRGB levels per attempt, with total drift capped at ±12 sRGB levels and ±0.035 linear from the original reference. Bounded statistics replace an image collection; no image dataset is accumulated.
- Clear scene clears the atlas learner and motion history. Tracking loss or unknown/speaking source pauses sampling without clearing calibration. Loop boundaries in the replay reset dwell/motion evidence, retaining identity statistics.
- Texture upload re-renders the cached pose with its existing weights, avoiding an extra articulation sample. Neutral caches are invalidated. This is still synchronous render-owner work and is not deadline-safe at current worst-case cost.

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

## First measured trial and next gates

[The first review page](https://sa-dev.agora.io/live-dub/review/ben2-appearance-20261226/) compares cavity lighting and progressive exterior refinement. Three repetitions of the 20.867s source total 62.6s. Three accepted updates use source frame 13 on each pass: repeated evidence, not independent observations. Geometry and every applied mouth-pose weight match the baseline, and all full-variant AAC packet hashes/timestamps match.

These are bounded steps toward an observation, not convergence. Maximum stored drift was 5.916 sRGB levels / 0.02723 linear. The first experiment is deliberately subtle and makes no verified naturalness or lip-sync improvement claim. Original-only frames are source frame 191 on all three passes, for the same frontal-registration rejection; replacement and reason sequences match per frame. Selected source seconds 8–18 avoid that shared fallback and retain continuous generated replacement throughout the comparison excerpts.

Typical local render-owner work was around 6–9ms, but material application reached 445.6ms in the final paired run (483.7ms in an earlier run). These are shared-host offline replay measurements, not live throughput or client-device performance. Learning remains off in the live service. Before enabling it: move/budget heavy work, validate source-PTS quiet association and identity/revision guards in a native trial, add richer pose/occlusion and held-out appearance validation, and obtain human preference on the clips. Longer natural footage and movement are needed for useful progression and placement tests. The browser work remains governed by [the next-phase plan](next-phase-plan.md).

Fable 5.2 reviewed the code twice. The follow-up found no blocker to default-off experimental code or these controlled comparisons, while explicitly withholding live/visual-quality approval. Its drift, calibrated-mask, cache, motion-gate, pose-sampling and valid-denominator findings were addressed. Remaining limitations above are retained, rather than recast as passing evidence.
