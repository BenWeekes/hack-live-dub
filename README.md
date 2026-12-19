# Live Dub · 13LiveDub

An RTE hybrid human/avatar prototype by Ben Weekes and Yi Zu.

[Hackathon pitch](live_dub/web/pitch.html) · [Submission package](submission/README.md) · [Recording guide](submission/recording-guide.md)

A standalone web app that publishes a camera into Agora or subscribes to an existing
publisher, translates its speech with Google Gemini Live Translate or Palabra, and
renders a generated mouth from the translated audio. Warm-up, active dubbing and degraded
tracking are shown separately. Mouth replacement is experimental. Uncertain output pauses on a validated closed-mouth snapshot; only initial calibration waits blank. Use Clear scene to collect a new face reference; head movement and tracking loss do not clear it automatically.

## Run

Linux x86-64, Python3.12, Go1.21+ and an EGL/OpenGL3.3 context are required. A GPU is
recommended. Install the OS libraries and obtain your separately supplied A2C model as
described in [setup](docs/setup.md).

```bash
uv sync --frozen
cp .env.example .env
# Fill in Agora/provider credentials and the external A2C_MODEL_PATH.
bash scripts/prepare_sdk.sh
bash scripts/build_transport.sh
uv run python scripts/fetch_landmarks.py
uv run live-dub --deferred-calibration --adaptive-mouth-mask
```

Open **http://localhost:8878/**. For GPU landmarks and colour conversion, add
`--landmark-delegate gpu --gpu-colour`. Browser camera access requires localhost or HTTPS.
For an HTTPS deployment, configure `PUBLIC_ORIGIN` and use the provided
[deployment templates](deploy/).

Choose camera publishing or an existing channel, select a provider/language, and Start.
With Palabra, the target language can be changed during a session; the change waits for the current dubbed phrase.
The original view is live and silent with no added preview delay. The dubbed video
on the right is delayed2s, with translated audio and the experimental mouth. Output is published into its own Agora channel.
[Channel/token details](docs/channels.md) explain existing publishers, separate app IDs,
numeric/string UIDs and input/output routing.

**No A2C trained model or training data is included.** The A2C model runs locally from
`A2C_MODEL_PATH`; it is not an external A2C service. The app does include its inference
front end and the reference mesh/textures needed for rendering. See
[included/excluded material](docs/scope.md).

[Documentation index](docs/ai/L0_repo_card.md) · [Checks and limitations](docs/validation.md) · [Development guidance](AGENTS.md)

## Development-host preview

The extracted app is also running at [sa-dev.agora.io/live-dub/](https://sa-dev.agora.io/live-dub/).
Use the existing sa-dev web login; this deployment needs no separate page access code.
Palabra is the default for testing. Sessions are capped at three minutes including
startup; use Start again or Reset to run another session. Provider credentials remain
server-side. Updated Gemini and Palabra credentials have both been verified with translated
audio; Palabra stayed connected beyond the previous one-minute cutoff.

The controller remains available during host pressure. New media sessions are refused
while resources are constrained; active sessions may be stopped without taking down the
page. See [operations and login](docs/operations.md).

## Licensing and model credit

Project source code uses the [MIT license](LICENSE), subject to the [component exclusions and credits](NOTICE.md). Trulience A2C weights and training data are not included. The prototype uses an earlier externally supplied A2C model; customer deployments can integrate newer licensed models after validating the complete pipeline. Commercial A2C use requires an appropriate agreement with Trulience.
