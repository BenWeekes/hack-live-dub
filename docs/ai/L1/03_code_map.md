# 03 Code Map

> Locate the module and owning documentation for a change.

## Runtime

| Area | Files |
| --- | --- |
| HTTP entry, auth, controls | `live_dub/live_server.py` |
| Supervision, synchronization, reports | `live_dub/live_session.py` |
| Channel/UID/token validation | `live_dub/channel.py` |
| Provider selection/adapters | `translation.py`, `live_translate.py`, `palabra_translate.py` |
| Shared translated audio and A2C | `source_slots.py`, `slotted_translation.py`, `pcm_ledger.py`, `live_audio.py`, `a2c52.py` |
| Process-owned full detections / independent current-frame recovery | `source_tracking.py`, `current_observation.py` |
| Calibration and composite | `passive_mouth.py`, `face_warp.py`, `face_reference.py`, `online_texture.py`, `passive_jaw.py`, `analytic_jaw.py` |
| Renderer and colour | `renderer.py`, `shaders.py`, `gpu_colour.py`, `colour709.py` |
| Standalone closed-mouth holds and silence gating | `continuity.py` |
| Guards and lifetime | `live_guard.py`, `limits.py` |
| Native connection/framing | `agora_transport.py`, `transport/agora/` |
| Page | `live_dub/web/index.html`, `app.js`, `style.css` |

Runtime module names above are relative to `live_dub/` unless a full path is shown.

## Supporting files

- `browser_tokens.py` brokers short-lived provider credentials; `web/browser-provider.js`
  owns an explicit browser-to-provider audio trial. [Trust and limits](../../browser-provider-tokens.md).
- `web/browser-replay.js` aligns selected prerecorded audio to unchanged video playback.
  `web/browser-materials.js` records bounded source-mouth colour observations and history.
  [Mouth owner](../../browser-mouth-composite.md).

- `web/browser-mouth.js` also owns reference-atlas material masks and `OpeningProfile`;
  `browser-materials.js` supplies explicit best/average palette targets and transitions.
  `build_browser_mouth_style_review.py` checks actual GPU readbacks and exports the
  separate material/opening comparison. [Scope](../../browser-mouth-composite.md).

- `web/browser-tracker.js` owns full-frame detail choices and same-frame face-crop
  refinement. `check_browser_tracking.cjs` compares known-warp consistency;
  `check_browser_face_quality.cjs` produces matched source-time renderer regressions.
  [Tracking owner](../../browser-tracking.md).


- `web/browser-mouth.js`: local canonical mesh, averaged calibration atlas, median
  identity fit, inverse-map composite and bounded jaw warp. `prepare_browser_mouth.py`
  and `check_browser_mouth.cjs` in `scripts/` prepare/check the reference demo without
  proprietary weights. [Mouth owner](../../browser-mouth-composite.md).

- `web/browser-test.html`, `browser-test.js`, `browser-tracker.js`, `browser-audio.js`
  and `browser-model.js`: explicit-start client-only stage diagnostic, report and
  optional local model benchmark. `scripts/check_browser_pipeline.cjs` checks its
  browser lifetime. [Diagnostic owner](../../browser-pipeline-test.md).

