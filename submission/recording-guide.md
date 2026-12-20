# Recording Live Dub

Record a short, honest demonstration of the hybrid human/avatar RTE experience. Use headphones, soft front lighting and a stable connection; keep your face large enough to see the lips. Do not show provider settings, environment files, tokens or passwords.

## Suggested 60–90 second sequence

1. Introduce the problem: translated audio alone leaves the speaker's visible mouth speaking the source language. Show original and dubbed side by side.
2. Start Palabra in French. Relax with lips closed until calibration completes; keep a natural frontal pose. Let the readiness indicator become active.
3. Say: “Welcome to Live Dub. We can speak different languages and still meet face to face.” Stop speaking and let the translated output finish. Briefly keep your own mouth closed while the dubbed mouth speaks, making the difference visible.
4. Select Spanish. Show the pending/applying/ready status. Wait for ready, then say: “The video call stays connected when I change the language.” Do not claim Gemini supports this same live switching control.
5. Select German and repeat a short line after ready. Keep captions and the language selector visible so judges can follow.
6. Explain the hybrid: real live face, expression and surroundings; generated mouth driven by the exact translated audio; source and output transported by Agora. A2C weights remain proprietary and external.
7. Close with an RTE use case: multilingual customer support, live teaching or cross-border live commerce. Explain the next quality work: teeth/skin appearance, head motion and lip-sync validation.

## Capture checklist

- Capture translated system audio clearly. Verify a five-second sample locally before the full take; screen recording does not always include browser audio.
- Avoid mixing a second copy of source audio with translated playback. Original preview is silent; do not narrate over the translation.
- Prefer one continuous take. Disclose edits or reused recordings. Label the current source-video delay as four and a half seconds. Unready utterances and excess tails are dropped to preserve source timing. The supplied Yi clip used two seconds.
- Keep the session below three minutes. Use Reset between takes, not during the language-switch sequence.
- A closer face improves judging visibility but also reveals artifacts. Do not describe this prototype as indistinguishable or production-ready.
- Add the second recording to the submission only after checking it contains no private data.

## Claims supported today

The app accepts a selected live Agora publisher or same-page camera, shows passive warm-up, publishes translated audio with an experimental generated mouth, and supports phrase-boundary target changes in Palabra. Thirty delivered frames per second is not a claim that every frame has a successful mouth replacement. Yi's supplied recording demonstrates target changes and visible mouth animation; sampled frames alone do not establish exact phoneme/audio alignment.

## Two-person final edit

Use a short official Hack Day logo opening, then Ben's introduction and live language switches, followed by Yi's complementary demonstration. Avoid repeating the same language sequence twice. End with the team and Trulience A2C credit. Preserve audible speech at cuts; trim silent waiting where it adds no value, and label a condensed edit if pauses or transitions are removed. The opening/closing designs are in title-cards.html; generated media stays outside Git.

## Full presentation

Use [demo-script.md](demo-script.md) for the requested ten-minute narrated walkthrough. Keep original English, German/Gemini, Spanish/Delta2 and French/Gemini at their original length, followed by the supplied Yi switching clip. Use the creator-accessibility/live-shopping story and sources in [pitch-claims.md](pitch-claims.md). Do not assert a verified world first.
