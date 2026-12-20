# Gemini live translation and speech duration

The deployed adapter uses `gemini-4-live-translate`. [Google's model reference](https://docs.cloud.google.com/gemini/platform/models/gemini/4-live-translate#configuration), checked December 20, 2026, documents source-tone/pacing matching and fixed preset voices but no numeric speech-rate control. Custom reference voices are unsupported for this translation model; live-agent voice/pacing options must not be assumed to apply. Preset voice selection is not a duration-fitting control.

## Local speech fitting

`GEMINI_MAX_SPEECH_RATE` / `--gemini-max-speech-rate` enables bounded local pitch-preserving catch-up for Gemini only. `1` disables fitting (standalone default). Supported test ceilings are 1.25, 1.5, 1.6, 1.8, 2.0 and 2.5. The base rate is at most 1.1; the controller raises it only when queued, uncommitted speech would exceed a known next-source/EOF boundary, up to the selected ceiling. This is an experimental local policy, not a Gemini API setting. Palabra Delta2 defaults are unchanged.

Each utterance owns an external Rubber Band real-time converter, with threading disabled and pitch scale fixed to 1. Source PCM remains staged until `commit()`. Only future bytes are consumed and time-compressed; the model and publisher then read the identical committed result from their existing ledger. Known slot boundaries still fade and cut excess output. Source video, source starts and EOF share the same provider-specific fixed clock. `GEMINI_SOURCE_DELAY_MS` / `--gemini-source-delay-ms` selects 4500 (default), 5000, 5500, 6000, 6500, 7000 or 8000ms for Gemini; Palabra has its own delay option with a 4500ms standalone default. The current catch-up test uses 5500ms and leaves display framing unchanged. The model's 1240ms lookahead and the 1000ms render headroom remain inside that delay.

The shared host already supplies `librubberband.so.3`; no library or binary is bundled. Operators enabling this option must supply a compatible Rubber Band C API separately and follow that component's license. Without it, leave the rate at 1. Conversion is bounded per commit and converter state is released on utterance retirement, overflow and session close.

## Reading logs

Authenticated trial JSON includes `source_timing.speech_rate.utterances`: source duration, total received PCM duration, energetic received duration, played duration, maximum queued-to-remaining ratio and maximum applied rate. Late provider PCM can update a retired utterance's received counts. Storage retains at most 64 retired utterances.

`received_duration_ratio` includes silence and is not a spoken-word speed requirement. `voiced_duration_ratio` uses a 10ms RMS threshold and is only an energy-based lower bound. `max_required_rate` describes observed queued pressure at commit, not future audio that has not arrived. `max_applied_rate` is the actual local ceiling reached. Captions describe provider text and are not word-level audio alignment.

Fitting cannot repair missing first audio, provider stalls, inaccurate translation or material arriving after its deadline. Hard cuts remain the last resort when a translation cannot fit within the selected speed bound. Judge the recorded audio, not counters alone. Previous unmodified recordings stay available for comparison. Palabra has a separate default-off local fitting option capped at 1.5×; its vendor task settings stay unchanged. See [Palabra guidance](palabra-guidance.md).

`GEMINI_TRANSLATION_VOICE` optionally chooses a fixed supported preset (the current trial uses `Charon`) across utterance connections. This changes the voice and does not clone the speaker. `GEMINI_SOURCE_LANGUAGE_HINT=en` optionally supplies an English-source translation instruction, including short phrases and closings. Neither setting guarantees that a short utterance produces audio. Leave both blank for provider defaults.

Per-utterance `commit_deadline_ms`, `last_voiced_arrival_ms` and signed `last_voiced_delivery_after_commit_ms` distinguish delivery after the immutable commitment deadline from locally queued pressure. Negative values mean the last detected energetic provider chunk arrived before that deadline; they do not prove every word was played. `provider_streams` exposes bounded connection/drop counts and sanitized error types/numeric HTTP codes, without raw provider error strings. See [validation](validation.md) for the measured comparison and its remaining missing speech and visual fallbacks.

For bounded demonstrations, `run_media_trial.py --lead 10` can pre-warm using ten seconds of silent closed-frame source before the actual content window. Prepare the corresponding encoded fixture with `prepare_media_trial.py --encoded-source --lead 10`. The first tracker observation has a bounded ten-second cold-start allowance; subsequent observations retain their two-second deadline.

Already received quiet PCM below RMS32 keeps at most 200ms per run; it does not remove missing network time or request a different provider voice. At a known boundary the fitter targets an ending up to 200ms early, capped at a quarter of the slot, to absorb codec/receiver tail tolerance. Starts stay fixed. A shallow first buffer bypasses conversion rather than moving onset. `queued_quiet_removed_ms` and `speech_fit_cpu_ns` distinguish local pause removal and measured fitter CPU from provider delivery.
