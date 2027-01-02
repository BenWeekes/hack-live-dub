# 07 Gotchas

> Avoid confusing a working transport with continuous convincing mouth replacement.

## Visual quality and timing

- Received FPS is not generated coverage. On a missing, invalid or stale overlay, the default sends the exact current original frame. Optional held-overlay and frozen-frame modes retain old visual content while audio continues; inspect their separate counters. Inspect replacement share and `source_passthrough_frames`; original mouth motion can be visible in these frames.
- No synthetic grey rectangle or full-frame cover is used on live failures. Independent full-detection references and bounded current-frame retries improve overlay availability. Flow observations must never become references for later flow.
- Warm-up needs eight natural closed-mouth observations. Before the first valid composite every mode shows original video. Later gaps follow the selected recovery mode; held face position and mouth pose can drift, while whole-frame holds pause the picture beneath continuing audio. Clear scene discards calibration and held images.
- Source video and admitted utterance starts use the same fixed session delay: 4500ms by default, optionally longer per provider. Late utterances/tails are dropped; source VAD boundaries are not semantic sentence/word timestamps. Missing speech is an explicit tradeoff.
- Broader lower-face replacement suppresses source cheek/chin motion inside its opaque core. The feathered boundary, pose changes and occlusions still need evaluation; this is not full-head expression replacement.
- The original preview is deliberately silent and live. Do not add its source audio to translated playback.

## Audio and controls

- Headphone use avoids physical speaker-to-microphone feedback. Requested browser AEC is not proof of echo-free acoustics.
- Input mute may leave already accepted speech to finish. Playback mute changes only local listening, not generated output publication.
- Provider backpressure can drop old unsent source audio; inspect drop/underrun counters.
- Provider and source choices are fixed until the session ends, and so is the language in a Gemini session. A Palabra session can switch only among the configured model’s targets (French/Spanish/German in Delta2 mode); add a target there only after it passes the provider sweep in validation. Tokens must cover that session; renewal is not implemented.
- Never send a Palabra target update while a phrase is in flight: the provider cuts that phrase off and can drop the next part. The slotted runtime prepares a separate target stream and hands over at a source pause, retaining old utterances on their own streams. Target selection precedes hearing its audio by the fixed output delay.
- Translated audio can arrive in bursts. The live source-slot path uses 1000ms render headroom, not the older Palabra continuation reserve. Missing in-slot data produces silence; late utterances and excess tails are dropped. Historical queue measurements do not describe this path.

## Runtime

- The service handles one face/publisher at a time. Existing encrypted Agora streams needing extra media keys are unsupported.
- A faulty EGL/driver can hang context work. Use process limits; do not repair shared GPU drivers as part of a demo change.
- Resource admission can refuse starts while the page remains healthy. Preserve this behavior rather than disabling safeguards to remove a 503.
- All heavy tests share the same two-core parent budget with the app.

## Related Deep Dives

- [Validation and quality limits](../../validation.md)
- [Readiness and counters](../../channels.md)
- [Operations](../../operations.md)

- Current comparison files remove calibration padding and enforce the declared source end in published PCM. Source-slot cuts are intentional and must be disclosed; a file trim alone is not evidence that the live runtime enforced a deadline.
- Internal focus preserves full display framing but requires the face to remain within its configured region. High-resolution native transport can exhaust the shared two-core CPU limit; keep this deployment at 640×360.

- Keep the chin and upper neck visible during closed-mouth calibration. The seam treatment extends captured texture beneath the jaw; a neck reference outside the source frame is refused. This does not establish occlusion or profile robustness.

- A fixed 4.5s source-video buffer is not a translation SLA. Source utterance slots enforce starts and drop late speech/tails; they can lose words and do not supply semantic word alignment. See [provider guidance](../../palabra-guidance.md).

Optional local speech fitting changes only future uncommitted PCM and trims already received near-zero quiet, preserving pitch and the shared model/publisher ledger. Gemini has an experimental ceiling up to 2.5× with a separate fixed delay; Palabra has a separate optional ceiling up to 1.5×; this cannot guarantee complete translated speech. Inspect per-utterance required/applied rates, quiet removal, deadline reserve, last voiced arrival and sanitized provider errors, and listen to the comparison before promoting a test. Preset voice and source-language hints are optional translation settings, not API speed controls.

The real-mouth image bank is experimental: sparse/unsupported states retain the mesh,
and multi-image blending can soften or ghost teeth. Earlier-state texture selection
is not anatomical or phonetic correctness. Judge the frozen-bank comparison visually.

Server photo modes are explicit R&D: the Ben mouth is only 19–27 native pixels,
source tooth colour can remain unknown, and the cost guard may latch to mesh on the
shared host. Capture count is neither application coverage nor visual improvement.
Use the server lab's actual donor/transition/guard reports and preserve Baseline.
[Server mouth lab](../../server-mouth-lab.md).

GPU readiness requires an actual EGL/device check; missing GSP firmware can leave the HTTP controller healthy while rendering fails. See [operations](../../operations.md#gpu-runtime-checks). Offline software comparisons must declare their backend.
