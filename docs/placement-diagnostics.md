# Placement diagnostics and calibrated-size experiment

## Diagnosed threshold dropout

The fixed Ben replay returns the original source frame at source index 191, approximately 6.367s. The current lip width is 23.957px, below the calibrated 24px size gate, while the neutral calibrated width mapped by the rigid transform is 29.922px. Measured neighbouring lip widths are approximately 25.746px at frame 190 and 25.134px at 192; the wider sequence narrows and recovers gradually. Rigid-mapped neutral size remains around 29.8–30.1px. The trace is consistent with lip narrowing/noise crossing a physical-size gate while the head stays the same size; it is not evidence of a sudden camera-scale change.

The default-off `rigid_size_gate` compositor option uses frozen neutral mouth width multiplied by the same rigid similarity scale after eight calibration samples. `balanced_similarity` derives that scale solely from eye/nose anchors; source lips and jaw never participate. Acquisition continues using measured current width and the existing 30px threshold. Calibrated admission retains the physical 24px threshold, a measured contour resolution floor of 23px and a provisional measured/predicted ratio floor of 0.70. The conservative 23px bound avoids extrapolating the rule to untested 16–17px mouths. These are experiment guards, not validated population thresholds.

Frontal/nose, rigid residual, source-mouth support, generated-mouth/chin coverage and identity checks remain active. Articulation, source PTS, audio slots and head transforms are not smoothed or shifted. The option does not freeze or retain a face patch. It is available to the controlled replay, not the public Start API or hosted service configuration.

The paired single-cycle replay has 626 generated frames out of 626 versus 625/626 before. Only frame 191 changes replacement/reason state; all other replacement/reason states, actual renderer rigid transforms, pose weights and PCM match. The distinct `admitted_by_rigid_size` diagnostic is true only at frame 191. Raw output hashes also expose brief following-frame differences because admitting the extra observation updates the existing 80ms chin-residual filter. The gallery's raw PNG analysis reports those differences rather than claiming all later pixels are identical. This removes one size-threshold dropout in this fixture; it does not establish general wobble reduction or arbitrary-motion coverage. A constant23.9px threshold also admits this frame; the clip alone does not establish the calibrated rule as superior. Synthetic cases separately check that physical downscale still rejects when current lips are widened and an observed-width-only rule would admit.

The raw PNG comparison found following-frame differences through frame205: at most92 changed pixels in any following frame, maximum channel change4/255, and whole-frame mean absolute change below0.0002/255. These are measured minor settling effects in this fixture, not a universal bound. All raw output hashes outside the dropout/settling interval match. `--dump-frames` exports up to32 explicitly selected lossless diagnostic frames for this check.

## Known-transform measurement floor

`scripts/measure_placement_floor.py` applies known subpixel pan and modest pan/scale/roll to a supplied source still. Full detections occur every third frame; intermediate observations are independently recovered from at most three full detections, never chained. Yellow diagnostic anchors show known image-warp positions; green shows recovered rigid registration. The reference is the initial detection, not manually annotated anatomical ground truth. No jaw animation or renderer pose cache affects the recovered rigid transform.

On this 150-frame synthetic image sequence, p95 mean rigid-anchor error in original full-scene units was approximately 0.175px for the subpixel phase and 0.31px for pan/scale/roll. Extrapolated neutral mouth-point error is scored separately: p95 approximately 0.51px for exact detections and 0.52px for flow during pan/scale/roll. Exact and flow estimates were similar; no observation was missing. These are errors against known 2D transforms, not a live motion-lag, natural stationary jitter or 3D-head-turn result. The trace records observation kind, known/recovered transform, frame and 20fps pose bucket so later experiments can separate those effects.

Run inside `mouth-live.slice`:

```bash
uv run python scripts/measure_placement_floor.py \
  --source .run/reviews/ben2-20261219/source.mp4 \
  --out .run/reviews/ben2-progress-20261226

uv run python scripts/replay_visual_trial.py \
  --source .run/reviews/ben2-20261219/source.mp4 \
  --cache .run/appearance-lab --cycles 1 --variant placement \
  --out .run/reviews/ben2-placement-guarded-20261226
```

Unit checks cover mouth-independent scale, genuine downscale rejection, unchanged acquisition, collapsed contours, yaw/frontal rejection and similarity rotation/translation. Before expanding: test several identities and natural movement/occlusion, tune the contour sanity guard independently, and compare exact-to-flow transitions and motion lag. Do not add smoothing merely to lower a synthetic error metric or enable the candidate from received FPS alone.
