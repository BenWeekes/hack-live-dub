# Live Dub — ten-minute walkthrough

Ben Weekes and Yi Zu · 13LiveDub · RTE+. Use the [HTML pitch](https://sa-dev.agora.io/live-dub/pitch.html). Narration uses the requested ElevenLabs Slick voice with Eleven v4. Credentials are private and excluded from the package. This script is the editable narration source; the generated recording remains under ignored review storage. Allow natural breaths and pauses within each slot. Play media at original speed with its own audio; do not narrate over speech. The four comparison clips and Yi provide approximately two minutes of demonstration within ten minutes.

| Time | Screen and action |
| --- | --- |
| 00:00–00:40 | Slide 1 · title and team |
| 00:40–01:30 | Slide 2 · audience opportunity |
| 01:30–02:25 | Slide 3 · live shopping / Whatnot |
| 02:25–03:15 | Slide 4 · creative approach |
| 03:15–03:50 | Slide 5 · introduce and play original, 20.867 seconds |
| 03:50–04:25 | Slide 5 · German/Gemini, 20.867 seconds |
| 04:25–05:00 | Slide 5 · Spanish/Delta2, 20.867 seconds |
| 05:00–05:35 | Slide 5 · French/Gemini, 20.867 seconds |
| 05:35–06:25 | Slide 6 · introduce and play Yi, 35.810 seconds |
| 06:25–07:35 | Slide 7 · technical breakthrough |
| 07:35–08:25 | Slide 8 · user experience |
| 08:25–09:30 | Slide 9 · pilot and implementation potential |
| 09:30–10:00 | Slide 10 · closing and vote |

## 00:00 · One creator, a larger world

Live Dub. The audience expander for real-time engagement. One live moment. More people in it. We are Ben Weekes and Yi Zu, and we believe a creator's language should not set the size of their audience. A creator speaks naturally, and viewers receive translated speech with generated mouth motion, while keeping the real person and the live scene. Today we will show a working Agora prototype, compare the same source in three languages, and explain the improvements needed for a creator pilot.

## 00:40 · The problem

Live content depends on understanding what is happening right now. A viewer may love a creator or recognize a product but struggle to follow the explanation. Captions help, yet they compete with the thing the viewer came to watch. Translated speech makes listening easier, but the visible mouth still speaks the original language. We combine translated speech with generated lower-face articulation. The goal is more accessible content, more people able to stay in the conversation, and a larger potential audience. We still need to measure that audience impact.

## 01:30 · Live shopping

Consider a live shopping show like those on Whatnot. A seller presents a collectible, explains its condition, and answers questions. A viewer who understands another language should still be able to follow the seller's knowledge and see the item clearly. That could expand the pool of interested buyers without asking the creator to repeat the show. Whatnot's own testing reported substantially longer viewing when Spanish-language viewers found Spanish-language shows. That supports the importance of language access; it is not a result achieved by our prototype. Our pilot would measure comprehension, watch time, audience reach and purchase intent. This is an example use case, not a Whatnot integration.

## 02:25 · Creative approach

Our approach combines a live human with a generated part. We preserve the camera scene, upper-face expression, body movement and product demonstration. Translated audio drives an animation model, and a calibrated composite replaces lower-face articulation. Agora carries the original input and dubbed output. The opportunity is to adapt the language without replacing the creator with a separate avatar. The breakthrough we demonstrate is a hybrid pipeline with source-clock controls, built for the realities of live media. It opens a path beyond one use case: commerce, education, gaming, events and customer conversations across Agora’s verticals. One person can connect with people who would otherwise miss the moment.

## 03:15 · Original English

First, listen to the original English. Watch the full scene and natural body motion; these are what the translated versions should preserve.

**Play `source.mp4` in full.**

## 03:50 · German / Gemini

Now the same source in German through Gemini. Listen to the translation and watch the generated mouth, while comparing the complete framing and live scene.

**Play `clock-final-gemini-de.mp4` in full.**

## 04:25 · Spanish / Palabra

Here is Spanish through Palabra Delta2. It uses the same source-clock policy. Late speech does not build a queue that pushes the next utterance further behind.

**Play `clock-final-palabra-es.mp4` in full.**

## 05:00 · French / Gemini

And here is French through Gemini. These recordings compare providers on the same source. They do not establish perfect translation or phoneme-level lip sync.

**Play `clock-final-gemini-fr.mp4` in full.**

## 05:35 · Yi switching demonstration

Yi's earlier recording shows language changes during a session. It predates current visual improvements and used a shorter source buffer. Current live switching is Palabra-only.

**Play `yi-demo.mp4` in full. Do not describe its Chinese selection as a current Delta2 capability.**

## 06:25 · Technical breakthrough

The difficult part is keeping a live system on its clock. A translation can arrive late or take longer to say than the original. If we append everything to a queue, latency keeps growing. Our current path uses a fixed buffer: four and a half seconds for Palabra, and five and a half seconds for the latest Gemini test. Each detected speech utterance owns a source-timed audio slot. If its translation is not ready for that start, we drop the utterance. If a tail would overlap the next start, we cut it. This preserves the clock at the cost of potentially missing words. It is an explicit tradeoff, not a claim that translation latency has disappeared. We now shorten unnecessary quiet and speed up future speech without raising its pitch. Hard cuts remain the last resort. The publisher and animation model consume the same committed audio, including those timing changes. Video continues from current source frames. Tracking or rendering failures use a visible cover over the current processing region, rather than freezing an old scene. Our next goal is more usable speech inside that budget, with reliable visual replacement.

## 07:35 · User experience

For the creator, the flow should feel straightforward. Opening the page starts no media. Start the session, establish the face reference, and see original and dubbed previews. Clear scene is an explicit control for changing the speaker or camera. Ordinary motion does not discard calibration. We have improved lower-face coverage, chin blending and mouth shading, but this remains a mostly frontal, single-face prototype. The next visual work is better skin and teeth detail, more stable animation through head movement, and robustness to changing light and occlusion. Received frame rate is useful telemetry; it is not proof that every mouth movement looks convincing.

## 08:25 · Implementation potential

We would begin with a small, consenting creator pilot and one target language. First, test translation intelligibility and lip sync with independent reviewers across more speakers. Measure how much speech is usable within the live budget, how often the protective cover appears, and what viewers understand. Then compare watch time and audience reach against the original experience, while tracking creator effort and service cost. A launch also needs reliable recovery, consent controls, privacy review, capacity planning and licensed model access. Multiple simultaneous language outputs and viewer language selection are future work. The implementation builds on Agora, two translation providers, and an external Trulience animation model. We reuse an authorized existing engine and Yi's switching work, with event commits showing the additions. Our submission demonstrates a real system and gives a measurable route to the next trial.

## 09:30 · Closing

Live Dub. An audience expander for real-time engagement, across Agora’s verticals. More people understanding the lesson, following the show, sharing the game, or discovering the product. We have demonstrated the original, three translations and language switching. Next comes visual polish and a measured creator pilot. We are Ben Weekes and Yi Zu, team 13LiveDub. If you want more creators to connect across languages, look for our project in the official website vote. Thank you.

## Recording notes

Use a clear TTS voice for slides; retain clip audio at normal speed. Do not stretch or loop demonstration clips. Target 10:00 with pauses and transitions, leaving five minutes for Q&A. Verify the final duration and shared system audio. Keep previous recordings linked. See [claims and sources](pitch-claims.md) and [event requirements](event-requirements.md).
