# Live Dub — 13LiveDub submission

This directory holds the submission data and recording guidance. Team: Ben Weekes (benweekes73, ben@agora.io) and Yi Zu (yi.zu@agora.io). Track: RTE+; hybrid human/avatar real-time engagement.

- [Submission fields](submission.json): copy-ready structured entry data.
- [Recording guide](recording-guide.md): demo sequence and claims to cover.
- [HTML pitch](../live_dub/web/pitch.html): self-contained presentation, with Yi's demo linked from the public repository.
- `yi-demo.mp4`: supplied recording, transcoded for presentation; it demonstrates the existing switching version, before this submission's teeth shading change.
- [Component credits](../NOTICE.md): Trulience A2C and external-model licensing boundary.

[Event requirements and remaining actions](event-requirements.md) is the owner for dates, repository access, presentation format and voting. The website permits prerecorded demos; the December 19 organizer huddle confirms a 10-minute presentation plus 5-minute Q&A, recommends a short demo video with narration, and accepts GitHub when Tomas can access the code. Final code/materials are due December 21 at noon Beijing; presentations are December 22.

For a single-file offline presentation, run `python3 scripts/build_pitch.py`. It verifies the reviewed video hash and writes `.build/submission/live-dub.html` with inline styles, the event mark and the embedded demo. That file can be opened without this server, GitHub access or a network connection; external links remain optional.

Ben confirms that reuse of the existing engine and teammate implementation is accepted. Plan for the final demo edit: a brief Hack Day logo opening, Ben and Yi demonstration segments, and a team/Trulience credit closing. Ben has supplied a source clip for the native Agora language trials. The final reviewed combined presentation edit is still pending.

The submission story focuses on audio-driven animation and visual consistency toward a customer pilot: broader source-articulation coverage, controlled silent/degraded output, mouth shading, and measured multilingual timing. Moving-face, lighting, occlusion and perceptual evaluation remain launch gates.
