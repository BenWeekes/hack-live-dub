# Extraction review

Read-only external review used `claude-fable-5-2`, confirmed by response metadata.
The raw review input/result remain in ignored private runtime files.

Addressed: non-local deployments now require the server access token; minted observer/viewer
tokens are subscriber-only; fixed `source`/`output` transport directory names prevent string
UID path traversal/collisions. Status polls provide a15s post-join heartbeat, with75s initial
join/permission grace. Closed report archives omit transcripts; native token config is
removed on readiness/failure cleanup. App IDs compare case-insensitively. Invalid/missing
publisher UIDs remain clear validation errors rather than silently selecting someone else.

Video normalization caps processing rate before scaling and safely pads/aligns intermediate
FFmpeg image planes. The same-size path bypasses scaling. Scaler contexts are still created
per resized frame; a cache was deferred because correct lifecycle under callbacks matters
more than an unmeasured speed claim. A bounded provider-input worker separates slow network
sends from video ingest. Source-stall state is also applied server-side. ONNX/OpenCV/BLAS
are restricted to one thread where exposed, plus hard combined CPU/task/memory limits.

Verified: Palabra uses aiohttp only, with no missing Palabra client dependency. The wheel
was initialized outside its source checkout; documented path defaults are relative to the
clone root, with absolute overrides for installed-wheel deployments. Reference mesh/textures
are rendering assets explicitly authorized for this private extraction, not A2C weights
or training data. API/provider errors remain sanitized to avoid credential leakage.

Remaining: the renderer's existing source-frame fallback and occasional freezes are not
resolved by extraction. GPU cleanup can hang under a faulty driver; systemd limits remain
necessary. Reports/log directories are ignored private runtime data and are not an archive
product. Browser preview copies and retained frame buffers still consume CPU/RAM. These
limits are not presented as production-quality continuous dubbing.