- `web/browser-appearance.js` owns the local registered exterior-texture preview and
  bounded history tab, seeded from admitted calibration images with separate checks
  for later updates. `scripts/check_browser_appearance.cjs` checks its canvas/UI
  behavior using a synthetic fixture. [Scope and quality limits](../../browser-pipeline-test.md#appearance-history-tab).

- `live_dub/video_recovery.py`: identity-scoped last valid frame/face patch and selectable original/overlay/frame holds; [runtime design](../../design.md) owns policy and diagnostics.

- `scripts/analyse_recording.py`: opt-in full-frame checks and independent Soniox transcription of final received audio; private reports stay beside the recording. See [validation](../../validation.md).

- `live_dub/focused_compositor.py`: internal tracking-region enlargement and matte restoration to the full camera frame.
- `tests/`: Python lifecycle, HTTP, provider, geometry and synchronization checks.
- `transport/agora/*_test.go`: native framing, normalization, rate admission and validation.
- `scripts/run_media_trial.py`: opt-in native Agora publication/recording and authenticated review summaries.
- `scripts/`: pinned SDK setup, bridge build, public landmark download and export audit.
- `deploy/`: service, shared resource slice and nginx templates.
- `EXTRACTION.json`: declared source provenance and allowed reference assets.
- `submission/`: team fields, recording guide and explicitly reviewed demo.
- `scripts/build_pitch.py`: portable single-file HTML presentation export.
- `uv.lock`: independent pinned Python environment.

## Related Deep Dives

- [Runtime module ownership](../../design.md)
- [Included material and exclusions](../../scope.md)

`live_dub/speech_rate.py` wraps the external Rubber Band C API for optional Gemini duration fitting. `source_slots.py` owns fitting decisions and bounded per-utterance speed evidence before immutable ledger commitment. `scripts/build_demo_video.py` assembles the private narrated walkthrough from cached speech, slides and selected native recordings.

[Next-phase experiment plan](../../next-phase-plan.md) owns proposed browser execution, progressive mouth appearance and placement diagnostics. It describes gated future work, not currently available runtime features.

`progressive_appearance.py` owns default-off bounded exterior-material learning and motion admission; `appearance_worker.py` owns the single CPU job and revision guards, and `source_activity.py` owns source-time quiet evidence. `scripts/prepare_visual_replay.py`, `replay_visual_trial.py`, `build_visual_review.py` and `build_appearance_frames.py` prepare cached evidence, render controlled variants and export matched comparisons. [Experiment owner](../../progressive-appearance.md).

`placement.py` owns the default-off calibrated-size check; `scripts/measure_placement_floor.py` scores known 2D warps. [Placement owner](../../placement-diagnostics.md). `replay_evidence.py` provides experiment input/audio bindings and photometric regions.

`web/browser-lab.html` and `browser-lab.js` implement a local-only WebGL2 render replay. `scripts/export_browser_render_lab.py`, `check_browser_render.cjs` and `check_browser_parity.py` prepare/check it. [Browser owner](../../browser-render-replay.md). `scripts/measure_appearance_headroom.py`, `build_interior_diagnostic.py` and `build_progress_review.py` produce diagnostics and the authenticated progress gallery; they do not enable live experiments.

- `web/browser-mouth-bank.js`: local real-mouth patch capture, earlier-state selection,
  fixed-topology GPU image blending and bounded lighting. `check_browser_mouth_bank.cjs`
  and `build_browser_mouth_bank_review.py` own the frozen-bank four-way comparison.
  [Image-bank design](../../browser-mouth-bank.md).

- `reference_source.py`: isolated, fixed encoded Agora source publisher owned by the
  live session. [Reference workflow](../../server-reference.md).
- `prepare_browser_baseline.py`, `check_browser_regression.cjs`,
  `replay_browser_regression.cjs` and `build_browser_regression_review.py`: pinned
  visual baseline and identical-input GPU boundary/interior checks.

- `appearance_history.py`: bounded private native source and neutral-render previews,
  generation checks and image-free metadata. `mouth_evidence.py` owns the 24-state bank;
  `mouth_lab.py` owns rig bindings, frozen evidence and gates; `mouth_photo_gpu.py` owns
  final-frame placement, with `mouth_photo.py` as CPU reference. `mouth_material.py`
  and `appearance_settings.py` own colour targets and controls.
  [Server lab](../../server-mouth-lab.md).


- `prepare_portrait_appearance.py`, `capture_portrait_translation.py`,
  `replay_portrait_appearance.py` and `build_portrait_appearance_review.py` in `scripts/`
  own the bound portrait fixture, reusable private provider capture, frozen renderer
  variants and encoded paired gallery. `web/review-player.js` handles passive selection.
  [Workflow and limits](../../server-mouth-lab.md#controlled-portrait-comparisons).


- `calibration_samples.py` selects earlier quiet closed-mouth observations for the
  opt-in `scripts/replay_portrait_motion.py` trial and bounds nearest captured-colour
  extension to connected allowed skin UV regions. `face_warp.current_lower_support`
  bounds direct generated skin to the current jaw-corrected outline.
  [Scope and defaults](../../server-mouth-lab.md#quiet-calibration-and-current-face-boundary).


- `appearance_keyframes.py` owns bounded packed skin states, source admission,
  selection hysteresis and scene/camera lighting assessment.
  `scripts/replay_appearance_keyframes.py` renders controls; `build_keyframes_review.py`
  encodes pairs and playback events. `web/review-player.js` shows causal sample history
  and actual applied weights. [Owner and limits](../../appearance-keyframes.md).

- `scripts/build_mask_watch.py` exports one verified video with a vertical history column through `review-player.js`; [watch scope](../../appearance-keyframes.md#simple-playback-and-next-matching-work). `scripts/check_mask_watch.cjs` is its short opt-in browser check.
