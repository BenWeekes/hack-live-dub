# Runtime design

This document describes the current live dubbing pipeline and the decisions that constrain changes. Setup and channel controls are documented separately.

## Media flow

The browser either publishes its camera/microphone or silently views a selected existing Agora publisher. A native Go subscriber receives that publisher's media. Video is normalized to 640×360 with rotation and aspect-preserving letterboxing; timestamp-based admission bounds input near 30fps without discarding small decode bursts.

Source audio goes through the selected Gemini or Palabra adapter. Final translated PCM is resampled into a bounded immutable 48kHz PCM16 mono ledger. Independent publisher and model readers consume the same committed samples; hash checkpoints compare equal sample positions. This prevents the mouth model from using source speech or a different translated-audio revision.

The local, separately supplied A2C model produces mouth coefficients from translated speech; [presentation timing](#presentation-timing) describes how far ahead it reads. Passive face tracking collects eight admitted closed-mouth observations, then fits appearance and composites the generated mouth onto delayed source frames. The renderer uses EGL/ModernGL; GPU landmarks and colour conversion are independent options. The live original remains silent and has no added preview delay. The dubbed source video has a fixed 2.5-second delay; provider speech latency is variable, so this is not a universal translation-latency guarantee.

## Presentation timing

Audio and video share one clock. Ledger sample *s* is published *s*/48000 seconds after the session epoch, and a frame's mouth is sampled at that frame's presentation time. Rendering starts one render headroom (`--render-headroom-ms`, 240ms by default) before presentation, and by then both poses the mixer blends must exist: the mark at or before the presentation time and the mark after it.

Marks are 40ms apart. A mark needs 136ms of audio past its own time (`LOOKAHEAD_MS`). The model reads the ledger in whole 40ms steps through a resampler that holds about 12ms and releases it in blocks, so a mark exists at most 200ms after its time (`MARK_READY_MS`). Adding the following mark gives a 240ms pose lead (`POSE_LEAD_MS`). The model therefore reads through now + headroom + 240ms, committing silence where no translated audio has arrived.

New Palabra speech starts 1200ms past the model read; Gemini uses 120ms. These are bounded reserves before immutable silence is committed. Native Delta2 trials exposed 550–1060ms mid-phrase delivery stalls; a 600ms reserve was insufficient. The larger Palabra reserve absorbs the tested stalls without dropping received speech or changing audio speed. Longer stalls can still create gaps. This is an explicit continuity/latency tradeoff, not a guarantee against arbitrary provider or network delays.

The 24kHz to 48kHz stream resampler withholds up to 35ms of what it was last given. It is flushed at the provider's last chunk and replaced on a target change, so a phrase ends in the ledger complete and the next phrase never begins with the previous one's ending.

The pose lead has no spare for frames that fall just after a mark: a model read that runs a few milliseconds late leaves such a frame holding the earlier pose for one frame. `pose_late_frames` counts them.

The first chunk of a phrase is published headroom + pose lead + provider reserve after arrival. At 160ms headroom this is 1600ms for Palabra and 520ms for Gemini; default 240ms headroom adds 80ms. Agora transport is additional. `tests/test_live_lifecycle.py` checks pose availability, the recorded Palabra pacing and the delay figures against these constants.

## Live target switching

A Palabra session that starts in a switchable target can change to any other switchable target. `SWITCH_TARGETS` in `palabra_translate.py` is the only list: `LiveSession.switch_languages` offers it, the language route refuses anything outside it with 400, and the page enables the options the session reports in `language_switch.switchable`. A target belongs in it only after Palabra has accepted it from English, tagged its audio with that code and delivered it without mid-phrase gaps at the continuation margin; all eight listed targets currently qualify ([validation](validation.md#target-language-sweep)). A listed target outside the set, and every Gemini session, keeps the target chosen at Start. One target is active at a time and its PCM is the only stream written to the ledger, so playback and the mouth stay on one timeline through a switch. The camera, Agora connections, calibration and renderer are not touched.

POST `/api/session/{id}/language` records the wanted target and returns at once. `LiveSession.language_pump` waits for a phrase boundary and the adapter then sends `set_task` on the existing connection. Every `set_task` replaces the whole task, so the update is the complete current task with only the target changed. Palabra answers each `set_task` in order with `task_status` or `error`. The receive loop applies the acknowledgement at its position in the message stream: audio before it belongs to the previous target, audio after it to the new one.

The boundary matters because Palabra truncates a phrase whose audio is still being delivered when an update arrives, and renders speech it has not yet confirmed in the new target. A phrase counts as open from its first partial transcription until the audio chunk marked `last_chunk`, or until three seconds pass with no message for it. The local queue is checked separately, because the provider's last chunk is not the end of playback: the update waits until the publisher reader has passed the last translated sample. Audio already handed to Agora still has network and jitter-buffer delay that the server cannot observe.

Only the current segment's audio is admitted. A chunk tagged with another target is dropped and counted. After a return trip the tag cannot tell old audio from new, so each transcription id is bound to the segment in which it first appeared, and a chunk whose phrase began under an earlier segment with the same target is dropped. Audio in a language that was never requested still ends the stream.

A refused update (`VALIDATION_ERROR` or `RATE_LIMIT_EXCEEDED`), a failed send, or no acknowledgement within five seconds leaves the previous target active and the session running; selecting the target again retries. An acknowledgement that arrives after its wait was abandoned still applies. Commands are spaced 1.1s apart to stay inside Palabra's limit of five per five seconds. Selecting the active target cancels a switch that has not been sent.

## Readiness and quality

Warm-up, active replacement and degraded output are distinct states. The live compositor retains calibration across scene motion and tracking loss until the operator presses Clear scene. Pose, occlusion, insufficient texture or missed deadlines pause the dubbed view on a validated whole-frame closed-mouth snapshot; only initial calibration waits blank. Explicit recalibration keeps the last closed whole frame visible. Output can arrive at 30fps while fewer frames contain a generated mouth: inspect replacement share and source-return counters independently. The app remains experimental for arbitrary speakers; there is no claim of continuous replacement or perceptually verified lip sync.

## Ownership and lifetime

`LiveSession` owns the input/output transports, provider, audio ledger, render work and cleanup. The controller admits one session at a time. The three-minute lifetime starts at session construction, including setup. Native workers and Palabra have their own three-minute bounds; short-lived RTC tokens expire after four minutes. Browser polling acts as a heartbeat, with startup grace and a shorter timeout after the first poll.

Provider sending is separate from video ingest. A bounded queue drops the oldest unsent audio when backlogged; counters expose that loss. Closing a session cancels tasks and closes native connections. Host pressure stops media and refuses new starts while preserving the HTTP controller, avoiding page outages during resource pressure.

## Code ownership

| Concern | Owner |
| --- | --- |
| HTTP admission/authentication, arguments | `live_dub/live_server.py` |
| Session supervision, media timeline, reports | `live_dub/live_session.py` |
| Source app/channel/UID validation and tokens | `live_dub/channel.py` |
| Provider factory and adapters | `translation.py`, `live_translate.py`, `palabra_translate.py` |
| Committed translated audio / inference | `pcm_ledger.py`, `live_audio.py`, `a2c52.py` |
| Face calibration and replacement | `passive_mouth.py`, `face_warp.py`, `face_reference.py`, `online_texture.py`, `passive_jaw.py`, `analytic_jaw.py` |
| Mesh drawing and conversion | `renderer.py`, `shaders.py`, `gpu_colour.py`, `colour709.py` |
| Process framing / native Agora | `agora_transport.py`, `transport/agora/` |
| Resource monitoring / duration policy | `live_guard.py`, `limits.py` |
| Browser controls and rendering | `live_dub/web/` |

## Control interface

Routes below are backend-relative; nginx strips the public `/live-dub/` prefix. All API calls require configured authorization; mutations additionally require the exact configured Origin. The service has no database and no public media websocket: Agora carries browser media.

| Method and route | Contract |
| --- | --- |
| GET `/api/config` | App ID, provider/language choices and login mode; no provider secrets. |
| POST `/api/start` | Provider, language, camera/channel source and channel/token settings; returns a fresh session and join configuration. Rejects invalid input, concurrent starts and host pressure. |
| GET `/api/session/{id}` | Status, captions, timing, remaining lifetime, FPS, replacement diagnostics and `language_switch` state; refreshes heartbeat. |
| POST `/api/session/{id}/input` | Boolean `muted`, optional boolean `echo_cancellation`; gates translator input. |
| POST `/api/session/{id}/language` | String `language`; asks a session that supports it to change target at the next phrase boundary and returns the `language_switch` state: switchable targets, active and pending targets, phase (`draining` or `applying`), last failure and counters. A target outside `switchable` is refused with 400. |
| POST `/api/session/{id}/scene` | Explicitly replace the face calibration on the GL owner while translation continues. Holds the last closed whole frame during reacquisition. |
| POST `/api/session/{id}/stop` | Closes the session and returns its final report. |

`channel.py` owns accepted channel field validation; `LiveSession.report()` owns report fields; `web/app.js` is their browser consumer. Read these together when changing a contract. Provider errors expose component names and allowlisted numeric/category metadata, never raw provider exception text. Native transport uses bounded binary audio/video packets with capture/presentation timestamps over inherited descriptors; its private configuration file is removed on readiness or failure cleanup.

## Live mouth appearance

The passive renderer uses unlit reference mouth-interior textures, so the lit renderer's teeth tint does not apply. The live path sets `render.mouthHighlightGain` to a slightly warm BGR linear-light gain. Only bright mouth-interior texels are attenuated through a smooth highlight gate; captured skin and lip textures are untouched. The live path also sets `render.mouthShadowFill` to BGR linear-light ambient fill `(0.012, 0.018, 0.035)`. A smooth shadow gate lifts near-black cavity texels with a warm tone; bright teeth, captured skin and lips remain unchanged. Other renderer callers default to unit highlight gain and zero shadow fill. This addresses overly bright reference teeth, not identity-specific tooth geometry. Do not fix lip softness by blending original articulation back into the opaque mouth core.

## Closed-mouth continuity and silence

`continuity.py` owns the publication decision, translated-PCM activity intervals, visual silence settling and calibrated mouth-size hysteresis. The session's render worker generates a neutral snapshot once calibration is valid. Successful silent frames refresh that snapshot at most twice per second without an additional render. During continuous speech, a validated observation refreshes the neutral snapshot at most once per second with one extra neutral render, reducing jumps back to an old head position. If speech starts before the first snapshot, the worker attempts one extra neutral render from the same validated observation. Snapshot encoding stays on the GL owner; the event-loop publisher receives immutable bytes.

`ClosedMouthVideo` admits current successful generated frames, a validated closed-mouth snapshot or blank. Missing renders, failed registration/coverage and a stalled source never select raw source video. A hold freezes the whole snapshot, preserving its coordinates/identity. It latches for at least 100ms and until three good frames arrive; snapshot refresh cannot make an ongoing hold jump. Manual scene clearing invalidates the old calibration and rejects generated frames still queued from the previous identity. The old closed whole frame remains display-only during recalibration; it is never used as a patch on a new face. Repeated resets and late in-flight renders cannot flash black or resurrect discarded calibration. The previous current-source fallback queue is removed.

`SpeechActivity` reads the same final PCM16 appended to the immutable ledger. It ignores digital silence/dither and retains 60ms pre-roll and 140ms tail around audible translated samples. `SilencePose` ignores new model drift while quiet and settles the last audible pose to neutral over 100ms. It does not mute output or stop animation merely because the source speaker stopped talking. A closed-mouth hold can deliberately sacrifice motion/lip sync during degradation; report it as a pause, not successful articulation.


## Manual scene control

`POST /api/session/{id}/scene` requires the same authenticated origin as other controls. The page enables Clear scene only in an active session. It queues `PassiveCompositor.clear_scene()` on the GL owner, clears identity samples, texture/shape and the current neutral snapshot, and increments the identity revision without interrupting the translator, PCM ledger or RTC clients. Video publication holds the previous closed whole frame until the new calibration is ready. The live worker disables automatic scene-cut and tracking-timeout calibration resets; observation, pose and coverage failures still pause replacement. A different speaker needs an explicit Clear scene or a new session.


## Lower-face coverage

The live `PassiveCompositor` enables `lower_face` on the passive worker and identity patch. Closed-mouth calibration captures visible skin from the cheek line through the chin, rather than only the region near the lips. The immutable reference domain spans the face so both cheeks have valid inverse mappings. A lower-face oval boundary defines the patch; its interior is opaque, with a short inward feather at the contour and invalid mapping cells. The adaptive guard still checks the full source-mouth mask and generated lip contour, but does not shrink this broader skin patch back to the union of the two mouths.

The current generated rig and calibrated neutral skin therefore replace source cheek and chin changes inside that opaque area during both translated speech and silence. The mapping uses the calibrated neutral shape and rigid non-mouth anchors, not current source lip/muscle positions. Upper-face expression, rigid pose, background and boundary feather remain sourced from the input. This is broader lower-face control, not full-head expression synthesis or a guarantee against every silhouette/occlusion artifact. Invalid registration or coverage still selects the protected closed whole frame. `lower_face_replaced` in render state identifies this path.


## Received-media review trials

`scripts/run_media_trial.py` is opt-in and refuses to run outside `mouth-live.slice`. Each invocation creates one capped controller session, publishes the prepared Ben clip through the native Go bridge, and records a separate native Agora subscriber. There is no automatic restart within a trial. The clip uses a three-second silent calibration lead-in and a bounded silent tail; framing and trimming are explicit in each summary. Audio alignment uses preserved publication timestamps when available, otherwise the first streams' receipt times; this is not a sample-accurate received lip-sync assertion.

Authenticated `/review/{batch}/` and allowlisted media/summary files are served from ignored `.run/reviews/`. Requests cannot escape that root, including through symlinks. No credentials, native private configuration or raw provider errors are published. Page load never starts playback.

English is an explicit target. Gemini enables `echo_target_language` only for English; otherwise same-language source is normally silent. Palabra English-to-English was verified with real returned audio and matching source/target captions before admission to its switchable set. Gemini turn/generation completion and interruption flush the resampler once per audio phrase. Palabra command spacing is awaited before a fresh phrase-boundary check, so a phrase starting during that wait postpones the update. Continuous speech can still keep a requested switch pending; the caller should pause.


The native publisher requests H.264 at 1,200kbps with a 500kbps minimum for 640×360/30fps, retaining the existing bounds. Lower-face alpha is warped only over its transformed patch rectangle, rather than rasterizing the full frame twice. Adaptive source/generated coverage checks still run against the resulting mask; rotated/scaled/clipped mask tests compare this path with the full-frame warp.


## Palabra Delta2 selection and latency

`--palabra-model delta2` / `PALABRA_TRANSLATION_MODEL=delta2` explicitly selects the simultaneous model with the recommended Delta2 task fields and its own queue defaults. This deployment validates English-source targets French, Spanish and German; all other Palabra targets are rejected before session creation in this mode. Standard mode retains the broader previously checked target set. The configuration endpoint and page restrict choices to the active provider/model. No automatic model downgrade occurs.

The source-video delay is fixed at 2,500ms (`SOURCE_VIDEO_DELAY_MS`), independent of provider delivery. Reports measure the first audible source input, first translated audio receipt and first committed translated-audio playout; `first_playout_within_video_delay` compares that first phrase with the 2.5-second budget. These are server-observed onset measurements, not per-word semantic alignment or a guarantee for every phrase. Rendering/A2C still consumes committed output PCM on its own playback clock.


Audio delivery diagnostics retain at most 2048 chunk summaries: arrival, scheduled start, duration, RMS, phrase ending and inserted gap. They contain no audio or credentials. `audio_underruns` includes later phrase starts; `midphrase_audio_underruns` excludes starts following a provider phrase-end marker. These diagnostics locate scheduling gaps separately from silence supplied by the provider. Reports also expose `audio_continuation_ms`.


## Full-frame rendering with internal focus

`--processing-region x,y,w,h` / `LIVE_DUB_PROCESSING_REGION` optionally enlarges a bounded region internally for existing-channel sources. Coordinates are fractions of the complete source, preserve aspect ratio (equal width/height fractions), fit inside the frame and cover at least one quarter per axis. The hosted Ben source uses `0.2,0.1,0.6,0.6`. Browser-camera sessions retain the ordinary full-frame compositor.

`FocusedCompositor` sends the enlarged region to the existing registration/rendering path, then restores only premultiplied generated colour and its validated alpha matte to the original camera coordinates. It preserves the original image outside that matte; it does not replace a rectangular source crop. Opaque lower-face pixels remain generated after downsampling. Resizing aligns with the rational pixel grid and processes the nonzero matte bounds to avoid converting the whole image. Closed snapshots retain the entire corresponding original source frame, including its background. Clear scene is still explicit.

The native transport and controller support bounded 16:9 widths of 640, 960 or 1280 (`--video-width` / `LIVE_DUB_VIDEO_WIDTH`); the shared two-core deployment remains 640×360. A 720p end-to-end trial exhausted its CPU budget and is preserved as a failed visual trial. Increasing transport resolution is not a substitute for measuring rendering and receive coverage.

## Duration and live pacing

`--source-window` on the opt-in media runner removes calibration/silent test padding from the viewing copy. It begins at the delayed source clip's start and retains any energetic translated ending beyond the input-length window, plus a 150ms safety tail. `speech_overrun_ms` reports that excess; `full_video` keeps the complete diagnostic capture. No words are discarded or accelerated to manufacture a duration match. The comparison page states input/output lengths and overruns. Its explicit poster images load without starting media.

Palabra input batching also supports 40ms (1280 bytes of 16kHz PCM16; 25 packets/second), alongside 160/320ms. The deployment uses 40ms to reduce batching delay. Delta2 queue/tempo settings remain its published automatic defaults; no unverified tempo overrides are sent. Smaller packets and an optimized matte path changed together in the full-frame trials, so differences are iteration results rather than isolated causal measurements.

The application ledger can hold audio for mouth lookahead and jitter protection. Comparing chunk arrival/start lead measures that queue separately from upstream translation availability. Client playback speed cannot deliver speech not yet received. Any future pitch-preserving catch-up must run before both A2C and publication and only consume available queued audio; it must not move video off its fixed source clock.


## Chin and upper-neck boundary

The lower-face matte includes captured upper-neck skin rather than ending on the neutral chin contour. Three derived neck controls extend the reference/identity correspondence below landmarks 150, 152 and 379. They use the same eight closed-mouth capture observations and head-frame orientation; they are not a new learned landmark detector. Calibration refuses a neck reference outside the source frame. The boundary remains curved, with a wider smooth feather on the upper neck and the existing tighter cheek boundary. Generated chin projection joins lip contours in the opaque-coverage checks; uncovered motion is refused.

The focused full-frame compositor carries the union of generated-skin coverage and pixels potentially changed by the analytic jaw/neck warp. Dropping that second support region previously left the live neck underneath an unwarped chin edge. Primary and closed-neutral frames retain their own complete support and source background. This prevents a hard blend boundary and preserves the jaw correction beyond the skin matte.

The live frame-rate target is configurable with `--render-fps 20|25|30` / `LIVE_DUB_RENDER_FPS` (default 30). The shared deployment uses 20 to keep the wider chin/neck treatment inside its combined two-core budget. This changes visual sampling/native video admission, not the 48kHz audio clock or fixed 2.5-second source delay. Reports and trial artifacts expose the configured `render_fps`; generated share/holds still measure actual replacement separately.

The analytic warp can fill a caller-provided support mask from its bounded remap displacement (using OpenCV’s 1/32-pixel interpolation grid). This carries the neck deformation without reducing an RGB difference across the full image each frame.


## Live delay overrun policy

Translated PCM remains ordered when late; new speech follows queued speech. Mouth and audio share that timeline, while source video retains its fixed 2500ms buffer. The controller does not yet implement source-phrase release deadlines or joint audio/video delay recovery. The eight-second local ledger bound is not an end-to-end latency ceiling. See [vendor guidance and measured timing](palabra-guidance.md) for the local reserve contribution, provider-managed speed and the remaining policy requirements.
