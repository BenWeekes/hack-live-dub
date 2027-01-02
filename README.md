# Live Dub · 13LiveDub

An RTE+ hackathon prototype by **Ben Weekes and Yi Zu**: translate a live Agora speaker while a generated lower face follows the translated audio.

[Live demo](https://sa-dev.agora.io/live-dub/) · [HTML pitch](https://sa-dev.agora.io/live-dub/pitch.html) · [Submission package](submission/README.md) · [Recording guide](submission/recording-guide.md) · [Demo script](submission/demo-script.md) · [Selected clips + original English](https://sa-dev.agora.io/live-dub/review/ben2-palabra-selected-20261220/) · [Concise walkthrough](https://sa-dev.agora.io/live-dub/review/ben2-presentation-20261220/) · [All language comparisons](https://sa-dev.agora.io/live-dub/review/ben2-20261219/) · [Independent recording checks](https://sa-dev.agora.io/live-dub/review/ben2-quality-20261220/)

The hosted demo and pitch use the existing sa-dev site login. The supplied [Yi demo recording](submission/yi-demo.mp4) shows language switching before the latest face-coverage and continuity changes. Overseas participants can submit a prerecorded demo and take Q&A remotely under the [event rules](https://hackday.agoralab.co/#rules).

## Try the demo

1. Choose your camera/microphone, an existing Agora publisher, or **Ben reference clip · server generation**, a translation provider, and a target language. Opening the page starts no media.
2. Press **Start dubbing**. Face forward, keep your chin and upper neck visible, and close your mouth naturally while eight accepted observations establish the reference.
3. Compare the live, silent original with the dubbed output. Use the small fullscreen button at the bottom-right of the dubbed pane for a closer view. Generated skin covers the lower face from cheek to cheek and down to the chin, with mouth motion driven by translated audio. Head pose and the upper face remain live. An optional internal face-processing region retains the complete displayed camera area.
4. The hosted Palabra Delta2 mode offers French, Spanish and German; Gemini 4 Live Translate offers the broader language choices. With Palabra, choose another language during a pause. The new connection is prepared during the source phrase and handover uses a source pause; earlier translated audio keeps its original slot. Gemini keeps its starting language.
5. Use **Clear scene** when changing speaker or camera setup. Translation continues while a new reference is collected. Motion and tracking loss do not clear calibration automatically. **Reset** stops the whole session and clears the previews.

The dubbed source video follows a fixed source clock (**4.5 seconds by default**, with optional longer buffers per provider) at up to 30fps. Each source utterance (speech separated by a 300ms pause) owns a fixed audio slot. Unready utterances are dropped and unfinished translated tails are cut; later speech never waits behind a queue. Both providers use isolated, prewarmed utterance connections. By default current source video continues during tracking/render failure: a missing, invalid or stale overlay leaves the exact original frame visible. The live recovery selector can instead hold the last face overlay or freeze the last complete output frame; translated audio continues. Held position/mouth poses may drift or look paused and are counted separately from fresh animation. Sessions last at most three minutes including startup. This prioritizes live timing over retaining every translated word.

The submission focuses on improving animation continuity and visual consistency toward a customer pilot: suppressing source cheek/chin articulation, keeping silent output closed, and improving mouth shading. Launch gates include moving-face robustness, changing light, occlusion, broader speaker testing and independently assessed translation and lip sync.

This is an experimental, mostly frontal, single-face prototype. Broader coverage suppresses source muscle changes inside the generated lower-face region while a valid overlay is present; original mouth motion is visible when the overlay is unavailable. Boundary blending, large poses, occlusion, identity matching and perceptual lip sync still need broader evaluation. Received FPS includes original-only frames and does not establish continuous generated articulation. See [validation and limitations](docs/validation.md).

The [server reference test](https://sa-dev.agora.io/live-dub/?source=reference) publishes
the supplied clip through Agora and generates a new dub on the server. It uses a
three-second server calibration lead and an eight-second buffer. The local original
starts immediately and loops; Palabra can change target live. The server appearance
lab keeps a fixed baseline, collects open/closed source photos and offers opt-in
interior colour, exterior skin and guarded photo-mouth experiments. History separates
captured evidence from applied material/donors. It does not play a saved dub.
[Source, preparation and timing](docs/server-reference.md).

## Run locally

Linux x86-64, Python 3.12, Go 1.21+, and EGL/OpenGL 3.3 are required; a GPU is recommended. **A separately supplied Trulience A2C model is required.** The repository includes inference/rendering code and authorized reference assets, but no A2C weights or training data.

```bash
uv sync --frozen
cp .env.example .env
# Privately configure Agora, a translation provider and external A2C_MODEL_PATH.
bash scripts/prepare_sdk.sh
bash scripts/build_transport.sh
uv run python scripts/fetch_landmarks.py
uv run live-dub --deferred-calibration --adaptive-mouth-mask
```

Open **http://localhost:8878/**. On a healthy GPU host add `--landmark-delegate gpu --gpu-colour`. Camera access requires localhost or HTTPS. The model runs locally; there is no bundled model download or remote A2C service. [Setup](docs/setup.md) covers the model contract, credentials and native dependencies; [deployment](deploy/README.md) covers HTTPS and authentication.

## How it works

Camera or a selected Agora publisher supplies source media. Palabra or Google Gemini Live Translate produces translated speech. The publisher and A2C inference read the same committed translated PCM samples; the model drives the generated mouth, and a calibrated GPU composite replaces the lower face. Dubbed audio/video are published to a separate Agora channel. [Architecture](docs/design.md) and [channel/token details](docs/channels.md) describe routing, timing and existing publishers.

Provider credentials stay on the server. The shared demo admits one session and refuses new media work under resource pressure while keeping the controller available. See [operations](docs/operations.md).

## Development and provenance

Read [AGENTS.md](AGENTS.md), the [repo card](docs/ai/L0_repo_card.md) and its eight L1 summaries before changes. Run the Python checks, native build/checks when applicable, and export audit:

```bash
uv run python -m unittest discover -s tests -q
bash scripts/build_transport.sh
uv run python scripts/audit_export.py
```

This entry builds on an authorized existing facial-animation foundation and incorporates Yi's switching demonstration. Ben confirms Hack Day added live audio translation, tested Palabra Delta2 and Gemini 4 Live, and improved mesh appearance. Other event work includes source-timed speech fitting, chin-seam repair, recovery choices, received-output checks, studio controls and presentation materials. [Submission notes](submission/README.md) cover the prerecorded demo, HTML pitch export and remaining organizer delivery details. Original commit dates and component provenance are retained.

Project source uses the [MIT license](LICENSE), subject to [component exclusions and credits](NOTICE.md). Reference rendering assets and the supplied recording have separate permissions. A2C weights remain proprietary and external; commercial use requires an appropriate agreement with Trulience. See [included/excluded material](docs/scope.md).

## Next experiments

Current R&D starts from the server renderer in the [reference lab](https://sa-dev.agora.io/live-dub/?source=reference),
with fixed baseline, opt-in progressive exterior skin and actual material history.
Browser rendering experiments below are preserved for comparison and currently parked.

The [browser pipeline test](https://sa-dev.agora.io/live-dub/browser-test.html) runs
local video decoding, face tracking, neutral capture and a WebGPU video pass, with an
optional local audio/A2C model benchmark. Press Start, then copy the device report.
Its **Render personalized mouth** mode now fits a neutral identity and renders the
mouth mesh locally over the full source picture. The Ben reference loops the original
1080p picture with switchable French, Spanish, German and original English reference
audio/articulation; camera/Agora currently use a neutral
pose. The separate **Direct browser translation** trial uses single-use provider session
tokens to stream the English audio directly to Palabra or Gemini. Master keys remain
private. Provider output is not connected to browser mouth scheduling or local A2C yet.
[Token design and limits](docs/browser-provider-tokens.md).
The **Appearance history** tab shows growing lip/interior source-colour evidence and
bounded experimental mouth-material adaptation; anatomical teeth/tongue reconstruction
is not implemented. It also records separate exterior candidates; applying those to
the mesh is default-off and visible benefit remains unproven. See
[mouth scope and reproduction](docs/browser-mouth-composite.md) and
[stage measurements](docs/browser-pipeline-test.md).

Browser tracking defaults to a detailed face crop with full-frame 640/960/1280 choices
and CPU/GPU delegates for comparison. The current face boundary protects the surrounding
scene from compositing/jaw warps. Accepted tooth observations now set the rendered tooth
base colour; the history distinguishes source samples from the selected renderer target.
[Tracking evidence and limits](docs/browser-tracking.md).

Appearance history also offers **Colour reference**, **Colour match**, **Texture contrast**
and **Mouth opening** controls. The default interior palette follows the best source
swatches, with bounded texture detail. Automatic opening range fitting preserves the
translated articulation timing; the live trim adjusts its amplitude. Generic tooth
geometry remains. [Material and opening scope](docs/browser-mouth-composite.md).

The appearance selector additionally offers experimental **real mouth images**,
**blended images**, and **fitted lips and lighting**, with a bounded local thumbnail
bank and Freeze control. The current mesh stays the default; photographed teeth and
interiors are warped, not anatomically reconstructed. [Experiment and comparison](docs/browser-mouth-bank.md).

The [reviewed next-phase plan](docs/next-phase-plan.md) separates browser execution,
progressive appearance and placement diagnostics. The [progress gallery](https://sa-dev.agora.io/live-dub/review/ben2-progress-20261226/)
preserves earlier component recordings. Sustained client performance, native appearance
parity, complete browser audio/RTC integration and perceptual improvement remain gates.

The product target is standalone LiveDub with a live Agora subscription and fully client-rendered mouth, adapting only needed Trulience components. Test tracking, rig/texture calibration and A2C locally first; server assistance requires a measured browser/device limitation. [Browser-first scope and boundaries](docs/browser-render-replay.md#product-integration-target).

A first [appearance comparison](https://sa-dev.agora.io/live-dub/review/ben2-appearance-20261226/) provides two matched ten-second local-renderer trials: interior lighting and bounded progressive exterior refinement. [Workflow and limits](docs/progressive-appearance.md) distinguish this default-off experiment from the live service.

The [single-video mask-history page](https://sa-dev.agora.io/live-dub/review/daniel-keyframes-20270102/watch.html)
and [paired appearance-keyframe review](https://sa-dev.agora.io/live-dub/review/daniel-keyframes-20270102/)
show source samples arriving over time, material previews and actual applied blend
weights. It tests view/light-conditioned exterior skin over the stable mesh, including
a clearly labelled scene-dimming case. Identity geometry and mouth/interior stay
fixed. [Scope and controls](docs/appearance-keyframes.md).

The [head-turn comparison](https://sa-dev.agora.io/live-dub/review/daniel-motion-fix-20261231/)
examines the 6–8s placement jumps with quiet closed-mouth calibration, a current-face
boundary and bounded captured-colour extension at skin edges. Its revised side uses
mesh only; per-frame labels expose original-only fallbacks. It is a separate offline
study, with the previous photo experiments and live defaults preserved.

The [close-up comparison gallery](https://sa-dev.agora.io/live-dub/review/daniel-appearance-20261230/)
compares the usual server mesh with twelve appearance experiments using identical
French audio and source timing. It includes paired full-face/mouth-detail videos,
matched stills and earlier source photos. These are offline quality experiments;
photo modes retain mesh fallback and progressive skin has no proven gain in this fixture.

The [server mouth lab](docs/server-mouth-lab.md) exposes open/closed source capture,
interior colour matching, protected skin refinement and opt-in photo-mouth experiments
on the studio page. Freeze evidence for live A/Bs; Baseline preserves the established
renderer. Source history, applied donors and perceptual quality are reported separately.
Browser experimentation is currently parked while server appearance work proceeds.
[Matched server full-frame/mouth-detail comparisons](https://sa-dev.agora.io/live-dub/review/ben2-server-appearance-20261230/)
keep the accepted recordings separate and retain the same French soundtrack.
