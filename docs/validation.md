# Validation and current limits

## First paired appearance replay

The [appearance review](https://sa-dev.agora.io/live-dub/review/ben2-appearance-20261226/) contains two ten-second, synchronized before/candidate comparisons, with full scene and separately labeled detail crops. Original source seconds 8–18 are used. The progressive excerpt starts at 49.733s of a 62.6s local replay, three repetitions of the same 20.867s supplied clip. Twelve cloned frame-zero warm-up frames and 400ms silent model input are excluded from viewing. This is local deterministic rendering, not a new provider/Agora performance result.

All variants use identical source-observation/PCM hashes and exactly matching per-frame rigid transforms, applied mouth-pose weights, replacement flags and rejection reasons. Generated coverage is 1,875/1,878 frames; source frame 191 is refused on every pass for frontal registration. Selected excerpts avoid that shared failure. Every full-variant AAC packet/timestamp matches, and each short pair/montage uses identical AAC packets/timestamps. No transcription claim is added: accepted French audio is reused unchanged across the pairs.

The interior candidate changes only cavity fill/highlight material settings. Progressive refinement protects the moving lip core and changes calibrated stable exterior skin only: 3 bounded updates, all from source frame 13 repeated, covering 61,790 texels. These are repeated steps toward one observation, not three independent neutral samples or convergence. Maximum stored change is 5.916 sRGB levels / 0.02723 linear against the original atlas. Protected display values remain exact rather than undergoing a float colour-roundtrip. Geometry/sample-count/patch identity stay frozen. Numeric atlas bounds do not establish perceptual quality, and MP4 pixel differences include compression effects.

Final progressive render-owner work: median 6.52ms, p95 8.61ms, max 445.62ms. The periodic material-update spike blocks live rollout; no live switch enables it. Fable 5.2 reviewed twice and found no blocker to default-off experimental code and paired offline comparisons, with remaining pose/shading/occlusion and performance limitations owned by [the experiment document](progressive-appearance.md). Browser checks pass the authenticated page, passive load, posters, ten-second durations, seeking, single active audio and mobile layout.


## Embedded cover for uploaded MP4 previews

The supplied 2.png is now the first actual video frame at PTS zero, held for 60 frames/two seconds with no demo speech. The cover-bearing movie is 317.0 seconds. All 3,744 decoded body-frame hashes match the prior movie, every AAC packet hash is identical, and every original video/audio packet timestamp shifts by exactly +2s (within floating-point print precision). The complete approved 315-second walkthrough is retained. Original sample gap/priming semantics are preserved; the new cover introduces no relative audio/video shift. The prior movie is archived as `live-dub-demo-v4-before-embedded-cover.mp4`. The existing direct MP4 and page URLs now reference this verified candidate, and a local upload copy is `~/live-dub-linkedin-demo.mp4`.

The opt-in real FFmpeg regression creates an offset video track plus AAC input, adds a cover, and checks first PTS, original video timing and identical AAC packets/timing. Run with `LIVE_DUB_MEDIA_TESTS=1` inside the shared slice. The image itself is not regenerated or edited; only the MP4 gains a silent prefix.


## Approved contribution clarification

A second Fable 5.2 textual review returned APPROVED FOR PUBLICATION for the revised exact candidate deck and narration, using Ben’s correction that Hack Day added live audio translation, tested Palabra Delta2/Gemini 4 Live and improved mesh appearance. Model metadata confirms the reviewer. This approves content rather than judging media quality. The candidate was built separately; the active deck/film hashes were verified unchanged until approval and media checks passed. Its optional Spanish 4s-take disclosure and “Automated checks” link were adopted.

The revised film is 315.0 seconds. Its complete assembly is 314.498 seconds; the remaining 0.502 seconds holds Yi’s ending. Clip starts are German 0.000s, original English 199.699s, French 228.199s, Spanish 255.798s and Yi 286.698s. New technical, UX and implementation cards use natural 1.0× narration, with unchanged cards at 0.95×. No demonstration is sped up or shortened. Received-film STT recovers all five demo messages and the product-value, technical/provenance, UX and implementation narration, including live translation, mesh improvements and Gemini testing. Continuous full-film waveform comparison to all five encoded demo parts remains within 0.4ms of expected audio/video timing. This is assembly alignment, not a guarantee of perceptual translated lip sync.

Candidate browser checks pass seven sections, five judging badges, five passive players, available media, single-player audio and mobile layout; movie checks pass order, duration, seeking, full framing and Yi last. Published movie bytes match the verified candidate. The existing pitch URL and version-4 movie path are retained. The former pitch and corrected version-4 film are archived privately; version 1–3 films and accepted source/translation inputs remain unchanged.


## Continuous-playback presentation sync

The original-English review clip is a full-frame transcode of `~/ben2.mov`, not generated/dubbed output. Audio cross-correlation and six video image matches at source seconds 2, 5, 8, 12, 16 and 19 show no median added source offset. The isolated English presentation part also preserves that relationship.

The final version-4 concat previously dropped AAC timestamp gaps while flattening decoded samples into its final audio encode. Full-film decoding (not independently seeking each segment) measured audio ahead of its original part by 0.792s at English, 0.811s at French, 0.862s at Spanish and 0.935s at Yi. Independent seeking obscured the accumulated error; STT and playable chapters did not establish sync. The final encoder now materializes timestamp discontinuities using `aresample=async=1:min_hard_comp=0.001:first_pts=0` before padding and encoding. Correlation against all five demonstration parts from continuously decoded final audio is within 0.4ms of expected video timing. This checks added assembly offset, not inherent translated lip synchronization.

The corrected 315.0-second movie replaces the existing version-4 URL atomically. Video stream SHA-256 is identical; no video frame, source clip, accepted translation or prior version 1–3 movie was changed. The former version-4 file is retained privately as `live-dub-demo-v4-before-sync.mp4`. Browser checks cover seeking, full framing, passive load, mobile layout and Yi last; final-movie STT is repeated after replacement. Generated timing evidence stays private. For future movies compare audio against its source parts over continuous playback and source-image timing; per-segment seeks alone are insufficient.


## Audience and recurring-usage scenario, edit 4

The current film is 315.000333 seconds, with a 314.431-second encoded assembly and a final 0.569-second hold of Yi's ending. Only the product-value image and narration change. German opens at 0.000s; original English starts at 197.699s, French at 226.732s, Spanish at 255.731s and Yi at 286.631s. All clips remain normal speed. SHA-256 checks confirm accepted inputs, Yi and all three earlier films remain unchanged.

The slide and Slick narration model the team-supplied 90B baseline × one third suitable × 10% audience uplift = 3B additional participant-minutes/month, assuming full rollout and unchanged average watch time. At assumed realized rates of $0.50/$1/$2 per thousand, incremental monthly RTC usage revenue is $1.5M/$3M/$6M. The [business case](../submission/business-case.md) owns assumptions, provenance, adoption sensitivity and production-versus-viewer units. These figures exclude costs and add-on fees; they are not measured uplift, contracted MRR or profit.

Browser checks pass seven sections, five 20% judging badges, four decoded images, passive players, media availability, single-player audio, mobile width, film order/seeking, 1280×720 framing and Yi last. The portable HTML embeds five videos, posters and product images in 12,937,347 bytes. Python checks pass 217 tests with one GPU opt-in skipped. Independent STT checks the five demo segments and business-case narration extracted from the finished film; generated transcripts remain private. Previous named validation sections below describe their respective archived cuts.


These checks describe the standalone runtime and its current verification scope. They separate package and
channel functionality from continuous mouth quality. No A2C model/data is part of the export.

## Concise visual judging presentation

Edit 3 is 315.007 seconds (5:15). The main narrated deck is 168.232 seconds (2:48), compared with 432.966 seconds (7:13) in edit 2. Seven HTML sections contain a title, one visual section for each equally weighted judging criterion, and the recorded demos. Four approved product stills and native vector diagrams show creator-to-audience reach, the shared-clock pipeline and the scale scenario. A mobile-only decorative-glow overflow found during browser QA was corrected without changing the desktop movie images.

The scale slide attributes 90B video minutes/month to the team's internal figure and explicitly labels 1% / 900M minutes as an illustration with unmeasured eligible share. The distinct public Agora engagement-minute reference is retained in `submission/pitch-claims.md`. No measured addressable-share, revenue or adoption forecast is claimed.

The accepted German opens at 0.000s; original English starts at 197.599s, French at 226.632s, Spanish at 255.631s and Yi at 286.531s. All demonstration footage keeps its original speed and audio. The complete encoded assembly is 314.331s, with the final fraction holding Yi's last image. Independent Soniox STT of the finished movie recovers all five demo messages/closings plus the scale narration, including its internal attribution, 90B baseline, illustrative 1% / 900M calculation and unmeasured-share qualifier. Proper-name spelling remains a recognizer limit. Source hashes verify every accepted clip, supplied Yi and both previous ten-minute MP4s are unchanged.

Browser checks cover seven sections, five 20% criterion badges, four decoded images, five passive players, media availability, single-player audio and mobile width; film checks cover 5:15 duration, ordering, seeking, 1280×720 framing, Yi last, passive load and links to both previous edits. The portable HTML contains all five videos, posters and product images (12,936,483 bytes). Generated narration, images, analysis and films remain ignored/private. The seven-section deck uses only existing approved still URLs and inline vector graphics; no new private image files enter the source package.

## German-first ten-minute presentation

The second edited walkthrough is 600.016 seconds at 1280×720. It opens directly on the accepted German Palabra take, follows with the Slick / ElevenLabs v4 narrated deck, then plays original English, accepted French, accepted Spanish and Yi last. Yi uses the supplied recording from 8.0 seconds through its ending. No narration overlaps demonstration audio, and demonstration playback remains at normal speed.

Actual final-movie clip starts are 0.000s (German), 466.333s (English), 501.366s (French), 536.365s (Spanish), and 571.732s (Yi). Encoded parts total 599.532s; the remaining fraction holds Yi's final image without cutting its ending. The builder reserves muxing headroom and refuses an overlong assembly rather than truncating the last demo. Versioned working parts avoid first-edit cache collisions.

Independent Soniox STT was run on all five demonstration segments extracted from the FINISHED movie. The German, English, French and Spanish core messages and closings are recovered, as is Yi's final Chinese mug request. Proper-name spelling remains an ASR adjudication limit, not a new translation guarantee. Browser checks pass passive load, version-2 selection, seeking through all demonstrations and the final Yi frame, full 1280×720 framing, first-edit link and mobile layout. The HTML deck retains ten slides, five passive players, available media, single-player audio and mobile layout. The standalone HTML export embeds all five recordings/posters in 12,845,895 bytes.

SHA-256 checks confirm original English, accepted German/French/Spanish, supplied Yi and the first narrated MP4 remain byte-identical after the edit. Generated movie, speech, transcripts and plans remain private/ignored. The first edit remains linked separately. The owning narration source and exact delivery sequence are in `submission/demo-script.md` and `submission/README.md`; generated JSON retains subsecond timings.

## Accepted German rerun and recovery controls

The accepted Palabra gallery now keeps the original English, `stable-v1-palabra-es` Spanish and `buffer6-fit15-palabra-fr` French player/media references unchanged, and selects `freeze-v1-palabra-de-6s` for German. The user accepted the replacement. It retains a 6000ms fixed delay and 1000ms render headroom, reaches 99.89% fresh replacement after activation, and uses freeze-on-gap mode. Its one 34ms hold occurred at session 8.203s during warm-up, before the exported source-content window (~16s). Full content scanning found zero grey-cover/black frames; independent Soniox STT recovers the core message and closing. Proper-name spelling still needs human listening adjudication. Prior takes remain available.

The alternate `hold-v1-palabra-de-6s` uses the same fixed timing with 89.01% fresh replacement and 105 separately counted held-overlay frames; longest hold was 766ms. A held patch preserves its previous position and mouth pose while body/background/audio continue. The [recovery gallery](https://sa-dev.agora.io/live-dub/review/ben2-recovery-options-20261220/) exposes both options beside original-on-gap and English. These are different provider runs; coverage differences cannot be attributed to recovery mode. The cleaner freeze-mode run barely needed recovery.

Live controls support all three modes and can change without resetting translation or its audio ledger. Unit checks cover current-background feathering, exact frame holds, identity/scene invalidation, no future-frame reuse, invalid settings, and authenticated same-origin mode changes. Current verification runs 217 Python checks with one opt-in GPU check skipped. Native transport code is unchanged in this iteration.

The additional Gemini trial with 1500ms headroom and 6500ms source delay still had signed render completion p95 +43.6ms. Its combined two-core slice was throttled in 1112/1944 scheduling periods (57.2%) during 38.869s of media work, using 64.97 CPU-seconds. This measures service, sender and receiver together, not renderer CPU alone. Extra headroom did not eliminate stalls; the established Palabra timing was retained. A later interrupted experimental freeze capture is not a completed quality pass.

## Original-frame fallback and independent final-recording checks

The live publisher now uses the exact current original I420 frame when the generated overlay is missing, invalid, has no state, belongs to another source frame, or has an old identity. No grey processing-region rectangle or full-frame cover is generated. Original mouth motion is visible on these degraded frames and is counted as `source_passthrough_frames`, not replacement. A publisher regression injects all failure cases, a valid overlay and a subsequent failure, checking unchanged bytes, current-frame ordering and source-return diagnostics.

Every final received MP4 below was independently transcribed with Soniox `stt-async-v5`, using only a language hint and no expected transcript/provider captions as a prompt. Uploaded audio/jobs were deleted after fetching results. Every decoded content frame was scanned for the former flat grey cover and black output; none were found. No run of three identical decoded frames and no clipped audio samples were detected. The old and new French Palabra frames were visually compared at 14.9, 15.3 and 15.7 seconds; additional spot checks cover all four takes at 1, 7, 15.3, 16 and 19 seconds. The earlier grey boxes are visible in the preserved before images and absent from the replacement frames. This does not establish natural mouth motion or phoneme alignment.

| Final received recording | Fixed delay | Peak local rate | Content frames scanned | Grey / black frames | Generated after activation |
| --- | --- | --- | --- | --- | --- |
| French / Palabra · `buffer6-fit15-palabra-fr` | 6000ms | 1.50× | 625 | 0 / 0 | 99.79% |
| German / Palabra · `buffer6-fit15-palabra-de` | 6000ms | 1.50× | 626 | 0 / 0 | 78.14% |
| French / Gemini · `original-fallback-v1-gemini-fr` | 5500ms | 2.50× | 625 | 0 / 0 | 81.19% |
| German / Gemini · `original-fallback-v2-gemini-de` | 5500ms | 2.50× | 626 | 0 / 0 | 73.03% |

Generated share is measured over each whole activated trial, whereas the frame scan covers the exported content window. Content remains 20.867 seconds within one-frame/container rounding; there is no offline speech speed-up or video resampling to hide a live overrun. All four passed the calibrated received energetic EOF check. Palabra retains upstream Delta2 defaults, with optional local fitting now tested at 1.5× and a 6000ms fixed buffer. Gemini uses 5500ms and a 2.5× ceiling. Different provider takes/latency/settings make this an iteration, not a controlled single-factor comparison.

The independent transcripts recover the full core message and closing for both final Palabra languages. French Gemini recovers the core message and closing; German Gemini recovers the core message and thanks but omits the final “see you later,” so it fails complete speech retention. Proper-name disagreement (Ben/LiveDub/Hack Day) and occasional wording differences still require listening adjudication; STT is not a human audio audition or proof of naturalness. Earlier 4500ms German Palabra trials lost the content-consumption phrase. One measured phrase received 7.54 seconds of PCM for a 5.36-second source slot, with the last energetic delivery 1107ms after the ending commitment deadline; the modest 1.3× limit alone could not repair that missing material. The final 6000ms/1.5× test recovers that phrase in independent STT. No claim is made that every future phrase will fit.

One failed German recording exposed damaged positive LDT1 metadata (approximately 5.9×10^18 ms). The native bridge now checks duplicated capture/presentation agreement and a Unix-ms 2000–2100 range before rate limiting/forwarding; corrupt metadata falls back to SDK timing. Native tests include the observed scale, mismatched fields and out-of-range epochs. Failed recordings and startup timeouts are retained as failures, not quality passes. Trial metadata now distinguishes canonical render FPS from transport FPS.

[Independent transcripts, full analysis and before/after frames](https://sa-dev.agora.io/live-dub/review/ben2-quality-20261220/) accompany the updated [Palabra review](https://sa-dev.agora.io/live-dub/review/ben2-palabra-selected-20261220/) and [Gemini comparison](https://sa-dev.agora.io/live-dub/review/ben2-gemini-catchup-20261220/). Previous page versions and recordings remain linked. Current Python verification runs 211 checks with one GPU check skipped by default; native checks/build pass. Browser checks retain passive loading, full-frame posters, title/video-only 2×2 layout, seeking, one-at-a-time playback and mobile layout. Export audit covers the updated source package, excluding recordings and private STT credentials/results.

## Current source-clock comparison (December 20)

The selected 2×2 page retains the clean `stable-*` native Agora recordings below plus original English. Complete viewing-copy pixel scans found zero flat processing-region cover frames in these three selected clips. This one-subject result does not establish universal no-flicker performance. All previous recordings remain available. Each uses full source framing and a finite source window; viewing copies match the 20.867-second input within container/frame rounding. Published PCM enforces the declared end. Review audio uses a sample clock anchored to published PCM onset, not an independent end-to-end latency measurement.

| Selected recording | Source delay | Replacement after activation | Median render |
| --- | --- | --- | --- |
| `stable-v4-gemini-de` | 4500ms | 100.00% | 15.597ms |
| `stable-v1-palabra-es` | 4000ms | 100.00% | 16.812ms |
| `stable-v5-gemini-fr` | 4500ms | 100.00% | 18.459ms |

All three completed the finite-window recording check. Coverage excludes current-source protective covers and does not prove natural motion or phoneme accuracy. Current verification runs 211 Python checks, with one GPU check opt-in. Historical measurements below retain their named scope. Gallery browser checks confirm four full-framing posters, large 2×2 desktop layout, mobile layout, passive load, seeking and one-at-a-time playback.

## Current-frame flicker recovery

Pixel inspection of the previous `clock-final-*` viewing copies found flat processing-region cover frames: German 11, Spanish 4 and French 2. These are deliberately covered fallback frames, not encoded black rectangles from the generated mouth. Spanish events were isolated frontal-registration rejections. Current recovery uses independent full-detection references and unchanged compositor gates; successful current-frame recovery counts as generated replacement. The first `stable-v1-palabra-es` native trial completed with 100% generated replacement after activation; broader provider captures and visual checks are tracked separately from this one-clip result. Tests now include bounded candidate retries, missing LK results and prevention of chained flow references. No arbitrary-motion or universal no-flicker claim follows from this sample.

## Checked

Shared Ubuntu host, Tesla T4, combined two-core parent cgroup including Chrome/compiler.
Fresh Python3.12 environment installed from this project's lockfile; no renderer Python
path or environment overlay was used. A process-local NVIDIA library workaround was
needed on this particular host; it is not included or required on a healthy GPU system.
The external A2C and MediaPipe files were supplied only by ignored local settings.

| Check | Result and scope |
| --- | --- |
| Python checks |80 pass, including lifecycle/authentication and pressure handling. Initial extraction coverage includes: geometry/opacity, audio/model timing, cancellation cleanup, provider PCM/message parsing, channel tokens/UID validation, HTTP auth/single-session/mute, slow-provider video-ingest separation, string-UID path isolation and transcript-free report archives. |
| Native checks/build |Pass against the pinned SDK and callback patch. Includes media framing/descriptor interruption, three-minute bounds, full-HD normalization, letterboxing, four rotations and malformed-plane rejection. |
| Distribution |Wheel includes web files/config/one reference mesh and its eight declared assets. Imported and initialized from an extracted wheel outside the source checkout; rendered reference and external A2C inference loaded successfully. |
| Camera → Palabra → Agora |Final25s wall-time sample,20.21s reported media time: original input415frames,255generated replacements,459,820translated48kHz samples; median30received output fps. Browser showed warm-up, active and degraded states; no page errors. File-backed fake camera/mic, not a physical acoustic echo test. |
| Existing numeric UID / supplied tokens |Separate browser published1280×720/15fps as UID112233. Viewing page never requested a microphone.29.57s media sample,379source frames,210replacements,680,600translated samples, median30received output fps, zero page errors. |
| Existing string accounts / supplied tokens |Separate publisher account `presenter`, viewer `viewer`, observer `translator`;19.4s media sample,258source frames,126replacements,358,560translated samples, median29received output fps; warm-up/active/degraded all observed, zero page errors. |
| Provider connections | Both configured providers returned translated audio. Gemini: 17s audio from an 18s source feed. Palabra: 49.56s audio through a 65s speech feed, staying connected beyond one minute. These confirm connectivity/output, not perceptual translation quality. |

Source-frame rate and generated-mouth coverage are below received output frame rate in
these capped, co-located tests. The existing-channel trials have materially worse
replacement coverage because an extra source tab/encode/decode shares the same two-core
budget. They demonstrate routing and translation, not continuous30fps replacement.
Independent French STT/perceptual phoneme alignment was not rerun for this extraction.
Caption/audio packets and the shared PCM ledger verify the integration, not mouth realism.

## Limitations

Single publisher/single face, mostly frontal pose, passive closed-mouth warm-up. Tracking,
coverage, pose and missed deadlines pause publication on a validated closed-mouth frame.
Current source-clock operation uses a four-second buffer and moving source-region covers during recalibration or tracking/render failures. Previous snapshot-hold measurements below describe their named earlier recordings. Token renewal and end-to-end media encryption
keys are not implemented. Every listed target has passed provider-only checks; camera, Agora and
renderer runs have used French only.
An external input app requires appropriately scoped caller-supplied tokens; testing used
a separate channel in the configured app, not an unrelated customer's Agora project.

A2C model shape/version compatibility is checked on load. Its provenance/access is supplied
by the operator; this project does not train or distribute it. GPU context startup/cleanup
can still hang in a faulty driver. Systemd process/resource/runtime limits bound deployment;
that is not a driver repair. Provider input drops and output underruns remain counted.

Raw private evidence is under ignored `.run/`. The base extraction was externally reviewed
using the requested `claude-fable-5-2` model; the security/routing findings and dispositions
are in [review.md](review.md). Sanitized aggregate results: [validation.json](validation.json).

The standalone service is installed separately as `live-dub.service`, with an HTTPS nginx
prefix `/live-dub/`. Its API accepts the trusted authenticated loopback proxy; optional operator tokens support direct calls. Browser access uses the existing nginx site login. Host-specific NVIDIA compatibility libraries were copied into a private
cache outside either repository. They are not part of the export. The combined two-core
slice remains unchanged. No browser or source begins automatically on page load.

## Current preview and repeat-call checks

A short Chrome/Agora/Palabra trial on the shared Tesla T4 host measured median 30fps capture/send/output receive and 29.6fps native input intervals, without page errors. All workers shared the two-core budget. This does not establish continuous generated-mouth coverage. Sanitized evidence: [live-preview-check.json](live-preview-check.json).

The current 180-second lifetime includes startup. A short Chrome test with mocked control/RTC responses exercised server expiry, browser deadline and manual Reset: three starts and three stops, with the UI ready to start again. No full-duration live run was required. Native checks and 80 Python checks passed for this code; this documentation update did not rerun media or model workloads.

## Live target switching and presentation timing checks

Run on a development Mac without Agora, a camera, the renderer or A2C weights. Nothing in this section establishes viewer-visible lip sync or audible handoff quality.

| Check | Result and scope |
| --- | --- |
| Python checks | 107 pass. Added coverage: target updates built from the complete task, acknowledgement ordering, both switch directions, late audio from a previous target and from an earlier same-language segment, refused and unanswered updates with retry, command spacing, phrase lifetime, the session's drain gate and repeat selections, the HTTP route, pose availability at render start, recorded Palabra pacing with 25ms of extra lateness, flushing a phrase ending at its last chunk and on a target change, the late-pose counter, listener delay and monotonic audio timestamps. |
| Palabra provider behaviour | One provider-only session fed synthetic English speech. `it` and `fr` were accepted as targets from `en`. An update was acknowledged `updated` in 130 to 240ms and `unchanged` for identical settings. An invalid target returned `VALIDATION_ERROR` and a burst of seven commands returned `RATE_LIMIT_EXCEEDED` after five; the task kept running both times. An update sent while a phrase was being delivered ended that phrase after 200ms with no `last_chunk`, and the next part produced no audio. Speech not yet confirmed when an update applied was rendered in the new target. Audio arrived as 20ms chunks in bursts up to 88ms behind real-time pacing. |
| Adapter and session against Palabra | The real adapter, ledger, model read and publish clock, with synthetic speech in, a memory publisher, and the model's audio front end in place of its weights. Three sessions of six phrases each. Italian to French in silence was ready in 135 to 176ms. A return to Italian selected 0.3s after a spoken line waited 2.2 to 2.6s for that line's French dub to be delivered and leave the local queue, then applied. A refused target left Italian running and the following switch succeeded. No session had mid-phrase silence or dropped chunks, and audio timestamps advanced in 10ms steps. The third session ran with the phrase-ending flush and every phrase reached the ledger sample for sample. Between 2 and 50 of about 970 frames per session started rendering before the following mark arrived, without model inference time. The latest chunk seen was 102ms behind real-time pacing. |
| Page | The real page script and routes with scripted media and provider, driven through a DOM stub rather than a browser: switching label, ready state, latest choice on repeat selections, refusal and retry, reset, and a fixed selector for Gemini. |

Not checked: a person speaking through camera, Agora and the renderer; how the Italian to French handoff sounds; whether the mouth settles in the pause; and scheduling slack for the model read on the shared two-core host.

## Target language sweep

Run on a development Mac in the same provider-only arrangement as the switching checks above: the real Palabra adapter, `LiveSession`'s ledger, language pump, model read and publish clock with a memory publisher, and synthetic English lines from macOS `say` at 16kHz. The sweep used six provider sessions and 4.8 minutes of streamed audio. Five sessions started in Italian and one in Portuguese. Each target was entered and left with `set_task`, and the speaker said one or more short lines while it was active. The lines were "Please bring me the blue mug.", "My brother bought a blue bike." and "I am still here and still speaking." Python checks: 111 pass.

| Target | Switches in / out, applied | Acknowledged (ms) | Lines | First audio after speech (ms) | Worst lateness (ms) | Largest gap (ms) | Margin left (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| fr | 3/3, 3/3 | 128–182 | 6 | 1214–1349 | 78–89 | 100–109 | 25–137 |
| es | 3/3, 3/3 | 145–160 | 5 | 1091–1306 | 49–88 | 95–108 | 32–40 |
| de | 3/3, 3/3 | 135–225 | 6 | 1249–1444 | 85–93 | 104–113 | 18–29 |
| it | 14/14, 14/14 | 128–225 | 2 | 1286–1586 | 87–92 | 105–107 | 9–29 |
| pt | 2/2, 2/2 | 127–219 | 4 | 1177–1258 | 84–87 | 104–107 | 18–40 |
| tr | 2/2, 2/2 | 127–209 | 4 | 1234–1395 | 88–89 | 107–110 | 14–102 |
| ja | 4/4, 4/4 | 128–206 | 7 | 1106–1298 | 83–89 | 104–110 | 24–34 |
| zh | 2/2, 2/2 | 128–178 | 3 | 1231–1609 | 11–87 | 107–111 | 26–72 |

- Every update was acknowledged `updated`, including each return to Italian. Each line produced one phrase. Each phrase ended with `last_chunk`, was tagged with the active target, arrived as 20ms chunks and put exactly 960 ledger samples per chunk in the ledger.
- Lateness is measured against real-time pacing from a phrase's first chunk. Margin left is how far the phrase's audio stayed ahead of the model read when each chunk arrived. Each phrase was replayed offline at its recorded arrival times through `on_audio` and the model read. No phrase had a gap at its recorded pacing in replay. In each session `audio_underruns` equalled the number of phrase starts after the first, so there was no mid-phrase silence. With 25ms of extra lateness added from each phrase's latest chunk, 8 of 37 phrases gained one gap: 3 German, 2 Japanese, 1 Italian, 1 Portuguese and 1 Turkish. A rerun of German, Japanese and French gave German 24 to 29ms and Japanese 27 to 34ms of margin. The same spread appears in Italian, so it is not a property of one language. The recorded French phrase in the timing checks leaves 28ms.
- Return trips Spanish → German → Spanish and Japanese → Chinese → Japanese, and Portuguese → Turkish → Italian → Portuguese from a Portuguese start, admitted no chunk from a phrase first seen before the current segment and dropped nothing. The drain gate meant no late audio from an earlier segment arrived, so these runs did not exercise `earlier_segment` against the provider. The adapter tests cover that path.
- An invalid target `xx` was refused with `VALIDATION_ERROR` in 49ms. Spanish stayed active and dubbed the next line, and the following switch to Italian applied.

These are one to three runs per target, two to seven phrases each. They are not error rates. They also say nothing about translation quality, voice or pronunciation, or lip sync.

Not checked: the audible handoff between targets, the generated mouth in each language, and camera, Agora and session continuity through any switch.


## Hackathon build checks

The current suite runs 113 checks: 112 pass and the opt-in EGL check is skipped by default; that EGL check also passes when enabled. An additional opt-in EGL rendering check verifies that mouth highlight shading dims the reference mouth interior without changing the surrounding image. The paired 512×512 reference render changed 407 pixels; their mean channel value fell from 148.05 to 128.60, and every other pixel stayed identical. This is a controlled reference-mesh check, not a claim of improved phoneme prediction or personalized tooth geometry.

The public package includes Yi's supplied 35.8-second recording, transcoded to 30fps for presentation. It demonstrates the existing switching build before the new teeth shading. Visual inspection sampled the French and Spanish talking sections and the language changes; audio accuracy and exact lip sync were not independently established from those frames.

A new full Chrome/Agora candidate run was attempted but refused by the host's disk-headroom safeguard before media startup. It is not counted as a passing end-to-end test. Keep the 5 GiB threshold enabled and repeat a short live check once disk space is available.

A real headless Chrome UI check with mocked RTC/control responses passed Palabra target selection, fixed Gemini target, input mute, Reset/restart, desktop/mobile layout and the pitch page without page errors. This checks browser behavior, not provider media. The opt-in EGL shading regression passed.

A short real Chrome/Agora/Palabra session reached a French-to-Spanish change on the same session: requested at 11.641s, applied at 12.941s and ready at 13.071s (130ms acknowledgement). It produced 255,360 translated 48kHz samples. The open-mouth still used in that first fixture admitted zero calibration samples, and browser/source delivery then stalled; it is not a passing visual or performance test. A corrected closed-mouth browser rerun was refused under shared-host CPU admission pressure. These limits are recorded rather than hidden by relaxing safeguards.

The corrected Yi face was also checked directly through the GPU passive compositor: eight accepted samples, successful replacement and 100% generated-mouth coverage for a controlled open pose. Before/after inspection confirms the tooth-highlight change while preserving the same skin calibration. This isolates appearance and geometry from browser/provider scheduling and does not verify live phoneme sync. Native Go checks pass in the hackathon module.

The deployed pitch and reviewed recording are protected by the existing site login. Browser checks confirm the recording loads and plays from the local route. The portable HTML builder embeds the hash-checked recording for offline review.

The compact studio layout passed the Chrome control-flow and desktop/mobile checks with no page errors. Selectors, microphone mute and language handoff remain above the videos; advanced connection/audio settings and diagnostics are collapsible below them.

## Closed-mouth continuity checks

The current Python suite runs 130 checks; all pass with the optional EGL shading check enabled. Regression coverage includes failed registration, missed render deadlines, stalled input, snapshot refresh during a hold, queued frames from a previous identity, recovery hysteresis, translated-PCM silence and idle model drift. An actual publisher check verifies that missing/failed frames publish a closed-mouth snapshot and do not increment original-mouth return counters. Native Go checks/build and the export audit pass.

A separate short Tesla T4 GPU compositor check admitted eight calibration samples, generated a closed-mouth snapshot, hid the original lips during an injected registration failure, and verified a closed snapshot can hide failed registration. Manual scene clearing is covered by the publisher/session and HTTP regression checks. It used the installed NVIDIA 580.196.07 runtime, without the obsolete private library overrides. No driver or global GPU library was changed.

A 24-second browser observation on the deployed service used a stationary closed-mouth camera fixture and synthetic English speech through Agora, Palabra and the external A2C model. Chrome and the app shared the existing two-core slice. It published 746 output frames: 392 generated frames and 224 closed-mouth hold frames, with the remaining frames waiting blank for readiness. The session produced 282,360 translated samples, observed both active speech and silence-gated poses, and recorded zero original-mouth returns and no page errors. Final output receive rate was 30fps; rendering median/p95 was 42.4/55.1ms. These holds are protective freezes, not successful articulation. The fixture does not establish stability for a moving face, acoustic translation quality or perceptual lip sync. Private evidence is in `.run/flicker-check.json`.


## Manual scene and cavity shading checks

With the live worker's automatic clearing disabled, a controlled GPU trial preserved eight calibration samples through a large illumination change and over 500ms of tracking loss. An explicit clear reset samples once, kept the previous closed whole frame visible, and recovered generated output after recalibration. No automatic scene/tracking resets or post-activation blank frames occurred in that trial.

A 24-second deployed Chrome/Agora/Palabra trial exercised Clear scene in the same running session: exactly one manual reset, zero automatic resets, 542 generated frames, 85 closed-mouth holds, 271,960 translated samples and zero original-mouth returns. All 196 decoded-video checks after activation were non-black. Final received video was 30fps; render median/p95 was 26.8/40.2ms. Both translated speech and silence were observed; there were no page errors. The face fixture was stationary, so this checks manual-control continuity rather than moving-face realism. Private evidence: `.run/manual-scene-live-check.json`.

The real Chrome control test verifies Clear scene is disabled before Start, enabled during a session, and preserves its session ID; language switching, mute, Reset and desktop/mobile layouts also pass. All 130 Python checks pass with the EGL test enabled. That GPU test verifies warm shadow fill lifts dark mouth texels while bright pixels and surrounding skin remain identical. A calibrated GPU composite was inspected side by side: cavity detail is gently lifted without changing the face texture. This is an appearance adjustment, not a personalized reconstruction of the speaker's mouth.


## Lower-face source suppression checks

A deterministic compositor regression changes source pixels in both cheeks and the chin while holding the generated image and registration fixed. The lower-face path reproduces the same generated pixels in all three regions and preserves the upper face and outside area.

A Tesla T4 GPU check calibrated eight closed-mouth observations, then injected source skin changes under a fixed validated observation. All 842 left-cheek pixels, 1,124 right-cheek pixels and 695 chin pixels remained identical to the generated baseline. The side-by-side composite was inspected. The separate GPU recovery check also passed after broadening coverage: prolonged tracking loss retained calibration, one manual clear held a closed whole frame, and rendering recovered without blanking. These isolate skin leakage and continuity; they do not establish perceptual realism for moving faces or uncontrolled lighting. Private evidence: `.run/lower-face-comparison.png`.


The deployed lower-face path also passed a 24-second Chrome/Agora/Palabra observation: 523 generated frames, 93 closed-mouth holds, 276,240 translated samples, one explicit scene clear, zero automatic clears and zero original-mouth returns. All 197 decoded-video checks after activation were non-black. The final receive-rate sample was 31fps; render median/p95 was 31.6/43.0ms. The browser observed lower-face replacement during both speech/silence operation without page errors. This used the stationary face fixture and does not establish moving-face realism. All 130 Python checks pass with EGL enabled. Private evidence: `.run/lower-face-live-check.json`.


## Ben source and received-media trials

Ben's supplied 20.866-second 1920×1080 recording is the private input for the opt-in native Agora trials. A three-second silent closed-frame lead-in and ten-second silent tail are explicit test preparation. The room-framed French baseline translated the complete clip but never calibrated: 553 frontal-registration rejections and 493 missing-face frames, so it is labeled audio-only rather than a visual success. A fixed 1120×630 crop at (400,120), scaled to 640×360 by the source publisher, completed calibration with 81.9% generated replacements after activation, 189 protected holds and zero original-mouth returns. Those are different source framings, not a controlled renderer-only comparison.

The independent requested `claude-fable-5-2` read-only review identified the Gemini resampler-tail and command-spacing race paths. Focused regressions now cover English echo configuration, a single flush per Gemini phrase, a fresh switch-boundary check after spacing, and authenticated/range-limited review-file access. Subsequent recordings and per-language measurements are served from ignored `.run/reviews/` and do not enter the public source repository. They retain provider captions, explicit framing and code revision; captions do not independently verify the audio. A sample clock verifies shared SDK handoff PCM, not received phoneme alignment.


The first received-media Delta2 French trial used the explicit simultaneous model, the 2.5-second source buffer, 1,200kbps native video and the bounded mask warp. It produced 951 generated frames out of 976 post-activation frames (97.4%), with 35 protected hold frames over the complete run and zero original-mouth returns. Render median was 24.8ms. The earlier framed standard-model run reached 81.9%; model, bitrate and rendering settings changed together, so this is an iteration comparison rather than a single-factor causal claim. Provider captions cover the supplied clip; acoustic accuracy remains unverified independently.

Delta2 currently enables English input to French, Spanish and German here, using the [published Delta2 settings](https://docs.palabra.ai/docs/streaming_api/recommended_settings_delta2). The final review matrix tests these three pairs with Delta2 and all seven requested targets with Gemini 4. First-source/translated-playout onset measurements are added to each result; only the video buffer is fixed, not the provider's speech availability.


## Current Ben clip comparison

The selected recordings are available at the [authenticated comparison page](https://sa-dev.agora.io/live-dub/review/ben2-20261219/). Each uses the same supplied 20.866-second clip and explicit face crop, through a native Agora source publisher, the deployed controller/provider/A2C path and an independent native Agora receiver. Silent calibration lead-in and tail are included in session counters. Viewing clips remove initial calibration where its timestamp is known. Recordings and earlier iterations remain private runtime data, outside Git.

| Provider | Target | Generated share after activation | First received energetic audio after source onset | Render median |
| --- | --- | --- | --- | --- |
| Palabra Delta2 | French | 98.7% | 2.04s | 24.0ms |
| Palabra Delta2 | Spanish | 98.0% | 2.08s | 25.0ms |
| Palabra Delta2 | German | 96.7% | 2.70s | 24.1ms |
| Gemini 4 | English | 97.1% | 3.65s | 24.4ms |
| Gemini 4 | Chinese | 97.6% | 2.22s | 24.4ms |
| Gemini 4 | French | 95.8% | 2.38s | 23.5ms |
| Gemini 4 | Spanish | 97.7% | 2.38s | 25.3ms |
| Gemini 4 | Japanese | 94.0% | 2.38s | 24.6ms |
| Gemini 4 | German | 93.9% | 2.38s | 25.9ms |
| Gemini 4 | Turkish | 95.2% | 2.31s | 25.3ms |

All ten selected runs produced translated audio and generated replacements, with zero decoded full-black frames after activation and zero original-mouth return counters. Generated share includes the explicit lead-in/tail and protective holds; it does not prove convincing articulation. Measurements are one short clip per selected target, with additional visible tuning variants rather than error-rate estimates.

The fixed source-video buffer is 2.5 seconds. First-audio figures use a sustained decoded-energy onset (PCM16 RMS at least 160 for 20ms) and the subscriber render clock against source receipt. A few older recordings were measured from their encoded audio presentation plus the recorded video anchor; these are approximate first-utterance estimates, not independent speech recognition or per-word semantic alignment. Very small Gemini pre-roll signals are reported separately and are not treated as fast speech. English echo and Delta2 German miss the requested 2.5-second onset budget in these samples; the page preserves those results.

The selected low-buffer tests use 160ms renderer headroom and 160ms Palabra input packets. Standard CLI defaults remain 240ms/320ms; each artifact records its settings. The native encoder is 1200kbps. A shorter packet affects transport batching, not Delta2's automatically tuned translation queue. The phrase-continuation margin remains 120ms to preserve measured burst tolerance.

A single bounded Delta2 session also replayed the source through French → Spanish → German. Both updates were requested during ongoing speech, waited for it to drain, then became ready without resetting calibration or RTC. There were two acknowledged switches, no dropped-language chunks, no resets, no original-mouth returns and no post-activation black frames; generated share was 93.8%. Requests waited roughly 20 seconds because the clip kept speaking; command acknowledgement after applying was about 1.17 seconds. Chapter buttons seek to the replayed language segments in the recording.

The real-browser review check passed seven language rows, passive page load/reload, single-clip audio playback, language-chapter seeking and mobile layout without page errors. These checks do not establish speaker diversity, occlusion robustness, acoustic translation accuracy or perceptual phoneme sync. Independent source-code review findings informed the phrase-flush, command-spacing and snapshot freshness changes; broader lighting/identity work remains a pilot gate.

Current source validation passes all 143 Python checks with the optional EGL GPU check enabled. Native transport checks/build passed after the encoder change.


## Selected clips and audio continuity

The [private shortlist](https://sa-dev.agora.io/live-dub/review/ben2-selected-20261219/) preserves Ben's selected `v3-gemini-de`, `v4-palabra-es` and `v3-gemini-fr` alongside the original English recording. Fresh audio-continuity retests are displayed separately; no existing take was silently edited or retimed. Build the page with `python3 scripts/build_selected_review.py`.

Decoded Spanish v4 audio has a near-silent interval at 7.93–8.63 seconds. New chunk-level diagnostics caught ~550ms delivery stalls inside a provider phrase with the old 120ms reserve. Later trials exposed stalls around 700–1060ms, so a 600ms attempt was insufficient. Palabra now has a 1200ms reserve; Gemini retains 120ms. An initial verification run overlapped GPU tests and is retained as a loaded-host iteration; final media trials ran sequentially without competing verification work.

| Fresh take | Speech reserve | Inserted mid-phrase gaps | First received energetic audio after source onset | Generated share after activation |
| --- | --- | --- | --- | --- |
| audio-v4-palabra-es | 1200ms | 0 | 3.17s | 98.5% |
| audio-v2-gemini-de | 120ms | 0 | 2.72s | 96.5% |
| audio-v2-gemini-fr | 120ms | 0 | 2.94s | 92.3% |

These final takes recorded zero inserted mid-phrase gaps and no full-black frames after activation. These are short-run results, not a guarantee against longer upstream stalls. The earlier 600ms attempts remain in the full review history. Phrase-end handling preserves the boundary while the next phrase's initial samples remain inside the streaming resampler, so between-phrase starts are not mislabeled as underruns. Diagnostic counters from earlier experimental runs predate that classification fix.

The video buffer stays 2.5 seconds. Palabra's increased reserve adds 1080ms of scheduling latency compared with the earlier selected take; its new first-audio onset therefore exceeds 2.5 seconds. Gemini has no additional reserve relative to the original selected takes; provider timing remains variable. Onsets are approximate waveform-energy measurements, not independently recognized words. Received pauses that the provider itself generates are not removed, and no speech is accelerated, invented or dropped.

Regression coverage includes a 1070ms mid-phrase delivery hole with burst catch-up, longer-than-reserve failures retaining all received samples, and resampler buffering at phrase starts.

All 146 Python checks pass with the optional EGL GPU check enabled for the current source.
The selected-page browser check passes the exact four requested primary recordings, three retests, passive load/reload, single-clip audio, seeking and mobile layout with zero page errors. Unauthenticated access returns 401; authenticated media byte ranges return 206.


## Full original framing and finite-source duration

The primary [comparison page](https://sa-dev.agora.io/live-dub/review/ben2-selected-20261219/) now uses complete camera framing for English, German Gemini, Spanish Delta2 and French Gemini. Explicit JPEG posters show previews before playback. Earlier selected cropped takes remain collapsed inside each language card. New trials use room-framed source publication at 640×360 and the controller's internal tracking region; only validated generated colour/matte returns to the complete source image.

The original source is 20.867 seconds of prepared media (container padding rounds to about 20.9 seconds). Earlier ~32-second viewing files included explicit calibration and ten-second silent test tails. The new `--source-window` viewing copies remove test preparation and keep the complete energetic translated ending plus a 150ms safety tail. They are neither accelerated nor truncated to pretend to meet the live duration target.

| Full-frame take | Viewing duration | Speech past delayed input-length window | Generated share after activation | Inserted mid-phrase gaps |
| --- | --- | --- | --- | --- |
| fullframe-fast-palabra-es | 22.27s | 1.26s | 87.2% | 0 |
| fullframe-gemini-de | 22.94s | 1.93s | 86.6% | 0 |
| fullframe-gemini-fr | 24.11s | 3.10s | 84.6% | 0 |

All three selected full-frame trials produced zero full-black frames after activation, zero original-mouth return counters and zero inserted mid-phrase gaps. Protected holds remain, and the generated share is lower than the earlier source-cropped trials. Full framing, continuity and acoustic realism are different claims. These are single short-source trials, not proof of sustained real-time capacity or independent translation quality.

The 720p end-to-end trial exceeded the shared two-core CPU budget and published no accepted generated frames despite internal calibration. It is retained as an audio-only/visual failure. The 640×360 full-frame path initially spent ~39ms in visual work. Restricting matte restoration to grid-aligned nonzero bounds reduced the selected Spanish render median to ~24.5ms; 40ms Palabra input packets were also enabled in that iteration. Overall Spanish viewing duration fell from 23.66s to 22.27s across these changing settings; this is not a controlled single-factor improvement.

Chunk scheduling lead in the preceding continuity takes stayed roughly 1.0–1.6s for Palabra and 0.52–0.83s for Gemini, rather than growing throughout the clip. In the selected 40ms Spanish run it fell as low as 428ms, only ~28ms beyond the model horizon at 160ms headroom. This exposes a depleted jitter reserve, not a large local queue that can safely be played much faster. Provider waits, phrase timing and target speech duration still overrun the 2.5-second source-video window. Exact input/output duration matching is not yet met; a long continuous test is needed to assess cumulative drift.

The current source passes all 152 Python checks with optional EGL enabled. New regressions check complete-frame geometry, unchanged background pixels, opaque generated coverage after downsampling, whole-frame neutral snapshots, sustained last-audio measurement, 40ms packet sample preservation and bounded dimensions.


### Continuous pacing check

Two additional one-session native trials replayed the 20.867-second room-framed source three times back to back: 62.6 seconds of content, with no added inter-copy silence, then one final drain. Both providers returned captions covering all three copies. Source discontinuities at repeat boundaries are part of this fixture.

Spanish Delta2's final thanks captions were observed at 25.44s, 46.39s and 66.99s (20.95s/20.60s apart). Its last received energetic speech ended approximately 3.91 seconds after source end. Two inserted mid-phrase gaps remained in this longer run; generated share was 75.4%, with no post-activation black frames or original-mouth returns.

German Gemini's final thanks/farewell captions arrived around 26.98s, 47.22s and 66.98s (20.24s/19.76s apart). Its final energetic speech ended approximately 3.08 seconds after source end, 0.58 seconds beyond the 2.5-second delayed window. It recorded zero inserted mid-phrase gaps, 78.6% generated share and no post-activation black frames or original-mouth returns.

These results suggest approximately real-time throughput over this one-minute fixture rather than continually increasing backlog; they do not prove longer-run behavior or other target languages. They also show that the fixed 2.5-second latency target is not consistently met. Provider-generated silence, translated phrasing/duration and jitter protection must be separated from processing capacity. Both continuous captures and JSON reports are linked from the comparison page.

The browser check verifies all four primary full-frame poster images decode before playback, the four requested comparisons, passive load/reload, seeking, single-clip audio and mobile layout without page errors.


## One-second chin boundary and comparison grid

The original English frame and all three dubbed frames were inspected at one second. The source jaw is open while the generated dubbed mouth is still closed. The old calibrated skin ended near the neutral chin, with a short feather; the focused compositor also omitted jaw/neck deformation outside that skin matte. A horizontal chin/neck handoff was therefore visible even before translated speech. The old matte was curved, not a rectangular crop. The earlier source-cropped path also had the narrow chin boundary.

A controlled GPU comparison uses the same source frame, closed pose and eight closed-mouth observations. Extending neutral correspondence/capture with three upper-neck controls moves the blend below the chin. Full-frame restoration now carries the analytic jaw/neck support as well as generated skin. The controlled closed frame shows the chin seam removed; three open rig poses (`lipsJawDown` 0.25/0.5/0.75 with corresponding lip opening) passed opaque lip/chin coverage at 1.0. The source-frame mouth gap was about 0.335, checking suppression of an open original jaw while output is neutral. This is a single frontal subject, not a broad perceptual validation. The page links enlarged before/after details from that controlled test.

The first 30fps live attempts removed the seam but exceeded the shared CPU budget: generated share was 30.2%, then 59.1% after avoiding a full-frame RGB support reduction. The final hosted target is 20fps, with the same audio clock and 2.5-second source delay. Fresh native Agora/provider/A2C recordings are now the four primary cards in a desktop 2×2 grid; mobile stacks them. Full-camera framing, explicit posters and earlier recordings remain.

| Selected chin-fixed recording | Render target | Generated share after activation | Black frames after activation | Inserted mid-phrase audio gaps |
| --- | --- | --- | --- | --- |
| chinfix-v3-palabra-es | 20fps | 98.8% | 0 | 1 |
| chinfix-gemini-de | 20fps | 97.8% | 0 | 0 |
| chinfix-gemini-fr | 20fps | 95.3% | 0 | 0 |

All selected runs recorded zero original-mouth returns. The updated one-second frames were inspected from the actual received recordings. A separate GPU injection check kept all 1100 left-cheek pixels, 1392 right-cheek pixels and 2204 chin pixels unchanged when source skin was altered under a fixed observation. This checks source-articulation suppression, not perceptual realism. Protective closed whole-frame holds remain part of delivery. The Spanish audio gap remains a provider/delivery limitation; this visual change does not claim to resolve it or the earlier duration target.

All 155 Python checks pass with optional EGL enabled. New regressions cover opaque chin coverage through 35% of mouth width, refusal beyond supported geometry, preserving jaw deformation below the skin matte in both live/neutral full frames, analytic support covering every changed neck pixel, and bounded render-rate settings.


The selected comparison gallery now fills the desktop viewport with four larger title/video-only cells. Browser verification passes 2×2 positioning, enlarged cell widths, no paragraphs/details beneath players, passive load/reload, poster decoding, single-player audio, seeking, and a stacked mobile layout. Diagnostic evidence remains in the full trial review and this owning document.

The follow-up implementation adds finite direct-pose agreement, lazy neighbour crops and identity/generation guards around scene clear. The hosted configuration now uses 4500ms source delay and 1000ms render headroom, preserving the earlier effective first-provider-audio budget of 3260ms. `stable-v4-gemini-de` completed with 100% replacement after activation (773/773 frames), median render 15.597ms and p95 30.438ms. Earlier `stable-v1/v3` German trials with less visual headroom exposed deadline misses and were not selected. They remain available for comparison. The experimental `stable-v2-gemini-de` failed calibration and is not a quality pass; its diagnostic source-clock experiment was reverted before the current configuration.

## Speech fitting checks and additional Palabra recordings

202 Python checks pass on the shared host (one GPU check remains opt-in). The pitch-preserving converter tests cover 1.25×, 1.5× and 2× speech rates, approximately inverse duration and unchanged tone pitch rather than resampling-induced pitch multiplication. Source-slot tests cover empty-final flushing, shallow on-time starts, no false pressure from a rolling source fence, fixed next starts and identical PCM ledger readers. These synthetic checks do not establish natural speech quality.

`extra-warm-v2-palabra-fr` and `extra-warm-v2-palabra-de` completed native Agora trials using a ten-second silent lead excluded from the content window. Generated coverage after calibration was 95.51% and 99.78% respectively. These are additional review recordings, not replacements for the existing clean selected comparison; tracking/render fallback can still occur. Initial cold-tracker timeouts in earlier extra trials were retained as failures, not passed translation tests.

The first optional-fit tests reached 1.6× and then 2×, but were not promoted: the 1.6× take exposed video timestamp rebasing under load, and the first 2× recordings exceeded the calibrated received-audio end despite correct published PCM EOF. Current follow-up repairs invalid metadata without rebasing the source, shortens only already received near-zero quiet, and reserves bounded ending headroom. Gemini’s optional 5500ms buffer gives late provider material another second while retaining fixed start alignment. Results must be reviewed before selection.


## Gemini catch-up experiment, December 20

[Before/after listening page](https://sa-dev.agora.io/live-dub/review/ben2-gemini-catchup-20261220/) keeps baseline French/German beside experimental takes. [Palabra French/German](https://sa-dev.agora.io/live-dub/review/ben2-palabra-selected-20261220/) includes English and the preferred Spanish. These pages retain the large title/video-only 2×2 layout, passive loading and previous recordings.

The `rate25-voice-v5` native trials use 5500ms Gemini delay, maximum local rate 2.5×, Charon preset and English source hint. Their source content is 20.867 seconds after ten seconds of silent warm-up. Changes include buffer, voice and hints, so this is not a controlled test of speed alone.

| Measurement | French | German |
| --- | --- | --- |
| Maximum observed applied rate | 2.50× | 2.45× |
| Admitted source utterances | 7/7 | 6/7 |
| Generated replacement after activation | 72.61% | 68.94% |
| Flat cover frames in complete viewing copy | 241/625 | 283/626 |
| Received energetic audio beyond delayed source end | 0ms | 0ms |

French utterance peak rates were 1.69, 2.50, 2.50, 2.20, 2.47, 2.44 and 1.75×. German's six nonempty utterances peaked at 1.85, 1.71, 2.45, 2.21, 2.27 and 1.72×. Its last short source utterance received no audio, so no local speed can recover it. Last energetic deliveries for nonempty utterances were before their ending commitment deadlines; this does not establish that every word survived fitting/cuts. Warm-pool API errors were recorded (French one, German two), without proving they caused the missing final audio. Fitter CPU totaled approximately 1.01s/0.86s respectively across the full trial, within the shared two-core limit.

The source-clock regression fixes remove metadata corrections in these two trials, but substantial render deadlines still fail. Neither experimental take replaces the cleaner selected clips or the preserved narrated walkthrough v1. A 2.5× ceiling is an observed experiment, not a guarantee of complete natural live translation. Hard slot boundaries still drop excess/late speech. Independent listening/STT has not been completed: the available video tool did not expose audio to this session and the configured Gemini key rejected the separate transcription request. Provider captions are not independent verification.

The additional Palabra viewing copies contain 45 French and two German flat cover frames despite higher post-activation replacement counts; these are review outputs, not a universal flicker fix. Older failed/cold-start trials and the earlier 2× Gemini comparison remain preserved privately.
