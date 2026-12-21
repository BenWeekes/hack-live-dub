# Live Dub — concise judging walkthrough, edit 3

Target: 5:15. Keep the German cold open, then six brief visual slides (title plus all five equally weighted judging criteria), original English, French, Spanish and Yi last. Slick / ElevenLabs v4 narrates cards only; accepted recordings retain their audio, framing and normal speed. Earlier ten-minute versions remain available.

The 90-billion video-minute figure is team-supplied internal scale context. The 1% / 900-million-minute calculation is an illustrative scenario; eligible share and audience lift have not been measured. See [claims and evidence](pitch-claims.md).

| Start | Screen |
| --- | --- |
| 00:00 | Play recording · Opening German |
| 00:21 | Narrated visual deck · Live Dub · the audience expander |
| 00:37 | Narrated visual deck · Creativity · keep the human |
| 00:59 | Narrated visual deck · Technical breakthrough · one clock |
| 01:34 | Narrated visual deck · Product value · Agora scale |
| 02:05 | Narrated visual deck · User experience · speak once |
| 02:34 | Narrated visual deck · Implementation potential · creator pilot |
| 03:09 | Narrated visual deck · Original English |
| 03:18 | Play recording · Original English |
| 03:38 | Narrated visual deck · French · Palabra Delta2 |
| 03:47 | Play recording · French · Palabra Delta2 |
| 04:07 | Narrated visual deck · Spanish · Palabra Delta2 |
| 04:16 | Play recording · Spanish · Palabra Delta2 |
| 04:36 | Narrated visual deck · Yi's language-switching demonstration |
| 04:47 | Play recording · Yi's language-switching demonstration |

Rendered duration: 315.007 seconds. The main visual deck occupies 168.232 seconds (2:48), versus 7:13 in edit 2. Exact times are retained in generated presentation JSON.

## Opening German

**Open directly with the accepted German clip. No narrated preface.**

**Play `freeze-v1-palabra-de-6s.mp4` at normal speed with its own audio.**

## Live Dub · the audience expander

That was German. Ben's source was English. Live Dub keeps the real creator and opens the moment to a wider audience. We are Ben Weekes and Yi Zu. Here is the idea, the engineering, and the path to product value.

## Creativity · keep the human

The creative idea is a hybrid: a real live person, with only the lower face generated from translated speech. We keep the scene, body motion and recognizable creator. The viewer hears another language and sees a mouth that follows it. The creator continues speaking naturally. One live performance can reach people who would otherwise struggle to follow.

## Technical breakthrough · one clock

The technical breakthrough is a shared timeline. Translated audio feeds both Agora publication and the mouth-animation model. A fixed source buffer absorbs translation and rendering time; bounded, pitch-preserving catch-up helps longer phrases fit. Speech that misses its slot is dropped, instead of building endless delay. We expose visual recovery choices and measure the final received output. This is an end-to-end live Agora pipeline, with source-clock control and generated articulation.

## Product value · Agora scale

Agora already carries around ninety billion video minutes a month, using the internal figure supplied by our team. A large opportunity sits wherever visible speakers and multilingual audiences meet: live shopping, education, creators and events. Even an illustrative one percent is nine hundred million minutes a month. We still need to measure the eligible share. The pilot question is simple: does understanding the creator help more viewers stay, participate and buy?

## User experience · speak once

The user experience is straightforward: start, establish a face reference, then speak. The full camera scene stays visible. Palabra can switch target language during a session; Clear scene is an explicit control. Our accepted German, French and Spanish recordings show the experience we want to build on. The next work is smoother animation across movement and lighting, with independent checks of intelligibility and lip sync.

## Implementation potential · creator pilot

Implementation potential starts with a focused creator pilot. Choose one consenting audience and language pair. Measure comprehension, watch time, usable speech and operating cost. Then improve animation, head-motion recovery, lighting and face detail before expanding across Agora's verticals. Agora transport and the licensed Trulience animation dependency are already integrated. Now compare the original English with French and Spanish; we will finish with Yi switching languages inside one session.

## Original English

Now the original English: the source for every translation you have seen. Keep the scene and body motion in mind.

**Play `source.mp4` at normal speed with its own audio.**

## French · Palabra Delta2

Here is French. The original scene stays intact while translated speech drives the generated mouth.

**Play `buffer6-fit15-palabra-fr.mp4` at normal speed with its own audio.**

## Spanish · Palabra Delta2

Here is Spanish, with the same creator and full scene. Listen to the translated voice.

**Play `stable-v1-palabra-es.mp4` at normal speed with its own audio.**

## Yi's language-switching demonstration

Yi's earlier demo changes language within one session. It predates these visual refinements. We will end on the live switching experience.

**Play `yi-demo.mp4` at normal speed with its own audio.**

## Delivery

Yi starts at 8.0 seconds after its startup and runs through the source ending. No narrated outro follows it. The original clips and prior movies stay unchanged. Exact timings are owned by generated presentation JSON; update the cue table after rendering. The HTML deck uses real approved product stills and native vector diagrams. No arbitrary eligible-share, revenue or measured growth claim is made.
