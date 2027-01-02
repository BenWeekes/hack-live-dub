# Operating the live demo

This document covers the current deployment, authentication and diagnostics. Use the deployment templates for a new installation and the validation document for measured quality limits.

## Service and resource limits

The shared-host demo runs from `/home/ubuntu/hack-live-dub` as `live-dub.service`, listening on loopback port 8878. Nginx exposes `https://sa-dev.agora.io/live-dub/`. The Python environment is independent of other renderer checkouts. External A2C weights and host-specific GPU compatibility libraries remain outside the repository.

All heavy workers, including Chrome, compilers and source publishers, belong to the existing `mouth-live.slice` with a combined two-core limit. Keep its memory/task limits and pressure admission enabled. Do not reboot or change global GPU libraries/drivers for a demo test.

The watchdog stops active media on host pressure and refuses new starts with 503 while keeping the HTTP controller alive. A page outage or 502 therefore warrants checking the service and proxy, rather than assuming translation failed. Do not disable admission to force a session through.

```bash
systemctl status live-dub.service
journalctl -u live-dub.service --since '10 minutes ago' --no-pager
sudo nginx -t
```

Read private logs locally and sanitize before sharing; never paste environment files or raw provider exception details.

## Existing web login

The HTTPS route inherits the existing nginx HTTP Basic login. There is no separate page access code. HTTP redirects to HTTPS; existing machine callback and restricted infrastructure exceptions are managed separately from this app.

The proxy overwrites `X-Live-Dub-User` with authenticated `$remote_user`. `TRUST_PROXY_AUTH=true` accepts that identity only from a loopback peer. Never expose the backend directly or preserve client-supplied identity headers. Optional direct operator authorization uses `X-Live-Dub-Token`, leaving Basic Authorization intact; legacy Bearer authentication is also supported.

When checking authentication, unauthenticated public page/script/API requests must receive 401, HTTP must redirect to HTTPS, and a forged public identity header must not bypass login. See [setup](setup.md) and [deployment](../deploy/README.md) for configuration.

## Sessions and repeat calls

Each session lasts at most 180 seconds including startup. Native workers and Palabra have the same bound; RTC tokens last 240 seconds. Reports expose `remaining_seconds` independently of media `elapsed_s`. The browser also sets a stop timer. Polling is the session heartbeat: after the first poll, a 15-second absence ends media; initial startup allows 75 seconds.

