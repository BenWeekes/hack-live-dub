# Palabra guidance and live delay policy

Ben supplied the vendor support message on 2026-12-20. Rollout promises below are support guidance, not independently confirmed account capabilities; the message does not date its “this week” or February plans. Published [Delta2 settings](https://docs.palabra.ai/docs/streaming_api/recommended_settings_delta2) were checked on 2026-12-20.

| Area | Vendor guidance / current implication |
| --- | --- |
| Player-name glossaries | Support promised a rollout this week. The published page now describes ASR and translation glossaries. Confirm account availability and test actual names before claiming success. |
| Hotwords | Under test according to support; the published page still says recognition hotwords are unsupported. Keep disabled pending confirmation. |
| Two voices | Support confirms Delta2 cloning works; diarization must also be enabled for two speakers. Two consistent preset voices are recommended over on-the-fly cloning. Voice changes may lag up to one sentence; await the promised configuration link before adding speaker-to-voice bindings. Current Ben trials have one speaker and intentionally disable both cloning and diarization. |
| Model selection | Omitted `translation_model` retains Standard. Our Delta2 tasks explicitly set `delta2`; no automatic downgrade occurs. |
| Provider latency | About 1s at the fast end, about 3s on average; support calls its reported 2.6s median plausible. This is not a 2.5s guarantee and is not our complete receiver latency. |
| Duration fitting / speed | No duration-fit setting. Speed control is applied server-side to delivered WebSocket audio. Keep Delta2 defaults; support expects a forthcoming update to reduce speed fluctuations. No unsupported client queue/tempo overrides are added. |
| Turkish | Planned for February, year unspecified in the message. English→Turkish uses Standard until Delta2 support is confirmed. |
| Broadcaster | Support recommends Standard with `original_delay_seconds`. Each translated phrase waits until source start plus delay; late phrases start ASAP and catch up. This is Broadcaster behavior, not a feature our current compositor already implements. |

## Current timing policy

Both providers use source VAD slots with one prewarmed connection per utterance. Source pauses reset provider context. Palabra slots start at source onset plus a fixed session delay (4500ms default; hosted review 6000ms); unready starts are dropped completely and unfinished tails are cut before the next source utterance. No additional Palabra continuation reserve or unsupported provider speed control is applied. At the hosted 1000ms render headroom the model must commit about 1240ms early, leaving about 3.26 seconds for first voiced provider audio at the default delay, or 4.76 seconds with the 6000ms buffer. This cannot guarantee complete speech from a provider averaging around three seconds.

The standalone Palabra adapter retains its in-place `set_task` support and vendor defaults. The live wrapper changes target by preparing a fresh connection after its source slot finishes. Gemini uses connection ownership because its tested continuous response did not provide verified audio/source association. Source VAD boundaries are pause-based, not semantic sentence or per-word timestamps.

Current source video continues at its fixed delay. Failed replacement leaves that original frame unchanged; no grey cover or old whole-frame snapshot is substituted. See [runtime design](design.md) for the timing and resource contracts and [validation](validation.md) for recorded evidence and limits.

## Optional local catch-up

`PALABRA_MAX_SPEECH_RATE` / `--palabra-max-speech-rate` selects 1 (disabled default), 1.1, 1.2, 1.3 or 1.5. This changes only already received, uncommitted PCM locally with the same single-threaded pitch-preserving converter used by Gemini. Base rate stays 1; known next-source/EOF boundaries drive catch-up. Delta2 task settings and provider defaults remain unchanged. The optional external Rubber Band library and its license are required when enabling fitting. Quiet-run trimming and bounded ending reserve apply on this local path; source starts, video and model/publisher ledger remain on the same clock. See [Gemini guidance](gemini-guidance.md) for shared converter/diagnostic details. No speed setting guarantees missing or late words can be recovered. Final received recordings must be checked independently before selection.

`PALABRA_SOURCE_DELAY_MS` / `--palabra-source-delay-ms` selects 4500 (default), 5000, 5500, 6000, 6500, 7000 or 8000ms. This one value drives both video and audio slots, including finite EOF. Raising it improves delivery readiness but cannot by itself shorten a translated phrase. The hosted 6000ms/1.5× review is experimental; its STT and frame checks, including unresolved words, are recorded in validation.
