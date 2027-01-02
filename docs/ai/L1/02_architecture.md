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
- The model reads the immutable ledger through render headroom +240ms. Fixed source utterance slots start at source onset plus the session delay (4500ms default; optional longer provider buffer); unready starts and excess tails are dropped. Both readers consume the same committed cuts/silence. See runtime design for the effective provider budget.
- Source VAD utterances own isolated prewarmed provider connections. This provides verified audio ownership for both providers. A Palabra target change prepares a new connection ahead of a source pause; earlier utterances keep their own streams/slots and do not block handover on queued playback.
- Passive closed-mouth observations adapt the reference lower face to a live speaker without a prepared presenter asset.
- Original preview is live and silent. Dubbed video has a fixed session source delay (4500ms default; each provider can be configured longer); provider translation latency varies.
- EGL rendering, isolated source tracking, optional GPU landmarks and optional GPU colour conversion share a bounded runtime rather than requiring a CUDA training environment.

The live composite covers calibrated skin across both cheeks and the chin, with a feather only at the lower-face boundary. Source muscle motion inside that opaque region is replaced; upper-face expression and rigid head pose remain live.

Palabra Delta2 is explicitly configured for English input to French, Spanish and German, with its recommended defaults. Standard mode retains the broader set. Gemini uses `gemini-4-live-translate` by default, with English echo available.

The live unlit mouth attenuates bright interior highlights and gently lifts cavity shadows separately from the captured skin atlas; tooth shading is a rendering concern independent of A2C coefficients.

## Lifetime and readiness

One controller admits one session for at most three minutes including startup. Calibration clears only through Clear scene. Current delayed source video continues at up to 30fps; failed/missing face replacement leaves that exact original frame visible by default. Explicit optional modes hold the last face overlay or freeze the last complete frame while audio continues. No synthetic cover is generated. Canonical rig pose refresh is bounded separately, with current-frame registration and jaw warp. Speech activity follows committed translated PCM. Pressure stops media while keeping the controller available.

## Related Deep Dives

- [Runtime design and decisions](../../design.md)
- [Channel routing and readiness](../../channels.md)

Existing-channel input can use an internal processing region via `FocusedCompositor`. Only generated colour and its alpha matte return to the full original camera frame; the complete current source frame is preserved outside generated support, and everywhere when the overlay is unavailable. This improves small-face registration without zooming the displayed view. Native resolution stays 640×360 on the shared host.

The calibrated matte extends below the chin onto upper-neck texture, with a curved feather and opaque generated-chin checks. Full-frame restoration carries jaw/neck warp support as well as generated skin; otherwise a static chin seam can remain even while translated output is silent.

## Current-frame video design

```text
Source frame + original PTS
  -> bounded session buffer D -> publish that frame once at repaired PTS +D
  -> spawned tracker -> full detections (~10Hz after calibration)
  -> render owner at 1000ms headroom
       exact detection admitted?
         yes -> current-frame composite
         no  -> track up to 3 full detections onto this current image
                forward/backward checks + same rigid/frontal gates
       valid composite + matching source/identity -> publish generated result
       otherwise -> selected original/held-overlay/frozen-frame mode; count degraded
```

Full detections own the reference store. Flow estimates are used for their current frame only and are never chained into future references. Future source observations may already be buffered, but their image pixels never become current output skin/body pixels. Only the calibrated generated atlas/rig supplies replacement colour. The internal focused region is restored by a support matte into the complete original frame; the page layout and display framing are independent of tracking resolution.

The current original is the base image for original and held-overlay modes; an explicitly selected full-frame hold repeats the last valid complete composite. By default an unavailable, invalid or stale overlay is omitted, leaving original mouth motion visible; no dark rectangle is synthesized. Held images are scoped to the last published valid source/identity and cleared on scene change. `source_passthrough_frames` and source-return runs measure this degraded state separately from generated replacement. Recover a transient observation failure using another independently verified current-frame registration; do not freeze a whole frame, relax frontal/coverage gates, or shift the audio clock to conceal it. See [runtime design](../../design.md) for ownership and [validation](../../validation.md) for measured limits.

Calibration and its eight admitted closed-mouth samples persist through transient render/tracking failures. Readiness is scoped to the identity revision; a scene-generation boundary guards queued/in-flight rendering before and after owner work. Rejected direct poses must agree with recovery geometry, and neighbour crops are lazy. Clear scene explicitly invalidates the identity. Prepared output is admitted only for its matching source frame and current identity revision. The shared two-core budget bounds tracking/render/native work; transport FPS alone is not generated-face continuity.

Optional provider-local duration fitting sits between staged provider PCM and immutable ledger commitment. A per-utterance, single-threaded Rubber Band converter changes speech tempo with pitch scale fixed at 1; source slots, video PTS and both ledger readers retain one timeline. Unready starts, late deliveries and speech exceeding the configured rate ceiling still drop. Palabra retains its upstream defaults with separate optional local fitting capped at 1.5×. [Gemini guidance](../../gemini-guidance.md) owns the external dependency, rate settings and diagnostic interpretation.

