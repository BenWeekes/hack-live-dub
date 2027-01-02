# 05 Workflows

> Make a change, validate it and operate the deployed demo.

## Development checks

1. Read L0 and all L1 summaries, then relevant owning docs.
2. Update the owning module, meaningful checks and its document together.
3. Run relevant checks using the independent locked environment.

```bash
uv run python -m unittest discover -s tests -q
bash scripts/build_transport.sh
uv run python scripts/audit_export.py
```

The export audit examines tracked/staged files; stage only intended files before the final audit. Native build runs its Go checks. Documentation-only edits need link and content checks rather than a live media run.

## Shared host

All heavy workers, including compiler, source publisher and Chrome, must join the existing `mouth-live.slice`. Its combined two-core limit is the parent budget, not two cores per child. Keep live tests short; do not reboot or alter GPU drivers/global libraries.

## Deploy and diagnose

Use the service and nginx templates with private paths/settings. For the installed host, check `systemctl status live-dub.service` and its journal; private session diagnostics are in ignored `.run/sessions/`. Check controller availability, admission pressure and named failing components before starting another run. After a reboot, verify EGL uses the installed driver rather than stale private compatibility overrides; see operations. Keep tokens/captions out of shared output.

The compact toolbar keeps language and microphone controls visible; expand Audio & Agora settings below the videos for connection/playback options and Session details for diagnostics.

Clear scene collects a new face reference during a session while translation continues. Calibration does not clear automatically on motion or tracking loss.

In the page, Stop or Reset before changing provider/language/source. The exception is the target of a Palabra session: select another language during a pause and wait for the selector to show it ready before speaking. Expiry enables Start again; Reset also clears previews and counters while retaining settings. Never use an unattended session to bypass the three-minute cap.

## Media quality trials

Use the opt-in `scripts/run_media_trial.py` within the shared slice for one bounded native Agora trial. Review pages identify provider/language, explicit source framing, generated coverage, source-slot drops and provider captions; recorded media stays ignored and authenticated. The current page compares three Delta2 targets and seven Gemini 4 targets, with a separate bounded switching replay. See operations for preparation and URLs.

## Hackathon delivery

Use `python3 scripts/build_pitch.py` for the portable HTML presentation, and the submission package for team fields and recording guidance. The seven-page visual pitch has a title, one section for each 20% judging criterion, and the recorded demos. Use real approved product stills and native vector diagrams. The current concise script and claim boundaries are in `submission/`; ten-minute cuts remain available. The portable builder needs the four ignored comparison clips/posters plus the hash-checked supplied Yi recording, and embeds the four approved slide images too. No private settings or weights belong in delivery artifacts. Overseas participants may use a prerecorded demo with remote Q&A. Deliver the HTML pitch and code by the event deadline. Organizer huddle guidance accepts GitHub when Tomas can access it; dates, presentation format and remaining actions are owned by `submission/event-requirements.md`.

## Related Deep Dives

- [Setup](../../setup.md)
- [Deployment](../../../deploy/README.md)
- [Operations](../../operations.md)
- [Submission and recording](../../../submission/README.md)

Build the four-clip private shortlist with `python3 scripts/build_selected_review.py`; it links the original English and the selected German Gemini, Spanish Delta2 and French Gemini takes without copying media into Git. Run media trials sequentially and finish them before GPU tests/builds, so competing verification work does not distort jitter measurements.

For full-frame trials use `--framing room --source-window` against the 640×360 hosted controller. Keep `--framing face` only for explicitly labeled historical zoomed tests. The wide 1280×720 fixture is diagnostic and requires a controller configured to match. Explicit JPEG posters provide passive page previews.

The shared host targets 20 canonical pose refreshes/second for the chin/neck compositor (`LIVE_DUB_RENDER_FPS=20`). Only canonical rig poses are refreshed at that target; current-source registration, compositing and native video use up to 30fps. Audio follows fixed source slots; verify generated coverage and original-only frames rather than inferring it from received FPS.

The selected comparison page is a full-viewport 2×2 gallery containing titles and videos, with links to the preserved previous comparison and all recordings (one column on mobile). Detailed evidence remains in the full review and owning validation document. [Palabra guidance](../../palabra-guidance.md) distinguishes dated vendor advice from confirmed behavior and local buffering.

