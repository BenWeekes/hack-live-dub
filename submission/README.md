# Live Dub — 13LiveDub submission

This directory holds the submission data and recording guidance. Team: Ben Weekes (benweekes73, ben@agora.io) and Yi Zu (yi.zu@agora.io). Track: RTE+; hybrid human/avatar real-time engagement.

- [Submission fields](submission.json): copy-ready structured entry data.
- [Recording guide](recording-guide.md): demo sequence and claims to cover.
- [HTML pitch](../live_dub/web/pitch.html): self-contained presentation, with Yi's demo linked from the public repository.
- `yi-demo.mp4`: supplied recording, transcoded for presentation; it demonstrates the existing switching version, before this submission's teeth shading change.
- [Component credits](../NOTICE.md): Trulience A2C and external-model licensing boundary.

The published event schedule is kickoff December 20, 2026 at 10:00 Beijing, final code/materials due December 21 at 12:00 Beijing, and presentations December 22. It asks for code in an internal repository and an HTML pitch. This GitHub package is preparation, not proof of final submission or eligibility. Preserve the real provenance and commit times; a fresh repository does not make earlier work newly authored. Source: https://hackday.agoralab.co/.

Outstanding delivery details: organizer/internal repository destination, Ben's recording and confirmation that the materials were accepted. No site login, provider credentials, model weights or private runtime logs belong in this package.

For a single-file offline presentation, run `python3 scripts/build_pitch.py`. It verifies the reviewed video hash and writes `.build/submission/live-dub.html` with inline styles, the event mark and the embedded demo. That file can be opened without this server, GitHub access or a network connection; external links remain optional.

Ben confirms that reuse of the existing engine and teammate implementation is accepted. Plan for the final demo edit: a brief Hack Day logo opening, Ben and Yi demonstration segments, and a team/Trulience credit closing. Ben's recording is pending.
