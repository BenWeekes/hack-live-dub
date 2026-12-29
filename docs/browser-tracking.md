# Browser tracking detail and alignment checks

The browser pipeline page offers four tracking detail options, with CPU/GPU delegates
selected separately. A detail change requires Stop/Start and fresh calibration; switching
the reference language does not. The browser still renders the complete source scene.

| Detail | Local work |
| --- | --- |
| Full frame · 640 | Original baseline: reduce the complete image to at most 640 pixels wide. |
| Full frame · 960 | Track a complete image at up to 960 pixels wide. |
| Full frame · 1280 | Track a complete image at up to 1280 pixels wide. |
| Detailed face crop · 640 | Default. Acquire/check faces in the 640-wide full image, then refine the single visible face using a 640-square crop from the original source bitmap. |

Both coarse and refined results belong to the **same source frame**. Face crop mode
uses an additional MediaPipe IMAGE task, avoiding temporal state carried between crops
with changing position/scale. The coarse task remains VIDEO mode with two-face detection.
The square crop is 1.6 times the coarse face extent, bounded to the original image.
Refined normalized coordinates map back to that image, including z scale. A missing,
multiple or displaced refined face falls back to the coarse single-face observation and
is reported. Two coarse faces prevent refinement and generated compositing. These gates
do not establish identity recognition or complete occlusion detection.

Only one image is in flight. The unchanged source bitmap, refined landmarks and scene
generation return together. Stale scene generations are discarded. Detail mode, coarse
input size, crop size, native mouth width, refinement counts/rejections and separate
coarse/crop/total timing appear in Copy report. No image/landmark sequence is included.
Workers and their GPU contexts terminate on Stop, hidden tab and page exit.

With mouth rendering enabled, Output detail also bounds the retained source bitmap:
360p output cannot supply real 1080p face detail to refinement. Without mouth rendering,
face crop mode retains up to 1920-wide source pixels independently of the 640-wide
coarse input. Upscaling a small face cannot recover missing source anatomy.

## Controlled consistency comparison

`scripts/check_browser_tracking.cjs` is an explicit opt-in under `mouth-live.slice`.
It tests two 1920×1080 Ben source frames (1s and 12.633s), repeated observations and
known small 2D translations/rotations/scales. Errors compare transformed observations
against each option's untransformed observation, in original-source pixels. This is
**equivariance/consistency**, not anatomical ground truth, human-rated placement accuracy,
server parity or sustained real-time throughput. Repeated-frame errors were zero for
these fixtures. More speakers, poses, occlusions and genuine moving sequences remain gates.

The shared Linux headless Chrome software-rendering check measured:

| CPU detail | Mouth error p95 | Face-boundary error p95 | Median complete tracking call |
| --- | ---: | ---: | ---: |
| Full frame 640 | 3.82px | 10.22px | 104ms |
| Full frame 960 | 3.76px | 8.79px | 130ms |
| Full frame 1280 | 3.63px | 9.64px | 167ms |
| Detailed face crop 640 | 0.83px | 1.68px | 181ms |

All four CPU options found the single face in all 12 observations. The software GPU
delegate was also exercised for all four detail modes: face crop yielded 1.30px mouth
and 1.97px boundary error p95, with one missed face; the full-frame 640 option also
missed one. Software GPU calls were much slower (median roughly 826–1612ms) and are
not representative of Apple Metal or a physical GPU. **Do not choose a Mac delegate
based on those host timings.** Use the Mac's own report for processing/skips. The crop
default prioritizes the stronger consistency result; full-frame choices remain available
if the device cannot sustain the extra refinement work.

```bash
LIVE_DUB_BROWSER_TESTS=1 LIVE_DUB_TRACKING_GPU=1 \
  PLAYWRIGHT_MODULE=/path/to/playwright CHROME_BINARY=/path/to/chrome \
  node scripts/check_browser_tracking.cjs
```

Keep workers inside the existing combined two-core slice. Private aggregate results
remain in `.run/browser-tracking/benchmark.json`. The normal browser/mouth lifecycle
checks cover the current default and an explicit baseline mode. Matched rendered-frame
checks in `check_browser_face_quality.cjs` compare the same recording/PTS with the prior
renderer from the repository's own commit, retaining previous artifacts separately.

## Scene boundary

Tracking accuracy and rendering support are separate. The current-frame source silhouette
also restricts atlas capture, final composite and jaw-warp sampling; a neutral calibrated
outline cannot authorize changing the current background. An inward margin plus feather
protects the cheeks and tapered upper neck. [Composite owner](browser-mouth-composite.md)
describes this guard and remaining neck/profile limitations.
