# 07 Gotchas

> Avoid confusing a working transport with continuous convincing mouth replacement.

## Visual quality and timing

- Received 30fps can include closed-mouth snapshot holds. Check generated share, neutral-hold frames and degraded state; holds are not successful articulation. The current moving-source comparison uses one short, face-framed Ben clip. It does not establish robustness for different subjects, lighting or occlusion.
- Warm-up needs admitted natural closed-mouth samples. Large poses, occlusions, scene changes and inadequate texture can prevent replacement. These freeze a closed-mouth whole frame. Only initial calibration waits blank; use Clear scene to replace the reference when needed. No scene-motion or tracking-timeout reset runs automatically.
- The 2.5-second delay applies to dubbed source video; some measured first-audio onsets exceed it. Translation availability varies by provider; independent French STT and perceptual phoneme alignment remain separate checks.
- Broader lower-face replacement suppresses source cheek/chin motion inside its opaque core. The feathered boundary, pose changes and occlusions still need evaluation; this is not full-head expression replacement.
- The original preview is deliberately silent and live. Do not add its source audio to translated playback.

## Audio and controls

- Headphone use avoids physical speaker-to-microphone feedback. Requested browser AEC is not proof of echo-free acoustics.
- Input mute may leave already accepted speech to finish. Playback mute changes only local listening, not generated output publication.
- Provider backpressure can drop old unsent source audio; inspect drop/underrun counters.
- Provider and source choices are fixed until the session ends, and so is the language in a Gemini session. A Palabra session can switch only among the configured model’s targets (French/Spanish/German in Delta2 mode); add a target there only after it passes the provider sweep in validation. Tokens must cover that session; renewal is not implemented.
- Never send a Palabra target update while a phrase is in flight: the provider cuts that phrase off and can drop the next part. A switch selected mid-phrase stays pending until the dub has played out.
- Translated audio can arrive in bursts. Palabra uses a 1200ms continuation reserve for measured stalls beyond one second; longer stalls can still interrupt audio. It adds 1080ms versus older selected recordings; Gemini retains 120ms. `audio_underruns` includes ordinary phrase starts; inspect `midphrase_audio_underruns` and bounded `audio_delivery` summaries to distinguish them.

## Runtime

- The service handles one face/publisher at a time. Existing encrypted Agora streams needing extra media keys are unsupported.
- A faulty EGL/driver can hang context work. Use process limits; do not repair shared GPU drivers as part of a demo change.
- Resource admission can refuse starts while the page remains healthy. Preserve this behavior rather than disabling safeguards to remove a 503.
- All heavy tests share the same two-core parent budget with the app.

## Related Deep Dives

- [Validation and quality limits](../../validation.md)
- [Readiness and counters](../../channels.md)
- [Operations](../../operations.md)

- The comparison page removes calibration/silent padding, but preserves translated endings that exceed the input-length delayed window. `speech_overrun_ms` is a genuine timing miss; matching duration by dropping or retiming words is not a live validation pass.
- Internal focus preserves full display framing but requires the face to remain within its configured region. High-resolution native transport can exhaust the shared two-core CPU limit; keep this deployment at 640×360.

- Keep the chin and upper neck visible during closed-mouth calibration. The seam treatment extends captured texture beneath the jaw; a neck reference outside the source frame is refused. This does not establish occlusion or profile robustness.

- A fixed 2.5s source-video buffer is not a 2.5s translation SLA. Late PCM queues without voice overlap; the mouth follows it while body gestures can lead. Local retention bounds do not cap upstream lag. Source-phrase deadlines and joint A/V delay recovery remain unimplemented; see [provider guidance](../../palabra-guidance.md).
