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

## Our measured latency includes local buffering

The latest selected Spanish Delta2 trial has about 1.84s to the voiced/resampled callback, then 1.60s local scheduling delay and about 3.51s to received energetic audio after source onset. Local scheduling is 160ms render headroom + 240ms mouth-model pose lead + 1200ms delivery reserve. The reserve was increased to tolerate measured stalls; it trades latency for continuity, not duration fitting.

Latest selected Gemini German/French received energetic onsets are about 2.60s/2.81s. Gemini uses 520ms local scheduling at this headroom (160 + 240 + 120). These are individual short trials, not latency percentiles or per-phrase guarantees. Earlier lower-buffer trials sometimes fit 2.5s. The fixed source-video buffer remains 2500ms; reliable end-to-end 2.5s dubbing is not established for either provider.

## What happens when translated audio runs late

The controller appends received translated PCM in order to one immutable timeline. New speech follows already queued speech; it is not mixed over it or cut at the nominal video deadline. With insufficient translated data, explicit silence is committed and later speech is scheduled safely beyond the model horizon. Both the mouth model and audio publisher read that same PCM.

Consequently, mouth/audio timing stays coupled, while source video remains at its fixed 2.5s delay. Body gestures and expressions can lead late words. Input continues to the provider; natural pauses or server-side catch-up may reduce lag, while sustained target-speech expansion can increase it. The tested one-minute streams suggest roughly real-time throughput, not a universal duration guarantee.

The local ledger has an eight-second retention bound; exceeding it currently fails the session. This is a local memory/queue bound, not a source-to-listener latency ceiling: upstream provider lag can exist with a short local queue. There is no source-phrase deadline scheduler or automatic joint audio/video latency recovery policy yet.

A dependable next stage needs source/phrase timing, measured end-to-end lag, a configurable base delay with a maximum-latency policy, and joint audio/video recovery at safe boundaries. Strict 2.5s, complete speech, and arbitrary late provider output cannot all be guaranteed. Delta2 speed handling should remain on the server as requested by support. Any future client audio transformation must precede both A2C and publication to preserve mouth/audio alignment.

## Requested replacement policy (implementation pending)

Ben subsequently chose strict source-clock slots: keep the camera moving at its original cadence, start translated utterances at source start + 2500ms, drop speech that misses its start deadline, and truncate unfinished old speech at the next utterance boundary. Lost speech is preferable to accumulating delay for this mode. Whole-frame neutral holds are not acceptable video recovery for this requirement. This replaces the earlier preserve-complete-speech FIFO behavior as the implementation target; the current backend has not yet been migrated. Accurate provider source timing must be verified before claiming sentence alignment, particularly for Gemini.
