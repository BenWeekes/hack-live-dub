# Pitch claims and evidence

Reviewed December 21, 2026. The concise pitch maps one visual section to each judging criterion and prioritizes creator accessibility and Agora's installed-base opportunity.

| Claim | Evidence and permitted wording |
| --- | --- |
| Live translated speech and generated articulation | Accepted native Agora recordings: original English plus German, French and Spanish through Palabra Delta2. Experimental prototype; selected recordings do not establish universal lip-sync quality. |
| Agora monthly scale | Ben supplied 90 billion video minutes/month as current internal context on December 21. Attribute it to team-supplied internal data. Public figures use different wording: [Agora's September 2025 announcement](https://investor.agora.io/node/8496/pdf) states over 80 billion monthly minutes of global engagement. This does not independently verify 90 billion video-only minutes. |
| Eligible share and scale illustration | Eligible share is unmeasured. Initial candidates are consenting visible speakers addressing multilingual audiences in commerce, learning, creator content and events. The user-proposed scenario assumes one third qualifies and gains 10% audience at unchanged watch time, with full rollout: 90B × ⅓ × 10% = 3B additional participant-minutes/month. Eligibility and uplift are unmeasured. At an assumed realized $1/1,000 participant-minutes this is $3M/month incremental RTC usage revenue, before costs and excluding Live Dub add-on fees. Sensitivity is $1.5M–$6M at $0.50–$2.00. This is arithmetic, not a forecast, contracted MRR or profit. See [business case](business-case.md). |
| Larger audiences and potential buyers | Product hypothesis: making a show understandable in more languages may expand its reachable audience. No measured Live Dub audience or conversion lift. |
| Whatnot example | Illustrative live shopping scenario. No integration, partnership or customer relationship is claimed. |
| Language matters for engagement | [Whatnot product report](https://blog.teamwhatnot.com/unitedstates/more-ways-to-connect-with-buyers): Spanish-device buyers watched Spanish-language shows nearly five times longer than other shows in its test. This is Whatnot's observation, not a Live Dub result or proof that AI dubbing causes the same lift. |
| World first | Unverified and excluded. [ESTsoft Perso LiveDub](https://estsoft.ai/en/live-dub) already advertises live translated voice and lip-synced video. Describe our hybrid implementation and source-clock controls without asserting global priority. |
| Fixed timing | Current Palabra review uses a six-second source buffer; Spanish is an accepted earlier take. Late utterances and excess tails can be dropped. This does not guarantee all translation fits or preserves every word. |
| Multiple languages | Three selected output recordings; one target at a time. Simultaneous per-viewer language outputs are future work. |
| Yi switching | Supplied earlier 36-second demonstration, labeled as using a two-second buffer before current changes. Current hosted Delta2 targets are French, Spanish and German; Gemini language is fixed per session. |
| Judging and voting | Five criteria, 20% each. Audience Favorite uses official website likes. See [event requirements](event-requirements.md). |

Launch work: animation, head motion, lighting, occlusion, skin/teeth detail, independently assessed translation and lip sync. Trulience A2C remains an external licensed dependency. Reuse of the existing engine and teammate implementation is disclosed.

## Hack Day contribution boundary

Ben confirms that live audio translation was added during Hack Day, alongside Palabra Delta2 and Gemini 4 Live tests and mesh-appearance improvements. The reused foundation is facial animation and its external Trulience model, rather than a claim that the complete live translation system predated the event. Timing/fitting, chin-seam repair, recovery choices, received-output checks and UX are additional event work. Yi’s supplied clip is an earlier version, not evidence that its implementation predates Hack Day. The selected final language examples use Palabra; Gemini tests are not presented as selected-quality proof.
