# 01 Setup

> Install the standalone runtime without importing another renderer checkout.

## Requirements and install

- Linux x86-64, Python 3.12, Go 1.21+, working EGL/OpenGL 3.3 and native build libraries.
- Run `uv sync --frozen`, `bash scripts/prepare_sdk.sh`, then `bash scripts/build_transport.sh` from the clone root.
- Download the public landmark task with `uv run python scripts/fetch_landmarks.py`.
- Supply the external A2C model separately; the repository includes inference code and reference render assets, not trained weights or training data.

## Private configuration

- Copy `.env.example` to ignored `.env`, restrict permissions to 0600 and populate it privately.
- Configure Agora app settings, at least one provider and `A2C_MODEL_PATH` outside the repository.
- Use `FACE_LANDMARKER_PATH` for a non-default landmark task and `--env` for another private settings file.
- Set `PUBLIC_ORIGIN` to the exact browser origin. Non-local service access requires configured authorization.

## Run

```bash
uv run live-dub --deferred-calibration --adaptive-mouth-mask
```

Open localhost:8878. Camera access needs localhost or HTTPS. Add `--landmark-delegate gpu --gpu-colour` on a healthy GPU host. Opening the page does not start media; press Start explicitly. The shared deployment uses the existing site login and defaults to Palabra.

## Related Deep Dives

- [Setup and switches](../../setup.md)
- [Deployment templates](../../../deploy/README.md)
