# Extraction review

Read-only external review used `claude-fable-5-2`, confirmed by response metadata.
The raw review input/result remain in ignored private runtime files.

Addressed: non-local deployments now require the server access token; minted observer/viewer
tokens are subscriber-only; fixed `source`/`output` transport directory names prevent string
UID path traversal/collisions. Status polls provide a15s post-join heartbeat, with75s initial
join/permission grace. Closed report archives omit transcripts; native token config is
removed on readiness/failure cleanup. App IDs compare case-insensitively. Invalid/missing
publisher UIDs remain clear validation errors rather than silently selecting someone else.

Video normalization caps processing rate before scaling and safely pads/aligns intermediate
FFmpeg image planes. The same-size path bypasses scaling. Scaler contexts are still created
per resized frame; a cache was deferred because correct lifecycle under callbacks matters
more than an unmeasured speed claim. A bounded provider-input worker separates slow network
sends from video ingest. Source-stall state is also applied server-side. ONNX/OpenCV/BLAS
are restricted to one thread where exposed, plus hard combined CPU/task/memory limits.

Verified: Palabra uses aiohttp only, with no missing Palabra client dependency. The wheel
was initialized outside its source checkout; documented path defaults are relative to the
clone root, with absolute overrides for installed-wheel deployments. Reference mesh/textures
are rendering assets explicitly authorized for this private extraction, not A2C weights
or training data. API/provider errors remain sanitized to avoid credential leakage.

Current live video uses same-frame generated replacement or the exact original frame when an overlay is unavailable. It does not synthesize a cover or freeze an earlier whole frame. Original mouth motion can be visible during a failed overlay; this is counted separately from replacement. GPU cleanup can hang under a faulty driver; systemd limits remain
necessary. Reports/log directories are ignored private runtime data and are not an archive
product. Browser preview copies and retained frame buffers still consume CPU/RAM. These
limits are not presented as production-quality continuous dubbing.


## Current-frame registration review

The requested read-only `claude-fable-5-2` review is confirmed by response model metadata. It identifies the opaque processing-region fallback as the source of the rectangular flashes; recorded pixel checks independently confirm it. The raw input and full response remain under ignored `.run/`.

Addressed findings: a stored full detection with `landmarks=None` now attempts current-image recovery; flow-derived observations never become later flow references; up to three nearby full detections are tried independently with forward/backward flow and the compositor's normal rigid/frontal gates; readiness stays latched through failed frames; a missing backward LK result is a normal tracking miss. Added checks cover rejected/missing exact detection, alternate candidate recovery, bounded work, current-image motion and no promotion of derived references.

The review also proposes a neutral generated-face recovery kit and a soft-cover transition policy. These are not implemented: source jaw/neck warp pixels must not enter a reusable kit, low-pass source lips do not establish suppression of source articulation, and no unverified geometry interpolation is admitted. Prolonged tracking/coverage failures retain the conservative current-source cover. No claim is made that arbitrary tracking loss is invisible.

Operational timeout behavior remains bounded fail-and-close for a hung tracking process or renderer, with owned-worker teardown rather than unbounded retries on a blocked executor. A short-lived geometry failure is distinct from GPU/context failure; broad exception swallowing is not used. Render admission with measured cost and moving flow to a separate executor remain performance follow-ups; the measured steady-state pipeline is below the source-frame interval. The publisher's generic missing-frame reason remains less detailed than the render counters, so diagnose `render_reasons`, `missed_tracking_deadlines` and `missed_render_deadlines` together.

Current-frame recovery does not change audio commitment, source slots, source PTS, the four-second delay, full display framing or page layout. See [runtime design](design.md) for the current ownership and fallback contract and [validation](validation.md) for measured evidence.

Follow-up review checked the patch with the same requested model. Addressed its pose-gate concern by requiring agreement with a rejected finite direct observation; invalid/non-finite/missing detections can use independently verified flow. Direct detections bypass the extra pre-filter during calibration, and admitted exact detections do not evaluate neighbour crops. Readiness is identity-scoped; clear-scene work is guarded before entering the visual worker and after completion. The existing earlier source-ID check remains in place. The review's concern about 478-point results does not apply: the tracker explicitly returns the first 468 points. Render output is a copy/composite rather than an in-place modification of stored tracking images. Unregistered source-mouth passthrough, suggested as a fallback option in review, is intentionally rejected.

The deployed source delay is 4500ms with 1000ms render headroom. Increasing both by 500ms preserves the previous 3260ms first-provider-audio budget while doubling visual scheduling headroom. A bounded German native recording at this setting achieved 100% replacement after activation; measured results, including failed intermediate trials, remain in private review storage. This does not establish general motion/occlusion robustness.

## Optional Gemini speech fitting review

A separate read-only `claude-fable-5-2` review examined the source-slot fitter and Rubber Band C binding. It found no C pointer/signature error or ledger rewrite, but identified a missing flush when an empty final marker arrives after input was consumed, misleading pressure against a rolling fence, shallow-buffer onset delay, lazy missing-library failure and a constructor cleanup leak. Corrections flush empty final markers, fit pressure only against a known following-source/EOF boundary, omit sub-100ms pressure metrics, pass shallow first buffers through without a converter, validate the library when enabling fitting, and clean up failed initialization. Added tests exercise empty-final flush, fixed onset, rolling-fence behavior, pitch/duration, rate bounds and identical model/publisher bytes. Reported rates remain observations, not proof of complete semantic translation.


## Original-frame fallback and final-media verification

The current user-required failure policy supersedes the earlier cover recommendation: failed, absent or stale overlays publish the exact current original unchanged. The synthetic cover method is removed. Original mouth motion can be visible and diagnostics count it honestly. Existing registration/coverage gates, identity checks, calibration ownership and the shared source clock remain enforced. Tests include a valid overlay between injected failures, preventing a blanket source-only implementation from passing.

Independent Soniox STT of final received recordings caught real Palabra date/core-phrase truncation that provider captions and transport completion concealed. Local Palabra fitting at 1.3× was insufficient when the last speech arrived after the commit deadline; the longer fixed 6000ms buffer plus a 1.5× local ceiling recovered the core phrase in the final test. This keeps vendor task defaults unchanged. Final Gemini German still omits its short farewell and is explicitly marked incomplete. No independent listening or perceptual lip-sync pass is claimed. See validation for all named evidence and preserved failures.

## Default-off progressive exterior trial

Two read-only Fable 5.2 reviews are confirmed by response model metadata. Addressed findings include baseline-relative drift caps, calibrated-only texels, protected lip seams, source-time motion trends, a valid-sample denominator, separated rejection counters, neutral-cache invalidation and identical cached articulation on texture re-render. Replay inputs/marks/audio are content-bound, loop dwell is reset, and geometry/sample/patch invariants are checked. The follow-up found no blocker to committing default-off experimental code or sharing the controlled comparisons; it did not approve live rollout or naturalness.

The first trial makes three bounded steps toward the same repeated source observation. Remaining pose-dependent shading/expression and material-update spikes are explicit limits; [progressive appearance](progressive-appearance.md) owns the current workflow and gates, and [validation](validation.md) owns measurements. Full prompts/responses and all generated media remain ignored/private.
