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
- The model reads the immutable ledger through render headroom +240ms. Fixed source utterance slots start at source onset +4000ms; unready starts and excess tails are dropped. Both readers consume the same committed cuts/silence. See runtime design for the effective provider budget.
- Source VAD utterances own isolated prewarmed provider connections. This provides verified audio ownership for both providers. A Palabra target change waits for the playable source slot, then prepares a new target connection.
- Passive closed-mouth observations adapt the reference lower face to a live speaker without a prepared presenter asset.
- Original preview is live and silent. Dubbed video has a fixed 4-second source delay; provider translation latency varies.
- EGL rendering, isolated source tracking, optional GPU landmarks and optional GPU colour conversion share a bounded runtime rather than requiring a CUDA training environment.

The live composite covers calibrated skin across both cheeks and the chin, with a feather only at the lower-face boundary. Source muscle motion inside that opaque region is replaced; upper-face expression and rigid head pose remain live.

Palabra Delta2 is explicitly configured for English input to French, Spanish and German, with its recommended defaults. Standard mode retains the broader set. Gemini uses `gemini-4-live-translate` by default, with English echo available.

The live unlit mouth attenuates bright interior highlights and gently lifts cavity shadows separately from the captured skin atlas; tooth shading is a rendering concern independent of A2C coefficients.

## Lifetime and readiness

One controller admits one session for at most three minutes including startup. Calibration clears only through Clear scene. Current delayed source video continues at up to 30fps; failed/missing face replacement covers the processing region on that current frame. No old whole-frame snapshot is published. Canonical rig pose refresh is bounded separately, with current-frame registration and jaw warp. Speech activity follows committed translated PCM. Pressure stops media while keeping the controller available.

## Related Deep Dives

- [Runtime design and decisions](../../design.md)
- [Channel routing and readiness](../../channels.md)

Existing-channel input can use an internal processing region via `FocusedCompositor`. Only generated colour and its alpha matte return to the full original camera frame; the complete current source frame is preserved outside generated support or a degraded cover. This improves small-face registration without zooming the displayed view. Native resolution stays 640×360 on the shared host.

The calibrated matte extends below the chin onto upper-neck texture, with a curved feather and opaque generated-chin checks. Full-frame restoration carries jaw/neck warp support as well as generated skin; otherwise a static chin seam can remain even while translated output is silent.
