# What is included and excluded

This is an authorized public hackathon runtime extraction from `trulience/client-equiv-renderer`
at the commit recorded in `EXTRACTION.json`, with new channel routing and packaging.
It is not a copy of that repository's history or its full offline tooling.

Included: the live web page/control server, Gemini/Palabra adapters, native Agora bridge,
PCM ledger/A2C inference front end, passive face calibration/compositing, their renderer
import closure, one reference avatar mesh and its directly referenced textures, and the
render configuration. Supporting material/lighting modules remain because the existing
renderer imports them; preserving the proven renderer avoids an unrelated rewrite.
Other avatars, wrinkle-map image sets, experiments and source-video fixtures are omitted.

The reference `VBA.bin` is glTF vertex/morph geometry, not a neural model. Its texture
images are rendering assets, not an A2C training dataset. The renderer and inference
front end contain Trulience-specific implementation details. This extraction does not
remove that provenance or grant an open-source license; publication is authorized by the owner. Project source code is covered by LICENSE;
reference assets and external A2C are excluded and described in NOTICE.md. Third-party SDK/package terms still apply.

Excluded: trained A2C weights, A2C training code/data, every old git commit, credentials,
private logs/captions, browser profiles, model caches, installed SDK binaries, Python
environments, generated media and unrelated evaluation tools. The public MediaPipe task
and native SDK are installed separately into ignored directories. A2C is supplied by a
private file path; it is not automatically downloaded or called as a remote service.

`EXTRACTION.json` lists the copied modules/assets. `scripts/audit_export.py` checks the
staged export for forbidden files, unexpected binary assets and trained ORT model magic.
It also checks Python package imports and glTF asset references. Private runtime files
must never be force-added to git.

The sole recording included for the hackathon is the supplied Yi demo under `submission/`, explicitly listed by SHA-256 in `submission/media-manifest.json`. It is presentation material, not training data. No arbitrary captured media is permitted by the export audit. See [component notices](../NOTICE.md).
