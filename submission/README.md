# Live Dub — 13LiveDub submission

This directory holds the submission data and recording guidance. Team: Ben Weekes (benweekes73, ben@agora.io) and Yi Zu (yi.zu@agora.io). Track: RTE+; hybrid human/avatar real-time engagement.

- [Submission fields](submission.json): copy-ready structured entry data.
- [Recording guide](recording-guide.md): demo sequence and claims to cover.
- [Ten-minute narration script](demo-script.md): slide cues, original, three translations and Yi.
- [Claims and sources](pitch-claims.md): creator reach, Whatnot example and originality boundaries.
- [HTML pitch](../live_dub/web/pitch.html): ten-slide presentation mapped to all five equally weighted judging criteria, with original English, three current translations and Yi.
- `yi-demo.mp4`: supplied recording, transcoded for presentation; it demonstrates the existing switching version, before this submission's teeth shading change.
- [Component credits](../NOTICE.md): Trulience A2C and external-model licensing boundary.

[Event requirements and remaining actions](event-requirements.md) is the owner for dates, repository access, presentation format and voting. The website permits prerecorded demos; the December 19 organizer huddle confirms a 10-minute presentation plus 5-minute Q&A, recommends a short demo video with narration, and accepts GitHub when Tomas can access the code. Final code/materials are due December 21 at noon Beijing; presentations are December 22.

For a single-file offline presentation, run `python3 scripts/build_pitch.py`. It verifies the reviewed video hash and writes `.build/submission/live-dub.html` with inline styles and all five videos/posters embedded. The selected trial files must be present under ignored `.run/reviews/ben2-20261219/`; a clean clone without those private files cannot build the complete offline export. That file can be opened without this server, GitHub access or a network connection; external links remain optional.

Ben confirms that reuse of the existing engine and teammate implementation is accepted. Plan for the final demo edit: a brief Hack Day logo opening, Ben and Yi demonstration segments, and a team/Trulience credit closing. Ben has supplied a source clip for the native Agora language trials. The timed ten-minute narration script is ready; the first combined narrated video is rendered and linked below.

The submission story focuses on audio-driven animation and visual consistency toward a customer pilot: broader source-articulation coverage, controlled silent/degraded output, mouth shading, and measured multilingual timing. Moving-face, lighting, occlusion and perceptual evaluation remain launch gates.

The pitch leads with creator accessibility and the potential to increase reachable audiences in live shopping. Whatnot is an illustrative scenario, not an integration. Audience growth is a pilot hypothesis; a global world-first claim is not substantiated. See the claims document for primary sources. The current clock uses four and a half seconds and drops late utterances/tails; the supplied Yi recording retains its historical two-second label.

The [first narrated walkthrough](https://sa-dev.agora.io/live-dub/review/ben2-presentation-20261220/) is rendered at approximately 10:00, using the requested Slick voice and ElevenLabs v4. It contains original English, the selected German/Gemini, Spanish/Delta2 and French/Gemini recordings, then Yi's active switching excerpt (the first eight seconds of supplied startup are omitted). Narration is paced independently; demonstration footage keeps its original speed. This first edit predates optional Gemini catch-up fitting. Earlier comparison pages and recordings remain linked.

Rebuild with `scripts/build_demo_video.py` inside `mouth-live.slice` after preparing private narration plan/audio and slide screenshots under `.run/voiceover/`. The builder verifies the supplied Yi recording hash and keeps all output under ignored `.run/reviews/`. The exported video is an edited walkthrough, not a continuous ten-minute live session. Provider credentials and the voice API key are never embedded.