Use `--lead 10` with the matching encoded fixture when recording a pre-warmed demonstration; only content after that lead enters the viewing copy. Run speech fitting checks before native media trials, keeping the same shared slice. For Gemini catch-up experiments, compare `source_timing.speech_rate` with the preserved 1× baseline and listen for intelligibility; do not infer complete translation from generated-frame coverage.

Before selecting a recording, run `scripts/analyse_recording.py <final.mp4> --language fr --env-file <private-key-file>` inside the same slice, after native capture has stopped. This opt-in script extracts the FINAL received audio, transcribes it independently with Soniox, scans every decoded video frame for the previous flat cover/black output and identical-frame runs, and measures audio silence/clipping. Inspect timestamped tokens and the actual frames, including reported failures. The private environment file supplies only `SONIOX_API_KEY`; it is not copied. Uploaded audio and transcription jobs are deleted after results are fetched. Generated `.analysis.json` files remain private alongside ignored media. STT/caption agreement is a diagnostic, not a guarantee of correct translation, natural audio or lip sync. [Validation](../../validation.md) owns measured results.

Use the live **When overlay is unavailable** selector to compare original video, the held face patch and full-frame freezing without restarting translation. Audio continues; held images are excluded from fresh replacement counts and Clear scene invalidates them. Keep accepted media unchanged when regenerating another language: replace only the requested player and preserve its previous take. Current selections and measured recovery limits are owned by [validation](../../validation.md); compare [recovery modes](https://sa-dev.agora.io/live-dub/review/ben2-recovery-options-20261220/) separately from the accepted gallery.

The concise walkthrough uses the private v5 narration/slide plan and opens on accepted German, then the visual judging deck, original English, French, Spanish and Yi last. Build with `scripts/build_demo_video.py --plan <private-plan> --slides <prepared-images> --version v4 --duration 315`; versioned parts preserve prior edits. Keep the 90B scale figure attributed to team-supplied internal data and any eligible-share calculation explicitly illustrative. Verify full final-demo playback and final-movie STT after assembly. [Submission notes](../../../submission/README.md) and [claims](../../../submission/pitch-claims.md) own exact selections, ordering and evidence; generated presentation JSON owns subsecond timings.

The [business case](../../../submission/business-case.md) owns the assumed qualifying share, audience uplift, realized RTC rate sensitivity and source-stream versus participant-minute distinction. Keep these assumptions visible in slides and narration; they are not measured adoption, contracted MRR or profit.

Before hand-in, reconcile `submission/submission.json` and [event requirements](../../../submission/event-requirements.md) with the current reviewed film, buffer/recovery settings and user-confirmed repository access. Preparing and publishing assets does not submit them to the organizer.

For narrated-film assembly, preserve audio timestamp gaps when concatenating separately encoded AAC parts. Verify audio against source parts after decoding the entire movie continuously; per-segment seeks can hide accumulated drift. The movie builder materializes gaps before final AAC encoding. [Validation](../../validation.md) owns measured assembly offsets; this check does not prove translated lip-sync accuracy.

[Presentation content review](../../../submission/content-review.md) records the textual rubric assessment and presenter caveats. Distinguish it from source-code review and final-media checks.

Prepare presentation revisions as separate candidates and complete required content approval before replacing shared artifacts. Check the exact rendered narration, passive browser behavior, source hashes and continuous-playback timing. Preserve previous films and keep established public paths when updating shared submissions. [Content review](../../../submission/content-review.md) owns provenance clarifications confirmed by the project owner.

For a supplied presentation cover, preserve the video and original artwork, copy the image to ignored review storage and set the player poster explicitly. Recheck authenticated image delivery and passive playback. [Operations](../../operations.md#presentation-cover-image) owns the workflow and LinkedIn thumbnail distinction.

For native-upload previews, use `scripts/add_video_cover.py` on a separate candidate, then verify zero first-frame PTS, lossless demo/audio content and equal timestamp shifts before replacement. [Operations](../../operations.md#presentation-cover-image) owns the workflow. The real mux regression is opt-in with `LIVE_DUB_MEDIA_TESTS=1`.

For appearance A/B work, follow [the controlled replay workflow](../../progressive-appearance.md#controlled-comparison-workflow). Share a separate authenticated comparison page and preserve accepted recordings. Reject zero-update trials as no result, validate PCM/pose/placement equality, and report periodic material-update costs separately from ordinary rendering.

Use `scripts/build_appearance_frames.py` for matched still crops and same-position toggles. Its ranking measures decoded pixel change, not quality; the owning appearance document describes compression and low-resolution limits.

The [local browser replay](../../browser-render-replay.md) and [placement experiments](../../placement-diagnostics.md) have separate opt-in workflows. Keep browser reference/pose bundles outside served review storage. Compare raw output hashes and actual renderer transforms, not only input-derived traces; keep any following-frame chin-filter effects visible in the report. `scripts/build_progress_review.py` exports only allowlisted rendered artifacts and summary evidence.

The progress gallery separates placement, browser integration, mouth interior and exterior skin. Keep synthetic tracking controls under Placement; do not present moved stills as appearance gains. Use `--page-only` to preserve movies/posters during explanatory updates. The standalone target is browser-first with a live Agora subscription; measure local tracking/calibration/inference/rendering before proposing a server stage. The browser owner defines that evidence gate.

Use the studio's Ben reference source for a new server dub; it is a bounded looping
replay with immediate local original preview, three-second silent server calibration
and an eight-second buffer. Check live target change, original wrap, both panes and
consecutive starts; compare baseline to explicit progressive skin and actual history.
Run its native/Chrome checks separately from software WebGPU tests under the shared
slice. Prepare the unchanged earlier browser with `prepare_browser_baseline.py` and
compare matching GPU inputs before calling a visual difference a regression.
[Server owner](../../server-reference.md), [browser owner](../../browser-mouth-composite.md).

For current server R&D, follow [the server mouth lab](../../server-mouth-lab.md):
explicit frozen-bank replay with held-out source frames and identical processed
French poses, raw-hash baseline/collection equality and protected-exterior checks.
Keep opening trim separate, inspect photo seams and report actual interior use.

The server lab also documents an opt-in 2025 Wikitongues close-up source fixture,
with attribution/share-alike terms and a separate original-speech preview. Preserve
native mouth detail for the next experiment, hold output resolution/poses constant,
and keep source-only preview results separate from generated-mouth comparisons.
[Close-up source](../../server-mouth-lab.md#close-up-source-fixture).


The [portrait comparison workflow](../../server-mouth-lab.md#controlled-portrait-comparisons)
prepares one bound source/translation/processed-pose cache, freezes earlier source
learning and exports encoded baseline-versus-experiment pairs. The gallery includes
full-face video, mouth detail, raw matched stills and donor photos. It uses offline
provider-timestamp slots and a labelled 30ms photo budget; live defaults remain 12ms.
Collection-only hashes and protected-exterior checks must pass. Preserve earlier
trials, expose original-only frames and distinguish zero accepted skin updates from
an improvement. No page load or selector change starts playback.


The [motion comparison](../../server-mouth-lab.md#quiet-calibration-and-current-face-boundary)
separates quiet closed-mouth reference selection from current cheek/jaw/neck boundary
limiting. It preserves previous left-side recordings, identical audio/poses and per-frame
mesh/photo/original labels. Selection uses only earlier source evidence; revised
geometry is frozen before evaluation. Both changes are opt-in offline studies, with
no public live defaults changed. Report stress-window dropouts and visible seams.


For [appearance-keyframe trials](../../appearance-keyframes.md), preserve frozen
geometry and protect the mouth/interior while learning exterior material. Validate
collection-only raw equality, actual material commits, source ordering, matched
articulation/placement and full source framing. Replay history must hide future
samples and distinguish captured evidence from applied weights. The labelled
whole-scene lighting test reuses tracking and does not test low-light tracker quality.
Software rendering is explicit per-process and measured against the accepted GPU
reference; do not change shared drivers/libraries to run the experiment.

Use `scripts/build_mask_watch.py --root <verified-keyframe-review>` inside the shared slice for single-video playback with synchronized mask history. Preserve the paired gallery and distinguish UI exports from newly rendered matching experiments. [Dynamic experiment gates](../../dynamic-mask-plan.md).
