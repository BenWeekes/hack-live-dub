# 06 Interfaces

`POST /api/start` accepts optional `video_recovery: original|hold_overlay|freeze_frame` (default original). Change it live through authenticated, same-origin `POST /api/session/{id}/recovery` with `{mode}`. `/api/config` lists modes; Start/status return the active mode. Invalid settings fail before provider startup. Closed sessions refuse changes. [Runtime design](../../design.md) owns the image/clock/cache contract.

> Identify the HTTP, Agora, provider and external-model boundaries.

## Control API

Paths are backend-relative; the public prefix is `/live-dub/`.

| Method/path | Purpose |
| --- | --- |
| GET `/review/{batch}/` | Authenticated recorded trials and allowlisted files under ignored runtime storage |
| GET `/api/config` | Public app settings and provider/language choices after authorization |
| POST `/api/start` | Select provider/language/source and create a session |
| GET `/api/session/{id}` | Report status and refresh heartbeat |
| POST `/api/session/{id}/input` | Set translator input mute and optional AEC telemetry |
| POST `/api/session/{id}/language` | Ask a Palabra session to change to another switchable target at a source pause with old streams draining independently; 400 outside `switchable` |
| POST `/api/session/{id}/source-window` | Bind a declared file source to its original publisher epoch before speech |
| POST `/api/session/{id}/scene` | Explicitly clear the face reference while translation continues |
| POST `/api/session/{id}/stop` | Close current media work |

Mutations require the exact configured Origin. The server accepts one session globally. Start settings are validated in `channel.py`; reports are defined by `LiveSession.report()` and consumed by `web/app.js`.

## Media and inference

- Authenticated, exact-Origin `POST /api/browser-token` accepts only provider/language
  and returns a single-use temporary credential with no-store headers.
  `POST /api/browser-token/{id}/stop` releases an owner-bound lease. No audio is proxied.
  [Provider scopes, lifetime and rate limits](../../browser-provider-tokens.md).
- Authenticated `/browser-mouth/{manifest.json,rig.json,reference.json,reference.mp4}`
  and allowlisted `languages.json`, `language-{fr,es,de,en}.json` and
  `audio-{fr,es,de,en}.m4a` serve only the prepared demonstration assets in ignored runtime storage. No trained
  model is exposed. [Browser composite scope](../../browser-mouth-composite.md).

- `/browser-test.html` starts client-only visual work after explicit Start; normal
  visual replay calls no session API. The separate provider button mints a temporary
  credential. Authenticated `/browser-assets/face_landmarker.task` serves only the
  configured public landmark task. It cannot serve A2C weights or arbitrary paths.
  [Diagnostic scope and reports](../../browser-pipeline-test.md).

- Agora carries browser media directly; HTTP carries controls and diagnostics.
- Input supports numeric UIDs or string accounts and a selected publisher only. Other apps require caller-supplied viewer and observer tokens.
- Input video normalizes to the configured bounded 16:9 size (640×360 on the shared host), at up to 30fps. The output publisher has a distinct randomly named channel.
- Existing-channel `/api/start` can declare a bounded `source_window` for a finite recording: preparation lead and clip duration in integer milliseconds. Its known EOF is enforced by the live scheduler; normal live sources omit it.
- The PCM ledger uses 48kHz mono PCM16; model and publisher have independent sample-index readers.
- Palabra receives English as 16kHz PCM and returns 24kHz PCM tagged with language, transcription id and `last_chunk`. `set_task` is acknowledged with `task_status` or refused with `error`; the adapter matches answers to commands in order.
- A2C is a local external ORT file with the shape contract in setup; no remote A2C service or weights are distributed.
- Native Python/Go communication uses bounded binary packets and private configuration, not a public API socket.

## Related Deep Dives

- [Control and native contracts](../../design.md)
- [Agora tokens, routing and mute behavior](../../channels.md)
- [External model contract](../../setup.md)

`source: reference` on authenticated same-origin Start selects only the fixed prepared
Ben fixture in a server-generated input channel. `/api/config.reference_available`
controls admission. `POST /api/session/{id}/reference` explicitly begins its bounded
loop after the output viewer joins; optional `preview_position_ms` aligns the local
preview phase. `reference_loop: false` retains a finite replay. Start for every source accepts
`appearance_mode: baseline|progressive_skin|colour|nearest|blend|personal|auto` and
validated `appearance` overrides; baseline is default. Live same-origin authenticated
`POST /api/session/{id}/appearance` changes controls without restarting media. Authenticated
`/reference-source.mp4` serves only the fixed original preview, and
`/api/session/{id}/appearance/{index}.jpg` serves bounded private source captures and neutral material
previews with scene-generation checks and no-store. The session owns publisher cleanup. [Source/timing](../../server-reference.md).
`/browser-baseline/9aae0fa/` serves an allowlisted, prepared previous browser visual
test behind the same authentication. It cannot serve arbitrary commits, files or weights.

The dubbed-pane fullscreen control expands the current video with contain framing;
it starts no capture/session and changes no media clock.

[Server mouth lab](../../server-mouth-lab.md) defines settings, evidence clocks,
freeze/reset semantics and image/usage report distinctions.