Valid publisher timestamps preserve cadence, checked against recent active-video frame periods and common SDK timestamp deltas. Static warm-up gaps cannot teach the active-video cadence; bounded rejection events expose clock repairs. Rejecting one bad metadata timestamp never rebases every later frame. A verified-cadence fallback avoids squeezing a burst of frames into a few milliseconds; the original anchor still binds finite-source EOF. The hosted review uses fixed 5500ms for Gemini and 6000ms for Palabra; both its slots and video use that same session value.

The live default retains its initial neutral reference. A default-off `progressive_appearance` compositor option and operator CLI flag can refine calibrated stable exterior material from explicitly source-timed quiet observations, with frozen geometry and protected lip core. A single bounded CPU worker calculates material changes; only the render owner uploads them, after generation, identity and source-time checks. Live appearance controls can explicitly enable it for any source; backend defaults remain off. Paced native timing and perceptual benefit remain rollout gates. [Progressive appearance](../../progressive-appearance.md) owns this experimental path.

The local WebGL2 experiment replays cached articulation on a canonical demonstration rig; tracking, inference, face compositing and RTC remain outside that browser slice. Its client bundle is loopback-only. The separate default-off calibrated-size experiment changes one post-calibration admission check while retaining frontal/support guards. These experiments do not change the hosted pipeline defaults; their owners describe measured boundaries and remaining gates.

The product target is a standalone in-repo live Agora subscriber with local tracking, session rig/texture calibration, A2C and GPU mouth compositing. Adapt only needed Trulience reference components; do not depend on its whole client. Test WebGPU plus local JS/WASM alternatives before assigning a stage to the server. Server assistance requires measured browser/device limitations. Preserve full-frame appearance parity, source/sample clocks, manual identity reset and a single articulation/mixer chain. [Integration target](../../browser-render-replay.md#product-integration-target).

The browser test implements the visual slice with local tracking, up to eight GPU
texture captures, a median neutral shape, canonical mesh rendering and an inverse-map
full-frame composite. Reference mode loops cached French/Spanish/German/English articulation/audio; other inputs
currently use a neutral pose. Mouth colour evidence can adapt bounded materials; its source crops stay local. A separate
[direct-provider audio trial](../../browser-provider-tokens.md) uses temporary credentials.
This does not connect provider output to local A2C, a delayed mouth timeline or output RTC. [Browser mouth owner](../../browser-mouth-composite.md).

The browser default refines a coarse detection on the same native-source face crop;
full-frame detail options and CPU/GPU delegates remain available. Current source
silhouette support independently bounds atlas capture, compositing and jaw sampling,
preserving surrounding scene pixels. Tooth material uses accepted source colour as its
base with retained texture shading. [Tracking scope and comparison](../../browser-tracking.md).

Browser interior materials can match the selected history palette for teeth, tissue and
cavity with bounded neutral contrast. Opening controls learn a source range and fit
translated rig amplitude geometrically; they do not copy source articulation or change
audio/video clocks. [Material and range owner](../../browser-mouth-composite.md).

Optional browser image-bank modes warp earlier photographed mouth interiors/lips to
translated contours, blend bounded local states, and fit lip thickness/simple lighting.
The default mesh and current-scene support remain. A frozen-bank held-out comparison
is separate from the accepted recordings. [Image-bank scope](../../browser-mouth-bank.md).

The studio reference source is a server-owned encoded Agora publisher in an isolated
spawned worker. It has fixed private input, three-second silent calibration lead,
looping playback and an eight-second buffer/two-second render headroom. A local silent
original preview starts immediately; generated output still arrives through Agora.
Reference tracking retains its configured delegate and normal watchdog; output
delay stays fixed. Stop releases media buffers before another session starts.
Camera/channel defaults remain. Material history records actual neutral rendered
revisions; progressive exterior learning is reference-only and opt-in.
[Reference owner](../../server-reference.md). Browser canonical colour uses premultiplied
alpha consistently, with tooth shadow preservation and default-off image collection;
a pinned earlier visual test is available for regression checks.

Model commitment respects the slowest ledger reader plus bounded retention capacity;
publication/inference stalls cannot grow the immutable eight-second PCM buffer.

The [server mouth lab](../../server-mouth-lab.md) adds depth-one native source capture,
a 24-state evidence bank and render-owner photo placement. Rig timing stays with
translated audio; interior placement is rigid, lip rings alone deform. Current-view
gates, generation checks and cost/fault latches preserve a mesh fallback. Baseline
with collection alone must retain raw frame hashes. Browser work is parked while
server appearance experiments are evaluated; this does not establish a browser limit.


The [appearance-keyframe replay](../../appearance-keyframes.md) is a separate offline
skin-material experiment over the stable revised geometry. It captures earlier quiet
source states, chooses persistent view/light matches and blends material without
advancing articulation. A face/background lighting watch distinguishes corroborated
scene/camera changes from face-only shading. It does not enable live adaptation or
clear identity on lighting changes.

The [dynamic matching plan](../../dynamic-mask-plan.md) separates ingest-side preparation, timestamp-bound illumination and outer-cheek registration. These are planned experiments; the single-video watch page reuses existing verified material renders.