At expiry or failure, tracks and clients close and Start again becomes available. Reset stops media and clears previews, captions and counters while retaining provider/language/channel choices. Provider/source settings cannot change during an active session. A Palabra session can change between the switchable targets (all eight listed today); see [channels](channels.md#switching-the-target-language).

## Audio, video and readiness diagnostics

The original preview is live and silent. The dubbed view explicitly identifies its 4.5-second source delay. Inspect source capture/sending FPS, native subscriber interval FPS and received/displayed output separately. Native admission uses SDK timestamps with a two-frame burst allowance; callback arrival jitter alone must not thin valid 30fps input.

Delivered output FPS does not measure generated-mouth coverage. Inspect replacement share, `source_passthrough_frames`, source-clock fallback counters and `source_timing` admitted/missed utterance starts and discarded samples. Missing/invalid/stale overlays leave the exact original frame visible, including original mouth motion; the live publisher never generates a cover. The default keeps current original video; explicitly selected full-frame recovery can freeze the last valid whole picture. See [runtime design](design.md) for source VAD slots and provider connection ownership.

For missing translation, check input audio level/mute state, provider task status, translated-audio counters and output playback mute. Named component errors retain allowlisted categories/codes and numeric websocket closure codes. Raw provider descriptions, URLs and keys must not be surfaced. Palabra code 202103 indicates session revocation; investigate account/session state rather than silently replaying speech or switching providers. Accepted speech may finish after input mute. For a language switch that stays pending or fails, read `language_switch` in the report: `phase` is `draining` while a dubbed phrase is still open at the provider or queued locally, `error.reason` names a refused, unsent or unacknowledged update, and `dropped_chunks` counts audio that was not for the active target (`inactive_target`) or came from an earlier segment in the same language (`earlier_segment`). `audio_underruns` counts every phrase start after the first, so compare it with the number of phrases before reading it as mid-phrase gaps. `pose_late_frames` counts rendered frames whose following mouth mark had not arrived when rendering started; a share above a few percent of `rendered_frames` means the model read is running late on that host. Use headphones to test physical-room feedback separately from translation routing.

Private session logs/reports live under ignored `.run/sessions/` with restricted directories. Closed report archives omit captions. Provider credentials stay in private ignored settings and must not appear in browser configuration, API responses or logs.

## Hackathon build

The public repository is `BenWeekes/hack-live-dub`. The deployed code includes the reviewed local language-switching implementation from `live-dub-preview`, event branding, the HTML pitch and mouth highlight shading. The pitch is available at `/live-dub/pitch.html` behind the same site login. Public source and the supplied recording are in GitHub; model weights and settings remain private.

On this host, `.venv` reuses the already installed matching locked environment to avoid duplicating large dependencies on a nearly full disk. The service invokes `python -m live_dub.live_server` from the hack checkout, so Python loads this checkout's code. New installations use `uv sync --frozen` normally. The native SDK library directory remains an explicit external service setting; the binary and landmark task are in ignored local directories.

Do not reduce the 5 GiB free-space admission threshold to force a recording. If other work fills the host disk, media admission will refuse new sessions until space is restored. Check disk headroom before a demo.

## GPU runtime checks

GPU rendering requires an NVIDIA EGL runtime matching the loaded kernel driver. A stale private `LD_LIBRARY_PATH` or `__EGL_VENDOR_LIBRARY_FILENAMES` override can make EGL report zero devices even while `nvidia-smi` works. Compare driver versions and run a short EGL check before admitting a media test. Remove obsolete overrides in a service-specific drop-in; do not change shared GPU libraries or reload drivers. Keep the thread limits and `mouth-live.slice` placement.


A healthy HTTP controller does not prove GPU readiness. A driver/library mismatch
requires checking the loaded kernel version independently of installed user-space
libraries. If matching private libraries still report no devices and kernel logs show
`RmFetchGspRmImages: No firmware image found` / `RmInitAdapter failed`, stop GPU
trials and escalate host maintenance. Do not repair shared firmware or drivers during
a media experiment. Explicit offline software reviews may use per-process Mesa
llvmpipe settings; they must identify that backend and validate differences against
the accepted GPU reference. This does not establish live rendering capacity.

## Clearing the face reference

Press **Clear scene** during a session to collect a new closed-mouth reference without restarting translation or changing language. Close your mouth naturally for eight admitted observations. Current original video remains visible until the new reference is ready. Head movement and brief or sustained tracking loss do not clear the reference automatically. Use this button when changing speaker or camera setup; Reset still stops the whole session.


## Reviewing bounded media trials

Review outputs live at `/live-dub/review/<batch>/` behind the existing site login. Recordings, captions and summaries stay in ignored `.run/reviews/`, never Git. Each trial identifies provider, target, source framing, code revision and whether translated audio and generated video were actually produced. A completed transport is not automatically a quality pass. Summaries distinguish a translation-only result with no calibrated replacement.

The opt-in runner is `scripts/run_media_trial.py --provider <palabra|gemini> --language <code> --label <unique-label> --framing room --source-window`. First run `scripts/prepare_media_trial.py --source ~/ben2.mov` inside the same slice. The runner uses the full-frame `ben2-fixture`; historical `ben2-framed` raw media under `.run/`; face framing is the documented fixed crop of Ben's supplied 1920×1080 clip, not a renderer-quality change. Run it inside the existing shared slice with single-threaded BLAS/OpenMP settings. Use a new label per measured iteration. Keep each invocation bounded and inspect results before selecting improvements.


### Current hosted trial tuning

The host explicitly selects Palabra Delta2 for English → French/Spanish/German, 40ms input packets and 1000ms renderer headroom. Gemini uses `gemini-4-live-translate` with its broader targets. `--palabra-input-chunk-ms` and `--render-headroom-ms` also retain 160/320ms and 240/500ms options for comparison. The source-video clock stays fixed per session (4500ms standalone default; hosted review uses Palabra 6000ms and Gemini 5500ms). Late translated utterances and tails are dropped; inspect source-slot counters rather than expecting complete speech.

The review player starts nothing on page load, pauses other clips when one plays, and offers chapters for the same-session switching recording. Use the existing site login. Review media directories are restricted to the service user; only allowlisted files below the runtime review root are served. Keep the recordings out of Git, including when updating submission text.

Audio gap investigation: inspect `source_timing.counts`. Missed-start utterances are silent by policy; in-slot silence reflects a delivery stall. Tails are discarded at the source deadline. There is no additional provider continuation reserve on the source-slot path. Keep trials sequential.

The shared host keeps complete 640×360 display framing and enables `LIVE_DUB_PROCESSING_REGION=0.2,0.1,0.6,0.6` for existing-channel sources. This enlarges only internal tracking and restores generated colour through its matte. The primary comparison clips have explicit posters and retain exactly the source-time window, with live deadline drops recorded in their timing counters. The full diagnostic capture remains linked.

Use `--repeat 3` (without `--source-window` or target changes) for a bounded continuous-source capacity check. It joins three copies without added silence between them, then drains once. The three-minute controller cap still applies.

The optional 720p fixture requires `prepare_media_trial.py --include-wide`; it is omitted by default to avoid allocating unused raw frames on the shared host.

Current canonical pose target: `LIVE_DUB_RENDER_FPS=20`, independent of native source/publish and current-frame registration/compositing at the received source cadence (up to 30fps), using 480×270 internal focus for 640×360 output. Failed overlays leave current original frames unchanged. Audio stays at 48kHz with fixed +4500ms source slots by default.

For the selected fixed-source review, prepare `scripts/prepare_media_trial.py --source ~/ben2.mov --encoded-source`, then add `--encoded-source --tail 5` to the bounded room-framed runner. This fixture clones three seconds of its first frame and five seconds of its last, uses no B frames, and preserves the unzoomed clip. The native source sends encoded H264 to save CPU; translated output still passes through the live renderer and an independent Agora receiver. MediaPipe runs in one spawned worker process within the inherited service slice.

The source/render workers use the same two-core cap with a 20ms quota period, reducing long throttle stalls without increasing the CPU allowance. The deployed render headroom is 1000ms, within Palabra 6000ms / Gemini 5500ms source delays. Full-frame publication retains every received source frame; tracking/render jobs may miss deadlines and then publish the original without an overlay.

Gemini catch-up experiments use `GEMINI_MAX_SPEECH_RATE=2.5` with `GEMINI_SOURCE_DELAY_MS=5500`, optional `GEMINI_TRANSLATION_VOICE=Charon` and `GEMINI_SOURCE_LANGUAGE_HINT=en`; Palabra keeps upstream Delta2 defaults and uses `PALABRA_SOURCE_DELAY_MS=6000` with optional local catch-up via `PALABRA_MAX_SPEECH_RATE=1.5`. Exact delay and applied speech rates are reported for every trial. Pre-warmed captures use `--lead 10` and its matching encoded fixture. Keep the preserved baseline when comparing speech intelligibility and verify both runtime EOF enforcement and received output. Experimental captures have visible render fallbacks and missing speech, so they do not replace the cleaner selected recordings automatically.

## Independent recording analysis

After native capture stops, run the opt-in analyzer inside `mouth-live.slice`:

```bash
uv run python scripts/analyse_recording.py .run/reviews/<batch>/<clip>.mp4 \
  --language fr --env-file /private/path/to/stt.env
```

The supplied private file must contain `SONIOX_API_KEY`. The script extracts audio from the final received MP4, uploads it to Soniox (`stt-async-v5` by default), saves timestamped independent tokens, deletes the remote job/file, and scans the entire decoded video for flat covers, black output and runs of identical frames. Audio silence/clipping and optional disagreement with provider captions are diagnostics, not a naturalness/translation/lip-sync guarantee. Read the transcript against the original, inspect problem frames and record unresolved omissions before promoting a clip. The script never loads provider captions as STT context. Private `.analysis.json` reports must stay ignored.

## Selectable visual recovery

The live selector offers `original` (default), `hold_overlay` and `freeze_frame`; authenticated same-origin POST `/api/session/{id}/recovery` with `{mode}` changes it without restarting translation, moving timestamps or clearing calibration. Held overlays retain their position and mouth pose while the current body/background continue. Full-frame holds pause the whole picture while audio continues. Neither counts as fresh animation. Before the first valid composite, and after Clear scene, all modes show original video. Inspect `held_overlay_frames`, `frozen_video_frames`, `longest_visual_hold_ms` and original-only counts.

Optional render headroom now includes 1500/2000ms and provider source delays through 8000ms. More headroom commits model audio earlier; raise source delay too when preserving the provider budget. The measured 1500ms/6500ms Gemini experiment still missed deadlines and suffered combined-slice quota throttling. The accepted Palabra settings remain 6000ms delay / 1000ms headroom. See validation before changing them.

## Presentation cover image

The narrated-film page can use an explicitly selected PNG or JPEG poster without changing the MP4. Review PNGs use the same authenticated, bounded-name and resolved-path checks as other review media; symlinks outside the review root are refused. Supplied cover art stays in ignored review storage. Preserve the prior poster and keep the video filename unchanged. A rebuilt presentation index must retain the chosen cover filename, rather than silently reverting to its generated first-frame JPEG. LinkedIn requires the cover to be selected separately through its video-thumbnail upload control; the website poster does not travel with an uploaded MP4.

For sharing a native MP4 preview, `scripts/add_video_cover.py --input <existing.mp4> --cover <supplied.png> --output <candidate.mp4>` prepends a two-second silent card. Run it within `mouth-live.slice`. It stream-copies the H264 demo and AAC packets, preserving the input start offset with an explicit concat inpoint and high-resolution movie timebase. Verify first video PTS zero, decoded body frame hashes, identical audio packets and an equal +2s timestamp shift before replacing the public file atomically. Preserve the previous file and shift presentation cue metadata by the same amount. The cover-bearing film is 5:17; the complete approved walkthrough still occupies the following 5:15. The original artwork remains unchanged. Messaging apps may retain thumbnails for an old upload; download and upload the updated MP4 for a fresh preview.
