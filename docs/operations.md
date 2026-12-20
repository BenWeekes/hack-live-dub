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

The original preview is live and silent. The dubbed view explicitly identifies its 2.5-second source delay. Inspect source capture/sending FPS, native subscriber interval FPS and received/displayed output separately. Native admission uses SDK timestamps with a two-frame burst allowance; callback arrival jitter alone must not thin valid 30fps input.

Delivered output FPS does not measure generated-mouth coverage. Inspect warm-up sample count, active/degraded state, replacement share and source-return runs. Pose, texture and render deadlines can require a closed-mouth snapshot hold even when received output remains 30fps. Look for neutral_hold_frames and the paused status. The publisher does not select raw source-mouth frames when degraded.

For missing translation, check input audio level/mute state, provider task status, translated-audio counters and output playback mute. Named component errors retain allowlisted categories/codes and numeric websocket closure codes. Raw provider descriptions, URLs and keys must not be surfaced. Palabra code 202103 indicates session revocation; investigate account/session state rather than silently replaying speech or switching providers. Accepted speech may finish after input mute. For a language switch that stays pending or fails, read `language_switch` in the report: `phase` is `draining` while a dubbed phrase is still open at the provider or queued locally, `error.reason` names a refused, unsent or unacknowledged update, and `dropped_chunks` counts audio that was not for the active target (`inactive_target`) or came from an earlier segment in the same language (`earlier_segment`). `audio_underruns` counts every phrase start after the first, so compare it with the number of phrases before reading it as mid-phrase gaps. `pose_late_frames` counts rendered frames whose following mouth mark had not arrived when rendering started; a share above a few percent of `rendered_frames` means the model read is running late on that host. Use headphones to test physical-room feedback separately from translation routing.

Private session logs/reports live under ignored `.run/sessions/` with restricted directories. Closed report archives omit captions. Provider credentials stay in private ignored settings and must not appear in browser configuration, API responses or logs.

## Hackathon build

The public repository is `BenWeekes/hack-live-dub`. The deployed code includes the reviewed local language-switching implementation from `live-dub-preview`, event branding, the HTML pitch and mouth highlight shading. The pitch is available at `/live-dub/pitch.html` behind the same site login. Public source and the supplied recording are in GitHub; model weights and settings remain private.

On this host, `.venv` reuses the already installed matching locked environment to avoid duplicating large dependencies on a nearly full disk. The service invokes `python -m live_dub.live_server` from the hack checkout, so Python loads this checkout's code. New installations use `uv sync --frozen` normally. The native SDK library directory remains an explicit external service setting; the binary and landmark task are in ignored local directories.

Do not reduce the 5 GiB free-space admission threshold to force a recording. If other work fills the host disk, media admission will refuse new sessions until space is restored. Check disk headroom before a demo.

## GPU runtime checks

The service uses the installed NVIDIA EGL runtime matching the loaded kernel driver. A stale private `LD_LIBRARY_PATH` or `__EGL_VENDOR_LIBRARY_FILENAMES` override can make EGL report zero devices even while `nvidia-smi` works. Compare driver versions and run a short EGL check before admitting a media test. Remove obsolete overrides in a service-specific drop-in; do not change shared GPU libraries or reload drivers. Keep the thread limits and `mouth-live.slice` placement.


## Clearing the face reference

Press **Clear scene** during a session to collect a new closed-mouth reference without restarting translation or changing language. Close your mouth naturally for eight admitted observations. The previous closed whole frame stays frozen until the new reference is ready. Head movement and brief or sustained tracking loss do not clear the reference automatically. Use this button when changing speaker or camera setup; Reset still stops the whole session.


## Reviewing bounded media trials

Review outputs live at `/live-dub/review/<batch>/` behind the existing site login. Recordings, captions and summaries stay in ignored `.run/reviews/`, never Git. Each trial identifies provider, target, source framing, code revision and whether translated audio and generated video were actually produced. A completed transport is not automatically a quality pass. Summaries distinguish a translation-only result with no calibrated replacement.

The opt-in runner is `scripts/run_media_trial.py --provider <palabra|gemini> --language <code> --label <unique-label> --framing room --source-window`. First run `scripts/prepare_media_trial.py --source ~/ben2.mov` inside the same slice. The runner uses the full-frame `ben2-fixture`; historical `ben2-framed` raw media under `.run/`; face framing is the documented fixed crop of Ben's supplied 1920×1080 clip, not a renderer-quality change. Run it inside the existing shared slice with single-threaded BLAS/OpenMP settings. Use a new label per measured iteration. Keep each invocation bounded and inspect results before selecting improvements.


### Current hosted trial tuning

The host explicitly selects Palabra Delta2 for English → French/Spanish/German, 40ms input packets and 160ms renderer headroom. Gemini uses `gemini-4-live-translate` with its broader targets. `--palabra-input-chunk-ms` and `--render-headroom-ms` also retain 160/320ms and 240ms options for comparison. The source-video buffer stays fixed at 2500ms. Audio delivery remains provider-dependent; the review page shows measured onset misses rather than claiming a fixed speech latency.

The review player starts nothing on page load, pauses other clips when one plays, and offers chapters for the same-session switching recording. Use the existing site login. Review media directories are restricted to the service user; only allowlisted files below the runtime review root are served. Keep the recordings out of Git, including when updating submission text.

Audio gap investigation: inspect `audio_delivery` arrival/start/gap summaries and `midphrase_audio_underruns`, not total underruns alone. New Palabra speech has a 1200ms continuation reserve beyond the model horizon; Gemini and older v3/v4 recordings use 120ms. Keep bounded media trials sequential and avoid overlapping GPU tests, browsers or compilation with timing measurements.

The shared host keeps complete 640×360 display framing and enables `LIVE_DUB_PROCESSING_REGION=0.2,0.1,0.6,0.6` for existing-channel sources. This enlarges only internal tracking and restores generated colour through its matte. The primary comparison clips have explicit posters and retain only the source-time window plus any late spoken ending, with that overrun stated. The full diagnostic capture remains linked.

Use `--repeat 3` (without `--source-window` or target changes) for a bounded continuous-source capacity check. It joins three copies without added silence between them, then drains once. The three-minute controller cap still applies.

The optional 720p fixture requires `prepare_media_trial.py --include-wide`; it is omitted by default to avoid allocating unused raw frames on the shared host.

Current visual target: `LIVE_DUB_RENDER_FPS=20`. The chin/neck update increases per-frame work; the 20fps target avoids frequent closed-frame deadline holds within the combined two-core limit. Audio stays at 48kHz and source-video delay stays 2500ms. The optional analytic warp support mask avoids a full-frame RGB difference reduction each frame.
