"""Export decoded-frame comparisons, ranked by visible change rather than quality.

Run inside mouth-live.slice. Outputs stay in authenticated ignored review storage.
The PNGs preserve decoded MP4 pixels; encoder differences are not renderer error.
"""
import argparse
import html
import json
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def build(root):
    if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():
        raise SystemExit('Run inside mouth-live.slice')
    root = root.resolve()
    if ROOT / '.run/reviews' not in root.parents:
        raise SystemExit('Use ignored review storage')
    cv2.setNumThreads(1)
    reports = {v: json.loads((root / (v + '.json')).read_text())
               for v in ('baseline', 'interior', 'progressive')}
    sections, evidence = [], {}
    for variant, heading in [('interior', 'Mouth-interior lighting'),
                             ('progressive', 'Progressive exterior material')]:
        base, candidate = reports['baseline'], reports[variant]
        for key in ('source_video_sha256', 'source_observations_sha256', 'body_pcm_sha256'):
            if base[key] != candidate[key]:
                raise ValueError('Replay inputs differ')
        for a, b in zip(base['rows'], candidate['rows'], strict=True):
            for key in ('source_frame', 'mouth_replaced', 'rigid_transform', 'pose_weights'):
                if a.get(key) != b.get(key):
                    raise ValueError('Comparison pose/registration differs')
        n = len(base['rows']) // base['cycles']
        start = 0 if variant == 'interior' else n * (base['cycles'] - 1)
        caps = [cv2.VideoCapture(str(root / (v + '-full.mp4')))
                for v in ('baseline', variant)]
        scored = []
        try:
            for cap in caps:
                cap.set(cv2.CAP_PROP_POS_FRAMES, start)
            for offset in range(n):
                decoded = [cap.read() for cap in caps]
                if not all(ok for ok, _ in decoded):
                    raise ValueError('Incomplete paired video')
                if not base['rows'][start + offset]['mouth_replaced']:
                    continue
                before, after = [image for _, image in decoded]
                delta = np.abs(before.astype('f4') - after.astype('f4')).mean(axis=2)
                # Fixed source-space regions; rank change, never preference.
                region = delta[163:187, 303:345] if variant == 'interior' else delta[145:204, 288:360].copy()
                if variant == 'progressive':
                    region[18:42, 15:57] = np.nan  # exclude moving mouth core
                score = float(np.nanmean(region))
                background = float(delta[230:340, 30:210].mean())
                scored.append((score, offset, background))
            chosen = []
            for row in sorted(scored, reverse=True):
                if all(abs(row[1] - other[1]) >= 75 for other in chosen):
                    chosen.append(row)
                if len(chosen) == 3:
                    break
            records, cards = [], []
            for rank, (score, offset, background) in enumerate(chosen, 1):
                frame = start + offset
                stem = f'{variant}-frame-{rank}'
                for label, cap in zip(('before', 'candidate'), caps):
                    cap.set(cv2.CAP_PROP_POS_FRAMES, frame)
                    ok, image = cap.read()
                    if not ok:
                        raise ValueError('Selected frame cannot be decoded')
                    cv2.imwrite(str(root / f'{stem}-{label}-full.png'), image)
                    crop = image[143:206, 268:380]
                    cv2.imwrite(str(root / f'{stem}-{label}.png'), crop)
                record = dict(frame=frame, source_frame=offset,
                              source_seconds=offset / 30, replay_seconds=frame / 30,
                              mean_region_abs_change_srgb=score,
                              mean_background_abs_change_srgb=background)
                records.append(record)
                ident = f'{variant}-{rank}'
                cards.append(f'''<article><h3>Frame {offset} · source {offset/30:.3f}s · replay {frame/30:.3f}s</h3>
<div class="pair"><figure><figcaption>Before</figcaption><img src="{stem}-before.png" alt="Before, enlarged lower face"></figure><figure><figcaption>Candidate</figcaption><img src="{stem}-candidate.png" alt="Candidate, identical pose"></figure></div>
<details><summary>Toggle at the same position</summary><div class="toggle">
<input type="radio" name="{ident}" id="{ident}-b" checked><label for="{ident}-b">Before</label>
<input type="radio" name="{ident}" id="{ident}-a"><label for="{ident}-a">Candidate</label>
<div class="stack"><img class="before" src="{stem}-before.png" alt="Before"><img class="after" src="{stem}-candidate.png" alt="Candidate"></div></div></details>
<p>Mean absolute decoded-pixel change: {score:.2f}/255 in the selected region; background {background:.2f}/255. Change is not a quality score.</p>
<details><summary>Full-frame context at native resolution</summary><div class="pair"><img src="{stem}-before-full.png" alt="Full frame before"><img src="{stem}-candidate-full.png" alt="Full frame candidate"></div></details></article>''')
            evidence[variant] = records
            sections.append(f'<section><h2>{html.escape(heading)}</h2>' + ''.join(cards) + '</section>')
        finally:
            for cap in caps:
                cap.release()
    (root / 'frame-comparison.json').write_text(json.dumps(evidence, indent=2) + '\n')
    page = '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>LiveDub · matched frames</title>
<style>*{box-sizing:border-box}body{margin:24px auto;max-width:1300px;padding:0 18px;background:#0b1119;color:#edf5ff;font:17px/1.5 system-ui}a,summary{color:#c8fa64}h1{font-size:30px}p{color:#b7c8db}article{margin:24px 0 40px;padding:16px;border:1px solid #405168;border-radius:12px}.pair{display:grid;grid-template-columns:1fr 1fr;gap:12px}figure{margin:0}figcaption{margin-bottom:8px}img{display:block;width:100%;height:auto}.pair figure img,.stack img{image-rendering:auto}details{margin-top:14px}summary{cursor:pointer}.toggle{margin:16px auto;max-width:672px}.toggle label{display:inline-block;padding:8px 20px;cursor:pointer}.toggle input:checked+label{background:#375719;border-radius:8px}.stack{position:relative;margin-top:12px}.stack .after{position:absolute;inset:0;visibility:hidden}.toggle input[id$="-a"]:checked~.stack .after{visibility:visible}@media(max-width:600px){body{padding:0 10px}article{padding:10px}.pair{gap:6px}h3{font-size:17px}}</style>
<h1>Matched frames · what actually changed?</h1>
<p>These are the three most changed frames per experiment, separated by at least 2.5 seconds. They were selected by pixel change, not by evidence of improved realism. Toggle the same enlarged crop to avoid comparing different mouth poses.</p>
<p>The source mouth is only about 27 pixels wide. Enlarging it does not recover detail. Interior lighting makes a small material change; progressive learning receives the same quiet observation three times, so this is a weak test of learning throughout a natural call.</p>
<p>Geometry, applied mouth poses and source observations match. Images are lossless PNG exports from separately encoded MP4s; compression contributes to measured differences. No sharpening, generative enhancement or contrast boost is applied. A visible difference alone does not establish an improvement.</p>
<p><a href="./">Back to short videos</a> · <a href="frame-comparison.json">Frame selection and measurements</a></p>'''
    (root / 'frames.html').write_text(page + ''.join(sections) + '</html>')
    print(json.dumps(evidence, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    build(parser.parse_args().out)
