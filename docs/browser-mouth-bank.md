# Experimental browser real-mouth images

The browser test's **Appearance history → Rendered appearance** selector preserves
**Current mesh · colour matched** as the default. Optional modes select real mouth
images, blend neighbouring images, or additionally fit lip thickness and compensate
for changing lighting. Gaussian splats are parked. No server rendering is needed.

## Capture and lifetime

An image bank stores up to 24 aligned 192×128 source patches in the current tab.
Capture runs at most twice per source second and requires one sufficiently frontal
face, at least 48 native mouth pixels, an open mouth, useful local contrast and no
severe clipping. Samples cover opening and width bins; sharper observations can
replace weaker ones. A current lower-face silhouette clears background pixels.
This is a heuristic image-quality gate, not a complete occlusion or tongue detector.

**Collect real mouth images** is default-off. Enable it to collect while the default
renderer runs; selecting an image mode also enables it.
**Freeze bank for comparison** stops capture while keeping the bank usable. Entries
and source times appear in a local thumbnail history; currently used donors are highlighted
with their blend weights. Loops/language changes retain
the bank; repeated admitted clip timestamps do not add evidence. Explicit Start or
Clear discards it, and Stop releases the active bank and GPU resources. Already displayed
thumbnail copies remain local until the next Start/Clear. Reports contain
only bounded descriptors and counts; no source photos, pixel arrays or landmarks.

## Motion, warp and fallback

The translated rig determines the target inner/outer lip contours. Independently
bound upper and lower lip displacements prevent the two contours collapsing onto
the same nearest neutral vertex. Source articulation does not directly drive these
contours; the existing learned opening-range control remains available. The neutral
identity map converts geometry into personalized space.

Only earlier observations with sufficiently similar opening, width and frontal pose
are eligible. Nearest mode selects one; blend mode combines up to three with
quality/distance weights and a source-timed 150ms fade. A fixed contour/ring topology
warps the real lip/interior images into a premultiplied canonical layer. Tiny reversed
corner triangles are omitted, never drawn; a warp with more than 2.5% invalid target
area is refused. The underlying mesh remains behind missing or unsupported regions.
Current-frame support continues to protect the surrounding original scene.

The final mode adjusts visible upper/lower lip thickness using median captured
proportions, with bounded displacement. Same-frame cheek observations slowly adjust
linear RGB gain within 0.85–1.15, relative to each donor patch and the neutral atlas.
This compensates simple colour/illumination drift, not directional lighting or anatomy.
Teeth, gums and cavity appearance come from photographed states; they are not a new
3D tooth/tongue reconstruction or guaranteed phoneme match. Blending may soften or
ghost dentition. Do not promote candidates without perceptual review.

## Controlled comparison

`check_browser_mouth_bank.cjs` is explicit and opt-in under `mouth-live.slice`.
It calibrates on the authorized Ben clip, learns only through source 11s, freezes,
and evaluates later source frames with identical French cached articulation/audio,
opening gain, source images and tracking. The quick path checks actual GPU image
composition, unchanged pixels outside source support, frozen learning, Clear and
GPU validation errors. Software execution is not Mac throughput evidence.

Use `LIVE_DUB_BANK_CLIPS=1` for the bounded 120-frame 12–16s export, then run
`scripts/build_browser_mouth_bank_review.py` under the same slice. It creates a
separate authenticated [comparison page](https://sa-dev.agora.io/live-dub/review/ben2-real-mouth-20261229/)
with four synchronized four-second full-scene clips and matched enlarged mouth details.
The Ben fixture learned nine mouth images; all three candidates changed actual GPU
pixels in all 120 held-out frames, with zero changes in the tested protected exterior
and wall-picture regions before video encoding. This validates image plumbing and
scene preservation, not superior naturalness. Subsequent boundary/interior fixes have
a [separate matched review](https://sa-dev.agora.io/live-dub/review/ben2-browser-boundary-20261230/);
the earlier four-way recordings remain unchanged. The source mouth is only about 65–80 native
pixels wide in this fixture; blending cannot recover missing detail. Earlier reviews and accepted recordings
are preserved. Count image-overlay frames separately from underlying mesh frames;
received/rendered FPS cannot establish continuous replacement or visual improvement.

The [browser mouth owner](browser-mouth-composite.md) describes the baseline rig,
materials and opening controls. Live cloud output still needs connection to local
A2C and synchronized browser scheduling; this experiment uses reference replay.
