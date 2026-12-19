# Live Dub

This repository follows the [progressive disclosure standard](https://github.com/AgoraIO-Community/ai-devkit/blob/main/docs/standard/progressive-disclosure-standard.md).

Read [docs/ai/L0_repo_card.md](docs/ai/L0_repo_card.md), then all eight files in
`docs/ai/L1/`. Follow [the deep-dive index](docs/ai/L1/L2/_index.md) only as needed.
The AI docs describe current how-tos and design decisions, without development history.
Update the owning project document, relevant L1 summary and L0 Last Reviewed date
alongside substantive changes.

Read README.md and relevant owning docs before changes. This is an authorized public hackathon extraction; do not import from a sibling renderer
checkout or copy its history, trained A2C models, training data, logs or credentials.

Keep code, tests and the owning document together. No AI attribution in commits.
Use `uv sync --frozen`; run `uv run python -m unittest discover -s tests -q`,
`scripts/build_transport.sh`, and `uv run python scripts/audit_export.py` as appropriate.
Browser/source tests remain short and opt-in; loading the page must never start media.
Do not claim continuous mouth replacement from received FPS alone.

On the shared development host, all our workers (including Chrome/compiler) must join
the existing mouth-live.slice with its combined two-core limit. Do not reboot, reload GPU
drivers or change global GPU libraries. Never commit .env, .models, .deps, .run or .build. The only recording exception is the
explicitly reviewed submission demo listed by hash in submission/media-manifest.json.
