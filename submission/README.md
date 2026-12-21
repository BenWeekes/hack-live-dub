# Live Dub — 13LiveDub submission

This directory holds the submission data and recording guidance. Team: Ben Weekes (benweekes73, ben@agora.io) and Yi Zu (yi.zu@agora.io). Track: RTE+; hybrid human/avatar real-time engagement.

- [Submission fields](submission.json): copy-ready structured entry data.
- [Recording guide](recording-guide.md): demo sequence and claims to cover.
- [Narration script](demo-script.md): slide cues, original, three translations and Yi.
- [Claims and sources](pitch-claims.md): creator reach, Whatnot example and originality boundaries.
- [HTML pitch](../live_dub/web/pitch.html): seven-page visual presentation mapped to all five equally weighted judging criteria, with original English, three current translations and Yi.
- `yi-demo.mp4`: supplied recording, transcoded for presentation; it demonstrates the existing switching version, before this submission's teeth shading change.
- [Component credits](../NOTICE.md): Trulience A2C and external-model licensing boundary.

[Event requirements and remaining actions](event-requirements.md) is the owner for dates, repository access, presentation format and voting. The website permits prerecorded demos; the December 19 organizer huddle confirms a 10-minute presentation plus 5-minute Q&A, recommends a short demo video with narration, and accepts GitHub when Tomas can access the code. Final code/materials are due December 21 at noon Beijing; presentations are December 22.

For a single-file offline presentation, run `python3 scripts/build_pitch.py`. It verifies the reviewed video hash and writes `.build/submission/live-dub.html` with inline styles and all five videos/posters embedded. The selected trial files must be present under ignored `.run/reviews/ben2-20261219/`; a clean clone without those private files cannot build the complete offline export. That file can be opened without this server, GitHub access or a network connection; external links remain optional.

Ben confirms that reuse of the existing engine and teammate implementation is accepted. The selected edit opens immediately with the accepted German recording, then the narrated deck, original English, French, Spanish, and Yi last. Ben has supplied a source clip for the native Agora language trials. The concise judging-focused narration script is ready; the first combined narrated video is rendered and linked below.

The submission story focuses on audio-driven animation and visual consistency toward a customer pilot: broader source-articulation coverage, controlled silent/degraded output, mouth shading, and measured multilingual timing. Moving-face, lighting, occlusion and perceptual evaluation remain launch gates.

The pitch leads with creator accessibility and the potential to increase reachable audiences in live shopping. Whatnot is an illustrative scenario, not an integration. Audience growth is a pilot hypothesis; a global world-first claim is not substantiated. See the claims document for primary sources. The selected current Palabra path uses six seconds and drops speech that cannot meet its fixed slots; the supplied Yi recording retains its historical two-second label.

The [first narrated walkthrough](https://sa-dev.agora.io/live-dub/review/ben2-presentation-20261220/live-dub-demo-v1.mp4) is rendered at approximately 10:00, using the requested Slick voice and ElevenLabs v4. It contains original English, the selected German/Gemini, Spanish/Delta2 and French/Gemini recordings, then Yi's active switching excerpt (the first eight seconds of supplied startup are omitted). Narration is paced independently; demonstration footage keeps its original speed. This first edit predates optional Gemini catch-up fitting. Earlier comparison pages and recordings remain linked.

Rebuild with `scripts/build_demo_video.py` inside `mouth-live.slice` after preparing private narration plan/audio and slide screenshots under `.run/voiceover/`. The builder verifies the supplied Yi recording hash and keeps all output under ignored `.run/reviews/`. The exported video is an edited walkthrough, not a continuous ten-minute live session. Provider credentials and the voice API key are never embedded.


The [second narrated walkthrough](https://sa-dev.agora.io/live-dub/review/ben2-presentation-20261220/live-dub-demo-v2.mp4) follows the accepted order: German Palabra cold open, narrated deck, original English, French Palabra, Spanish Palabra, and Yi's active switching excerpt last. It uses the accepted `freeze-v1-palabra-de-6s`, `buffer6-fit15-palabra-fr` and `stable-v1-palabra-es` recordings without modifying those source files. Slick / ElevenLabs v4 narrates slide cards only. The demonstration audio stays at normal speed with no narration over it. Version 1 remains linked separately.

For this edit use `scripts/build_demo_video.py --plan .run/voiceover/v2/plan.json --slides .run/voiceover/v2/slides --version v2` inside the shared slice. Clip-only rows support the opening. Versioned part folders prevent reuse of unrelated first-edit segments. The builder checks encoded-part duration before concatenation and reserves muxing headroom so the last demo cannot be cut to meet ten minutes; a fraction of a second can hold Yi's final frame after its audio. Per-segment start times and source offsets are recorded in `presentation-v2.json`. Independent STT checks use audio extracted from the finished movie, not just its inputs. Generated plans, speech, images, recordings and keys remain ignored/private.


The [previous concise visual cut](https://sa-dev.agora.io/live-dub/review/ben2-presentation-20261220/live-dub-demo-v3.mp4) is 5:15, with the main narrated deck reduced from 7:13 to 2:48. It has a title, one visual section per equally weighted judging criterion, then the recorded demonstrations. Images are the approved product stills; the audience diagram, shared-clock pipeline and scale illustration are native vector graphics. German still opens; original English, French, Spanish and Yi retain their normal speed and original files. Both earlier ten-minute movies remain available.

The current product-value slide uses the team-supplied 90B baseline, assumes one third qualifies and gains 10% audience with unchanged watch time, and models 3B additional participant-minutes/month. At an illustrative realized $1/1,000 participant-minutes this is $3M/month incremental RTC usage revenue; sensitivity is $1.5M–$6M. This full-rollout scenario excludes costs and Live Dub add-on fees. See [business case](business-case.md) and [claim provenance](pitch-claims.md).

Rebuild with `scripts/build_demo_video.py --plan .run/voiceover/v5/plan.json --slides .run/voiceover/v5/slides --version v4 --duration 315` inside the shared slice. Narration uses Slick / ElevenLabs v4 at independent natural pacing; no narration overlays demo speech. The duration budget still refuses truncation, and versioned output preserves old edits. The portable HTML builder embeds four product images in addition to the five demonstrations/posters; source clips and private keys remain excluded from Git.

The [current walkthrough](https://sa-dev.agora.io/live-dub/review/ben2-presentation-20261220/) keeps the 5:15 duration and accepted demo order, with the audience/revenue scenario in both slide and Slick narration. Prior cuts remain linked for comparison.

Final assembly preserves AAC timestamp gaps before its audio encode. Check continuous-playback audio against the original demo parts; seeking each segment or transcribing it alone can miss accumulated timing drift. The current version-4 URL contains the corrected assembly; original English is the full-frame `ben2.mov` transcode, and the video payload and all accepted source clips are unchanged.

The current narrated technical card explicitly credits the existing facial-animation foundation and identifies live audio translation, Palabra Delta2/Gemini 4 Live tests and mesh improvements as Hack Day additions, as confirmed by Ben. A second Fable content review approved publication before replacement; see [content review](content-review.md). It also clarifies one target at a time, current Palabra buffering, automated received-output checks and future human quality assessment. The revenue headline is explicitly a scenario.
