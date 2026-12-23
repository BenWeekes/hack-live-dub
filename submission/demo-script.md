# Live Dub — concise judging walkthrough, edit 4

Target: 5:15. Keep the German cold open, then six brief visual slides (title plus all five equally weighted judging criteria), original English, French, Spanish and Yi last. Slick / ElevenLabs v4 narrates cards only; accepted recordings retain their audio, framing and normal speed. Earlier ten-minute versions remain available.

The 90B monthly baseline is team-supplied. The scenario assumes one third qualifies and gains 10% audience at unchanged watch time: 3B additional participant-minutes/month. At an illustrative realized $1 per thousand this is $3M/month incremental RTC usage revenue, before costs and excluding add-on fees. Full rollout is assumed; this is not a forecast. See [business case](business-case.md).

| Start | Screen |
| --- | --- |
| 00:00 | Play recording · Opening German |
| 00:21 | Narrated visual deck · Live Dub · the audience expander |
| 00:37 | Narrated visual deck · Creativity · keep the human |
| 00:59 | Narrated visual deck · Technical breakthrough · one clock |
| 01:35 | Narrated visual deck · Product value · audience and recurring revenue |
| 02:08 | Narrated visual deck · User experience · speak once |
| 02:38 | Narrated visual deck · Implementation potential · creator pilot |
| 03:11 | Narrated visual deck · Original English |
| 03:20 | Play recording · Original English |
| 03:41 | Narrated visual deck · French · Palabra Delta2 |
| 03:48 | Play recording · French · Palabra Delta2 |
| 04:09 | Narrated visual deck · Spanish · Palabra Delta2 |
| 04:16 | Play recording · Spanish · Palabra Delta2 |
| 04:37 | Narrated visual deck · Yi's language-switching demonstration |
| 04:47 | Play recording · Yi's language-switching demonstration |

Rendered duration: 315.0 seconds. Exact cue times are retained below and in generated presentation JSON. Three revised narration cards use the voice’s normal 1.0× pace; other cards retain 0.95×. Demonstrations remain at normal speed, with no narration over their audio.

## Opening German

**Open directly with the accepted German clip. No narrated preface.**

**Play `freeze-v1-palabra-de-6s.mp4` at normal speed with its own audio.**

## Live Dub · the audience expander

That was German. Ben's source was English. Live Dub keeps the real creator and opens the moment to a wider audience. We are Ben Weekes and Yi Zu. Here is the idea, the engineering, and the path to product value.

## Creativity · keep the human

The creative idea is a hybrid: a real live person, with only the lower face generated from translated speech. We keep the scene, body motion and recognizable creator. The viewer hears another language and sees a mouth that follows it. The creator continues speaking naturally. One live performance can reach people who would otherwise struggle to follow.

## Technical breakthrough · one clock

Built on an existing facial-animation engine, our Hack Day work added live audio translation, tested Palabra Delta2 and Gemini 4 Live, and improved the mesh appearance. We improved face coverage and shading, repaired the chin seam, and added source-timed speech fitting, visual recovery choices and received-output checks. Translated audio feeds both Agora publication and mouth animation on one timeline. A fixed buffer absorbs processing time. Pitch-preserving catch-up helps phrases fit; late speech is dropped to prevent growing delay.

## Product value · audience and recurring revenue

Using our team's ninety-billion-minute baseline, suppose one third of traffic is suitable for Live Dub and reaches ten percent more viewers. With unchanged average watch time, that adds three billion video minutes each month. At an illustrative realized rate of one dollar per thousand participant-minutes, that is three million dollars a month in incremental RTC usage revenue. This assumes full rollout to the qualifying third. Costs still need validation. Live Dub add-on fees are further upside to price in a pilot.

## User experience · speak once

Start, establish a face reference, then speak naturally. The full camera scene stays visible in normal operation. There is one target language at a time; the current Palabra path buffers about six seconds. Palabra supports switching during a session, demonstrated in Yi's earlier build. Clear scene is explicit. Automated transcription, frame and timing checks inspect received output. Human assessment of intelligibility and lip sync, and smoother movement and lighting, remain launch work.

## Implementation potential · creator pilot

Start with one consenting creator, audience and language pair. Measure comprehension, watch time, usable speech and operating cost. Our German, French and Spanish examples use Palabra. We also tested Gemini 4 Live, but selected Palabra for these examples. Improve animation, head motion, lighting and face detail before expanding across Agora's verticals. Agora transport and the external licensed Trulience model are integrated. Now compare the original English with French and Spanish; we finish with Yi switching languages.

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

Yi starts at 8.0 seconds after its startup and runs through the source ending. No narrated outro follows it. The original clips and prior movies stay unchanged. Exact timings are owned by generated presentation JSON; update the cue table after rendering. The HTML deck uses real approved product stills and native vector diagrams. Eligibility, audience growth and realized rates are explicit assumptions, not measured results.

## Final movie cues

| Segment | Start |
| --- | ---: |
| Opening German | 0:00.000 |
| Live Dub · the audience expander | 0:20.867 |
| Creativity · keep the human | 0:36.533 |
| Technical breakthrough · one clock | 0:59.099 |
| Product value · audience and recurring revenue | 1:34.599 |
| User experience · speak once | 2:07.699 |
| Implementation potential · creator pilot | 2:37.699 |
| Original English | 3:11.199 |
| Original English | 3:19.699 |
| French · Palabra Delta2 | 3:40.599 |
| French · Palabra Delta2 | 3:48.199 |
| Spanish · Palabra Delta2 | 4:09.065 |
| Spanish · Palabra Delta2 | 4:15.798 |
| Yi's language-switching demonstration | 4:36.665 |
| Yi's language-switching demonstration | 4:46.698 |

## Sharing version with embedded cover

The current shared MP4 prepends the supplied cover for 2.000 seconds, making its duration 317.0 seconds (5:17). All cues above describe the approved walkthrough body; add 2.000 seconds for the current shared file. Original demo video frames and audio packets are preserved, with equal timestamp shifts. Generated presentation JSON includes the cover and owns current absolute cues.
