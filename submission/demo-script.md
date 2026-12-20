# Live Dub — ten-minute walkthrough, edit 2

Ben Weekes and Yi Zu · 13LiveDub. Open immediately on the accepted German Palabra recording, then the narrated HTML deck, original English, French, Spanish, and Yi last. Slick / ElevenLabs v4 narrates only slide cards. Recordings retain their own audio and normal speed. French and Spanish media remain unchanged. The first edit is preserved.

| Start | Screen |
| --- | --- |
| 00:00 | Play recording · Opening German |
| 00:21 | Narrated deck · One creator, a larger world |
| 01:06 | Narrated deck · The problem |
| 01:46 | Narrated deck · Live shopping |
| 02:34 | Narrated deck · Creative approach |
| 03:29 | Narrated deck · Technical breakthrough |
| 04:44 | Narrated deck · User experience |
| 05:34 | Narrated deck · Implementation potential |
| 06:52 | Narrated deck · From idea to demonstration |
| 07:34 | Narrated deck · Original English |
| 07:46 | Play recording · Original English |
| 08:07 | Narrated deck · French · Palabra Delta2 |
| 08:21 | Play recording · French · Palabra Delta2 |
| 08:42 | Narrated deck · Spanish · Palabra Delta2 |
| 08:56 | Play recording · Spanish · Palabra Delta2 |
| 09:17 | Narrated deck · Yi's language-switching demonstration |
| 09:32 | Play recording · Yi's language-switching demonstration |

The finished edit is 600.016 seconds (AAC/container rounding). Exact subsecond timings are retained in the generated presentation JSON. Yi is the final footage; the remaining fraction of a second holds its last frame.

## Opening German

**Open directly with the German recording. No narrated preface.**

**Play `freeze-v1-palabra-de-6s.mp4` at normal speed with its own audio.**

## One creator, a larger world

That was Ben speaking German. The source was English. Same creator, same room, a different language. This is Live Dub: the audience expander for real-time engagement. One live moment. More people in it. We are Ben Weekes and Yi Zu, and we believe a creator's language should not set the size of their audience. Viewers should be able to listen naturally and still recognize the person on screen. Our prototype brings translated speech and generated mouth motion together over Agora. We will explain the opportunity and the live engineering behind it, then compare the original English with French and Spanish. We will finish with Yi's language-switching demonstration.

## The problem

Live content depends on understanding what is happening right now. A viewer may love a creator or recognize a product but struggle to follow the explanation. Captions help, yet they compete with the thing the viewer came to watch. Translated speech makes listening easier, but the visible mouth still speaks the original language. We combine translated speech with generated lower-face articulation. The goal is more accessible content, more people able to stay in the conversation, and a larger potential audience. We still need to measure that audience impact.

## Live shopping

Consider a live shopping show like those on Whatnot. A seller presents a collectible, explains its condition, and answers questions. A viewer who understands another language should still be able to follow the seller's knowledge and see the item clearly. That could expand the pool of interested buyers without asking the creator to repeat the show. Whatnot's own testing reported substantially longer viewing when Spanish-language viewers found Spanish-language shows. That supports the importance of language access; it is not a result achieved by our prototype. Our pilot would measure comprehension, watch time, audience reach and purchase intent. This is an example use case, not a Whatnot integration.

## Creative approach

Our approach combines a live human with a generated part. We preserve the camera scene, upper-face expression, body movement and product demonstration. Translated audio drives an animation model, and a calibrated composite replaces lower-face articulation. Agora carries the original input and dubbed output. The opportunity is to adapt the language without replacing the creator with a separate avatar. The breakthrough we demonstrate is a hybrid pipeline with source-clock controls, built for the realities of live media. It opens a path beyond one use case: commerce, education, gaming, events and customer conversations across Agora’s verticals. One person can connect with people who would otherwise miss the moment.

## Technical breakthrough

