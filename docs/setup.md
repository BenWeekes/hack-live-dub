# Setup and external runtime assets

This app has its own Python package, web page, Go bridge and reference assets. It needs
no renderer checkout at runtime. A2C weights and provider credentials are supplied
separately; installing the package does not fetch them.

## Environment

Use Linux x86-64, Python3.12 and Go1.21+. System packages on Ubuntu:

```bash
sudo apt-get install build-essential pkg-config libswscale-dev libavutil-dev \
  libegl1 libgl1 libglib2.0-0 libportaudio2
uv sync --frozen
```

`uv.lock` fixes the tested Python dependency set. MediaPipe0.10.21 is intentional: its
GPU landmark path is available with the same public face-landmarker task. The environment
uses NumPy1.26 and OpenCV4.11, without modifying another project's packages. No CUDA
PyTorch/Triton install is needed. ModernGL requires a working EGL/OpenGL3.3 context even
when landmark inference is on CPU. GPU driver installation is outside this repository.

`prepare_sdk.sh` checks out the exact Agora Go wrapper revision recorded in the script
under ignored `.deps/agora-sdk`. It applies the included callback-signature compatibility
patch, then downloads the native SDK chosen by that revision if absent. The patch fixes
one extra native callback argument; it is not a model or training asset. Build the bridge
with `scripts/build_transport.sh`. The build requires libswscale/libavutil for bounded
video normalization. It runs Go checks before producing `.build/agora-bridge`.

## Private settings

Copy `.env.example` to `.env`. Configure `AGORA_APP_ID`, its optional app certificate,
and at least one provider: `GEMINI_LIVE_KEY`, or `PALABRA_API_KEY`, or the Palabra
`PALABRA_CLIENT_ID`/`PALABRA_CLIENT_SECRET` pair. Server-side secrets stay server-side.
The browser receives short-lived RTC join tokens, never the certificate/provider keys.

Set `A2C_MODEL_PATH` to an absolute path **outside the repository** containing the supplied
A2C.5.2 ORT model (`wtsn-5-2-mega` in the source integration). No trained weights, training
code, datasets, model download URL or credential is shipped. The path can point to a
read-only private mounted file. The model must expose mel input `[1,1,64,60]`, previous
blendshapes `[1,11]`, and output `[1,11]`.

`uv run python scripts/fetch_landmarks.py` downloads only Google's public MediaPipe
face-landmarker task into ignored `.models/`; it never downloads A2C. Set
`FACE_LANDMARKER_PATH` if storing this task elsewhere.

The default server binds127.0.0.1:8878. `--env PATH` selects a different dotenv file.
`PUBLIC_ORIGIN` must equal the browser's scheme/host/port, with no trailing slash.
Non-local origins require `LIVE_DUB_ACCESS_TOKEN` or explicit trusted-proxy authentication.
The web page has no access-code field; use the existing site login for browser access.
The optional token is for direct operator/API calls only. When `TRUST_PROXY_AUTH=true`, only a loopback nginx proxy may authenticate users, by overwriting
`X-Live-Dub-User` with its validated `$remote_user`. The proxy must require web login; do
not expose the backend port or preserve client-supplied identity headers. The deployed
sa-dev preview uses this mode, so its existing web login replaces the extra access code.
Protect deployment with HTTPS and never log credentials.

## Runtime switches

`--landmark-delegate cpu|gpu` defaults to CPU. `--gpu-colour` independently moves
BT.709 conversion onto the render context. `--deferred-calibration` avoids intermediate
calibration uploads; `--adaptive-mouth-mask` uses valid captured texture beyond the fixed
oval while retaining opacity guards. `--render-headroom-ms 160|240` defaults to 240 and
schedules visual work earlier without changing the presentation clock or 2.5-second
video delay. Translated audio is buffered for that headroom plus the model lookahead and provider reserve so the mouth poses
exist when rendering starts: 1680ms/1600ms for Palabra at 240/160 headroom, 600ms/520ms for Gemini. `AGORA_BRIDGE_BINARY` selects a separately installed native binary. Run the defaults
from the clone root; installed-wheel users can pass absolute paths. `--port`, `--public-origin`, `--work`, `--binary`, `--sdk-lib`, `--model` and
`--landmarks` override defaults. Models and the binary are required when starting a
session; merely opening the page does not start media or provider requests.

The service allows one session at a time, capped at180s including startup. Native RTC
workers and Palabra streams are also capped at180s; RTC token lifetime is240s. The page
has a matching stop timer and returns to Start again when a session ends. Reset stops
the current session and clears prior results without changing provider/channel settings. All queues
and diagnostic windows remain bounded. Resource pressure closes media work, while the
lightweight HTTP controller remains up; admission refuses new media until pressure clears. Status polling is a session heartbeat. After a first poll,15s without polling ends the
session; before that,75s is allowed for browser join/permissions. Closed report archives
omit captions. Native token configuration is removed on readiness and on failure cleanup.
Reports and native logs live under ignored
`.run/sessions/`, with0700directories. Treat captions/logs as private data.

For the hackathon pitch and recording flow, see [submission materials](../submission/README.md). The live path applies mouth-interior highlight shading independently of the A2C model; it does not require new weights. To run the optional EGL regression, set `LIVE_DUB_GPU_CHECKS=1` and run `python -m unittest discover -s tests -p test_mouth_shading.py` inside the same capped worker group as other tests.


For the low-latency Palabra Delta2 trials, set `PALABRA_TRANSLATION_MODEL=delta2` or pass `--palabra-model delta2`. This deployment enables English → French, Spanish or German in Delta2 mode. The page filters its language choices and preserves Delta2 defaults; use standard mode explicitly for the broader target set. Gemini defaults to `gemini-4-live-translate` and supports the broader target choices independently. The source-video buffer is 2.5 seconds; provider audio arrival remains measured rather than guaranteed.

`PALABRA_INPUT_CHUNK_MS=160` and `RENDER_HEADROOM_MS=160` enable the hosted trial tuning; defaults are 320ms and 240ms. Smaller transport packets do not override Delta2 translation/queue defaults. Compare timing and generated coverage under the shared resource budget before changing these values.

For a small face in an existing publisher, optional `LIVE_DUB_PROCESSING_REGION=0.2,0.1,0.6,0.6` improves internal tracking while retaining the complete displayed camera area. It does not apply to browser-camera sessions. `LIVE_DUB_VIDEO_WIDTH=640` is appropriate for the two-core host; 960/1280 are bounded alternatives for measured deployments. Palabra packet choices are 40/160/320ms; 40ms is 25 packets/second.

`LIVE_DUB_RENDER_FPS=20` is the shared-host setting for stable chin/neck compositing. CLI choices are 20/25/30; the default remains 30. Keep chin and upper-neck skin visible for calibration.
