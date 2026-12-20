# 02 Architecture

> Follow source media through translation, generated mouth rendering and Agora publication.

## Data flow

```text
Camera or selected Agora publisher
  -> native subscriber -> normalized video -> delayed face composite
                       -> source audio -> Gemini / Palabra
Translated PCM -> immutable ledger -> publisher audio
                                  -> A2C -> mouth coefficients -> composite
Composite + translated audio -> separate Agora output -> browser
```

## Decisions

- Source and output use separate channels to avoid subscribing to generated output as input.
- Publisher and model readers consume the same committed translated samples; hashes compare equal sample positions.
- The model reads the ledger through render headroom + 240ms so both poses around a frame's presentation time exist when rendering starts. New speech begins beyond that read by a bounded provider reserve: Palabra 1200ms, Gemini 120ms. With 160ms headroom the first chunk plays 1600ms/520ms after arrival respectively. Palabra trades extra latency for tolerance of measured delivery stalls.
- A Palabra session changes between switchable targets (`SWITCH_TARGETS`, the targets enabled for its selected model) with `set_task` on the existing connection, only at a phrase boundary: Palabra truncates a phrase that is still in flight. Acknowledgement position and per-phrase segment binding decide which audio reaches the ledger.
- Passive closed-mouth observations adapt the reference lower face to a live speaker without a prepared presenter asset.
- Original preview is live and silent. Dubbed video has a fixed 2.5-second source delay; provider translation latency varies.
- EGL rendering, optional GPU landmarks and optional GPU colour conversion share a bounded runtime rather than requiring a CUDA training environment.

The live composite covers calibrated skin across both cheeks and the chin, with a feather only at the lower-face boundary. Source muscle motion inside that opaque region is replaced; upper-face expression and rigid head pose remain live.

Palabra Delta2 is explicitly configured for English input to French, Spanish and German, with its recommended defaults. Standard mode retains the broader set. Gemini uses `gemini-4-live-translate` by default, with English echo available.

The live unlit mouth attenuates bright interior highlights and gently lifts cavity shadows separately from the captured skin atlas; tooth shading is a rendering concern independent of A2C coefficients.

## Lifetime and readiness

One controller admits one session. Its lifetime includes startup and is capped at three minutes. Warm-up, replacement active and degraded states describe visual readiness separately from output FPS. Degraded publication freezes a validated closed-mouth frame; only initial calibration waits blank. Clear scene explicitly replaces calibration while keeping the previous closed whole frame visible; motion and tracking loss never clear it automatically. Translated-PCM activity gates idle poses to neutral, independently of the microphone. Pressure closes media and blocks new starts while leaving the HTTP controller available. Provider sending has a bounded queue independent of video ingest.

## Related Deep Dives

- [Runtime design and decisions](../../design.md)
- [Channel routing and readiness](../../channels.md)

Existing-channel input can use an internal processing region via `FocusedCompositor`. Only generated colour and its alpha matte return to the full original camera frame; closed holds keep the whole matching frame. This improves small-face registration without zooming the displayed view. Native resolution stays 640×360 on the shared host.

The calibrated matte extends below the chin onto upper-neck texture, with a curved feather and opaque generated-chin checks. Full-frame restoration carries jaw/neck warp support as well as generated skin; otherwise a static chin seam can remain even while translated output is silent.
