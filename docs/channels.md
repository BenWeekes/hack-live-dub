# Agora channel routing and controls

Input and output are separate RTC connections. The input observer subscribes only to
the selected publisher; translated output goes into a new randomly named channel so
it cannot be selected as its own input.

## Publishing from the page

Choose **Publish my camera and microphone**. A blank input channel creates a new one in
the server's configured Agora app. The default publisher UID is1001; the browser uses
that same UID. Backend observer UID defaults to1003 and must be different. The page
normalizes camera video to640×360/30fps before publication. Its local preview is muted.
Echo cancellation/noise suppression are requested for the microphone; actual AEC is
shown when available. Use headphones if speaker output is picked up by the microphone.

## Existing publishers

Choose **Existing Agora publisher**, enter its app ID/channel/source UID, and select the
appropriate numeric or string-account UID type. Numeric UIDs are1–4294967295; string
accounts are nonempty UTF-8 strings up to128bytes. Browser viewer UID defaults to1004,
backend observer to1003. Both must differ from the publisher and one another. Change
these if another participant already uses them. One publisher/face is selected per session.

If the input app is the server's configured app, the server can generate the required
join tokens using its configured certificate. Viewers/observers receive subscriber-only tokens;
the camera publisher receives publishing privileges. Otherwise provide two valid tokens: one
for the browser viewer UID and one for the backend observer UID, each bound to the
input app/channel and selected UID type. Never enter an app certificate into the page.
For a certificate-disabled project, tokens can be blank. External token expiry must
cover the session; token renewal is not implemented. The target channel must be one you
are authorized to access.

Existing-channel mode never calls getUserMedia and never plays the source audio. The
browser subscribes to the selected publisher's video for the silent left view; the native
observer separately subscribes to that publisher's audio/video for translation. Received
even-sized I420 video up to4096×4096 is normalized to640×360, preserving aspect with black
borders and applying0/90/180/270-degree rotation. Excess callback rate is capped near30fps
before normalization. The output does not preserve the original stream resolution.
Native subscription supports numeric UIDs and Agora string accounts. Encrypted source
channels requiring additional media-encryption keys are not currently supported.

## Translated output

The left preview is live and silent, with no added app delay. The dubbed video on the
right uses a fixed 4.5s source clock. Admitted translated utterances start on that clock; unavailable starts and excess tails are discarded instead of accumulating delay.

The server publishes the generated stream as UID1002 into `live-dub-output-<random id>`
in its configured app. The output viewer joins as1004 with its own token. These numbers
are independent of input UIDs because the channels are distinct. The page displays the
output app/channel/publisher UID; other authorized clients can subscribe using their own
token. Final translated PCM16 feeds the mouth model and SDK publisher from the same
immutable sample ledger. Opus/H.264 change received bytes; hashes verify SDK input only.

## Status and mute

Warm-up collects eight natural closed-mouth observations. Until replacement is ready, the current delayed original frame remains visible. **Generated mouth active** identifies a generated frame; silent committed PCM settles its pose to neutral.

By default tracking/coverage failure or a missed render publishes the CURRENT original frame unchanged, with no generated overlay and no synthetic cover. The live recovery selector can instead hold the last valid face patch or freeze the last valid complete output; position and mouth pose are held while audio continues. Neither held mode counts as a new generated replacement. Original mouth motion can be visible. Clear scene explicitly discards calibration and old queued generated frames, then collects a new reference. Motion and tracking loss never clear calibration automatically. Original-only frames are degraded output, not successful articulation.

Initial acquisition requires a 30px mouth width; an already calibrated identity remains accepted down to 24px, with pose/registration/opacity checks unchanged. This hysteresis avoids repeated rejection around the acquisition boundary. Speech activity is measured from committed translated PCM, independent of the microphone. After the output becomes quiet, the last pose settles to zero over 100ms rather than following idle model fluctuations. A short activity tail preserves word endings.

Generated share, `source_passthrough_frames` and fixed-slot drop counters distinguish delivered video from generated articulation and complete speech. Source SDK frames are published once each at their own timestamps plus the fixed session delay; they are not resampled onto another FPS grid.

**Mute microphone** disables camera audio capture/publication and gates translator input.
In existing-channel mode **Mute translation input** gates only the server input; it does
not mute the remote publisher for other users. Palabra receives paced synthetic silence
while muted so the provider does not close an idle stream. Already accepted translation
may finish. **Mute translated audio** changes local playback only; mouth generation and
RTC output continue. Camera mode does not perform physical-room echo validation.

Provider and channel settings are fixed during a session: Stop or Reset, change,
then Start. The target language is fixed as well, except as described under
[Switching the target language](#switching-the-target-language). Sessions end within three minutes including startup. Start again creates a
fresh session without a page reload; Reset also clears the previews/captions/counters.

## Switching the target language

A Palabra session started in a switchable target keeps the language selector live; the
source language is English. The options it leaves enabled come from the session's
`language_switch.switchable` list. Delta2 mode enables French, Spanish and German; standard mode retains the broader checked targets. Select another
language during a pause. The selector shows "switching…" while a new connection is
prepared and the current source phrase reaches a pause. Old utterances retain their
own provider streams and timed PCM slots; their playback does not block handover.
"Selected" means the new input target is ready; its first complete source phrase
still travels through the fixed output delay. Source speech skipped during warm-up
is counted. Source-pause detection is independent of reference-video loop boundaries.
Each source VAD utterance owns a connection; a 300ms pause or eight-second source
limit closes it. The camera, Agora session and calibrated mouth keep running.

Selecting the same language again does nothing, and selecting the active language cancels a
switch that is still waiting. If Palabra refuses or does not confirm the change, the selector
returns to the active language with the reason; select the language again to retry. French is
the page default; choose another language before Start to begin in it. Gemini sessions, and
any listed target that is not switchable, keep the selector fixed until Stop or Reset.

Provider sending runs separately from video ingest, with a32-packet source queue and bounded per-utterance send queues. On backlog, the oldest unsent source packet is dropped and counted in
`input_audio_drops`; this can interrupt translation and is not lossless source capture.

## Compact studio layout

The main toolbar keeps source, provider, target language, Start/Stop/Reset and microphone mute above the videos. Session status and language handoff stay visible. Expand Audio & Agora settings below the videos for playback controls and connection details; choosing an existing publisher opens those settings automatically. Session details contains counters and diagnostics. The event mark stays prominent in the header for recordings.


## Source muscle motion

The live composite uses a calibrated lower-face patch from left cheek to right cheek and down to the chin. Its opaque interior hides source cheek/chin changes as well as source lips; translated PCM controls the generated mouth and silence returns it to neutral. The upper face and head pose remain live. The contour feather and changed silhouettes can still expose differences, so mostly frontal pose and a stable, unobstructed camera view remain important. Use Clear scene for a new speaker/reference rather than expecting an automatic reset.

The bounded provider-stream report lists source-utterance target ownership and
scheduled output times. These are distinct from actual PCM slot admission. A live
French-to-Spanish reference check reached target readiness about five seconds after
selection; its admitted Spanish slot was scheduled at 27.01s, before the first output
loop ended at 33.60s. It received 874 frames with 100% fresh replacement after
calibration and no media error. This is one bounded timing check, not a latency SLA
or independent translation/lip-sync assessment.
