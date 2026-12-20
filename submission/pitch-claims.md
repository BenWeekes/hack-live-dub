# Pitch claims and evidence

Reviewed December 20, 2026. The pitch prioritizes creator accessibility and a larger potential audience, with live shopping as a proposed application.

| Claim | Evidence and permitted wording |
| --- | --- |
| Live translated speech and generated articulation | Current native Agora recordings: original English plus German/Gemini, Spanish/Delta2 and French/Gemini. Experimental prototype, not perfect lip sync. |
| Larger audiences and potential buyers | Product hypothesis: making a show understandable in more languages may expand its reachable audience. No measured Live Dub audience or conversion lift. |
| Whatnot example | Illustrative live shopping scenario. No integration, partnership or customer relationship is claimed. |
| Language matters for engagement | [Whatnot product report](https://blog.teamwhatnot.com/unitedstates/more-ways-to-connect-with-buyers): Spanish-device buyers watched Spanish-language shows nearly five times longer than other shows in its test. This is Whatnot's observation, not a Live Dub result or proof that AI dubbing causes the same lift. |
| World first | Unverified and excluded. [ESTsoft Perso LiveDub](https://estsoft.ai/en/live-dub) already advertises live translated voice and lip-synced video. Describe our hybrid implementation and source-clock controls without asserting global priority. |
| Fixed timing | Current source clock uses four and a half seconds. Late utterances and excess tails are dropped. This does not guarantee all translation fits or preserves every word. |
| Multiple languages | Three selected output recordings; one target at a time. Simultaneous per-viewer language outputs are future work. |
| Yi switching | Supplied earlier 36-second demonstration, labeled as using a two-second buffer before current changes. Current hosted Delta2 targets are French, Spanish and German; Gemini language is fixed per session. |
| Judging and voting | Five criteria, 20% each. Audience Favorite uses official website likes. See [event requirements](event-requirements.md). |

Launch work: animation, head motion, lighting, occlusion, skin/teeth detail, independently assessed translation and lip sync. Trulience A2C remains an external licensed dependency. Reuse of the existing engine and teammate implementation is disclosed.