The difficult part is keeping a live system on its clock. A translation can arrive late or take longer to say than the original. Simply appending it to a queue would keep pushing viewers further behind. Our latest Palabra examples use a fixed six-second source buffer. Each detected source utterance owns an audio slot, beginning at its source start plus that delay. We shorten unnecessary quiet and apply bounded, pitch-preserving catch-up to speech that is already available. If material still cannot meet its deadline, we drop the late start or excess tail. That protects live timing, with an explicit risk of missing words. The animation model and Agora publisher consume the same committed translated audio, so a correction cannot send their timelines in different directions. Rendering also has a budget. When a fresh overlay is unavailable, an operator can show the original, hold the face overlay, or briefly freeze the complete frame while audio continues. We measure those recovery frames separately. This is how we make a live prototype observable, testable, and ready for its next quality iteration.

## User experience

For the creator, the flow should feel straightforward. Opening the page starts no media. Start the session, establish the face reference, and see original and dubbed previews. Clear scene is an explicit control for changing the speaker or camera. Ordinary motion does not discard calibration. We have improved lower-face coverage, chin blending and mouth shading, but this remains a mostly frontal, single-face prototype. The next visual work is better skin and teeth detail, more stable animation through head movement, and robustness to changing light and occlusion. Received frame rate is useful telemetry; it is not proof that every mouth movement looks convincing.

## Implementation potential

We would begin with a small, consenting creator pilot and one target language. First, test intelligibility and lip sync with independent reviewers across more speakers. We now transcribe the final received recordings independently, so missing words cannot hide behind a successful transport connection or a provider caption. We also inspect the output frames and measure how often fresh face replacement is available. The next question is product value: what do viewers understand, do they stay longer, and can a creator reach people who previously could not follow the show? A useful pilot compares those outcomes against the original experience while tracking operator effort and cost. A launch also needs consent controls, privacy review, capacity planning, reliable recovery and licensed model access. Multiple simultaneous language outputs and viewer language selection are future work. Our prototype combines Agora, translation providers and an external Trulience animation model. It reuses an authorized existing engine and Yi's switching work; the event commits show the additional controls, visual improvements, tests and presentation work.

## From idea to demonstration

Live Dub. An audience expander for real-time engagement, across Agora's verticals. More people understanding the lesson, following the show, sharing the game, or discovering the product. The opportunity is a larger potential audience without asking a creator to repeat the moment in every language. We are Ben Weekes and Yi Zu, team 13LiveDub. If that future resonates with you, look for our project in the official website vote. Now let the recordings do the talking: the original English, then French, then Spanish, and finally Yi changing languages inside one session.

## Original English

First, listen to the original English. Watch the full scene and natural body motion; these are what the translated versions should preserve.

**Play `source.mp4` at normal speed with its own audio.**

## French · Palabra Delta2

Now the same source in French through Palabra Delta2. Listen to the complete message and watch the generated lower face, while the full room and body movement remain visible.

**Play `buffer6-fit15-palabra-fr.mp4` at normal speed with its own audio.**

## Spanish · Palabra Delta2

Here is Spanish through Palabra Delta2. It uses the same source-clock policy. Late speech does not build a queue that pushes the next utterance further behind.

**Play `stable-v1-palabra-es.mp4` at normal speed with its own audio.**

## Yi's language-switching demonstration

We will finish with Yi's earlier language-switching demo. It predates the latest visual refinements; current live switching uses Palabra. Watch the language selection change while the session continues.

**Play `yi-demo.mp4` at normal speed with its own audio.**

## Recording notes

The Yi excerpt starts at 8 seconds, after its startup, and runs to the recording's end. Its source is the hash-checked supplied demo, predating current changes; do not claim its Chinese target is a current Delta2 capability. Yi is the final footage, with no narrated outro afterward. Do not truncate narration, stretch demonstration footage, or overwrite previous recordings. See [claims](pitch-claims.md), [requirements](event-requirements.md), and [submission notes](README.md).
