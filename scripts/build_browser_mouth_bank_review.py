"""Publish the opt-in real-mouth experiment under authenticated runtime reviews."""
import json
import subprocess
from pathlib import Path
from PIL import Image
import numpy as np

root = Path(__file__).resolve().parents[1]
source = root / '.run/browser-mouth-bank'
report = json.loads((source / 'report.json').read_text())
assert len(report['frames']) == 120, 'Run LIVE_DUB_BANK_CLIPS=1 first'
assert report['trainingEnd'] < report['heldOut'][0]
assert report['learned']['accepted'] == report['summary']['accepted']
assert all(e['time'] <= report['trainingEnd'] for e in report['learned']['entries'])
assert not report['gpuErrors']
target = root / '.run/reviews/ben2-real-mouth-20261229'
target.mkdir(parents=True, exist_ok=True)
modes = {'palette': 'Mesh control · earlier experiment', 'nearest': 'Real mouth images', 'blend': 'Blended images', 'personal': 'Blended + fitted lips and lighting'}
# Compare lossless GPU exports before lossy video encoding. The broad protected
# exterior is supplemented by the quick browser check's exact source silhouette.
pixel_checks = {}
pixel_series = {}
for mode in list(modes)[1:]:
    changed = []
    wall_changed = exterior_changed = 0
    for index in range(120):
        baseline = np.asarray(Image.open(source / 'palette' / f'{index:04d}.png').convert('RGB'))
        candidate = np.asarray(Image.open(source / mode / f'{index:04d}.png').convert('RGB'))
        delta = np.any(baseline != candidate, axis=2)
        changed.append(int(delta.sum()))
        protected = delta.copy()
        protected[180:510,480:820] = False
        exterior_changed += int(protected.sum())
        wall_changed += int(delta[216:360,480:550].sum())
    assert max(changed) > 50, f'{mode} did not change visible image pixels'
    assert exterior_changed == 0 and wall_changed == 0, f'{mode} changed the scene'
    pixel_series[mode] = changed
    pixel_checks[mode] = {'changedFrames':sum(n>0 for n in changed),'peakChangedPixels':max(changed),'outsideFaceBoxChanged':exterior_changed,'wallChanged':wall_changed}
report['pixelChecks'] = pixel_checks
selected_index = int(np.argmax(np.minimum.reduce(list(pixel_series.values()))))
selected_time = report['frames'][selected_index]['time']
report['detailFrame'] = {'index':selected_index,'sourceTime':selected_time,'selection':'Largest shared pixel change; not a quality score'}
for mode in modes:
    assert report['counts'][mode] > 0 or mode == 'palette'
    assert len(list((source / mode).glob('*.png'))) == 120
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', '30', '-i', str(source / mode / '%04d.png'), '-ss', '12', '-i', str(root / '.run/browser-mouth/audio-fr.m4a'), '-t', '4', '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'libx264', '-preset', 'fast', '-crf', '18', '-pix_fmt', 'yuv420p', '-threads', '2', '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', str(target / (mode + '.mp4'))], check=True)
    # Matching frame for both the initial poster and the visible close-up.
    index = selected_index
    image = Image.open(source / mode / f'{index:04d}.png').convert('RGB')
    image.save(target / (mode + '-poster.jpg'), quality=94)
    x, y = report['frames'][index]['mouthCenter']
    image.crop((round(x)-72, round(y)-56, round(x)+72, round(y)+56)).resize((432,336), Image.Resampling.LANCZOS).save(target / (mode + '-detail.jpg'), quality=96)

figures = ''.join(f'<figure id="{mode}"><figcaption>{title}</figcaption><video muted playsinline preload="metadata" poster="{mode}-poster.jpg" src="{mode}.mp4"></video><button data-fullscreen="{mode}" aria-label="Fullscreen {title}">⛶</button></figure>' for mode,title in modes.items())
details = ''.join(f'<figure><figcaption>{title}</figcaption><a href="{mode}-detail.jpg"><img src="{mode}-detail.jpg" alt="Matched mouth close-up: {title}"></a></figure>' for mode,title in modes.items())
counts = ' · '.join(f'{modes[m]}: {report["counts"][m]}/120 image-overlay frames' for m in list(modes)[1:])
(target / 'index.html').write_text('''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>LiveDub · Real mouth comparison</title><link rel="icon" href="data:,"><style>
:root{color-scheme:dark;font:16px system-ui;background:#101620;color:#edf3fa}body{max-width:1800px;margin:auto;padding:24px}h1{font-size:26px}p{color:#b9cadb;line-height:1.5}a{color:#91caff}button,input{font:inherit}button{background:#234f72;color:white;border:1px solid #526d86;border-radius:6px;padding:9px;cursor:pointer}.bar{display:flex;gap:14px;align-items:center;flex-wrap:wrap;background:#172332;padding:14px;border-radius:8px}.bar input[type=range]{flex:1;min-width:140px}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px;margin:20px 0}figure{position:relative;margin:0}figcaption{padding:8px 0;font-weight:600}video{width:100%;display:block;aspect-ratio:16/9;object-fit:contain;background:black}figure button{position:absolute;right:8px;bottom:8px;opacity:0}figure:hover button,figure:focus-within button{opacity:1}figure:fullscreen{background:black;display:grid;place-content:center}figure:fullscreen video{max-height:90vh}.details{max-width:1100px}.details img{width:100%;display:block}small{color:#9fb3c7}@media(max-width:700px){body{padding:12px}.grid{grid-template-columns:1fr}}
</style><h1>LiveDub · Real mouth comparison</h1>
<p>Same French audio, translated motion and full scene. The image bank learns from 0–11s, then freezes for this unseen 12–16s section. Gaussian splats are parked; all experimental visual work runs in the browser.</p>
<div class="bar"><button id="play">Play comparison</button><button id="step">Next frame</button><button id="detailFrame" data-time="DETAIL_TIME">Show detail frame</button><input id="seek" type="range" min="0" max="3.966667" step="0.033333" value="0" aria-label="Comparison position"><span id="clock">0.00 / 4.00 s</span><label><input id="audio" type="checkbox"> French audio</label></div>
<div class="grid">''' + figures + '''</div><h2>Matched mouth detail · source 14.77s</h2><p>Enlarged from the same 720p output frames. No extra detail is synthesized.</p><div class="grid details">''' + details + '''</div><p>Experimental candidates remain optional. The nearest version selects a real captured mouth state; blended versions combine up to three, with a short temporal fade. The final variant also adjusts lip thickness and follows bounded changes in cheek lighting. Unsupported shapes keep the mesh, and small invalid corner triangles are omitted. This is not a reconstruction of teeth or tongue.</p><p>''' + str(report['learned']['stored']) + ' learned mouth images. ' + counts + '''.</p><p><a href="../../browser-test.html#appearance">Try the live browser appearance controls</a> · <a href="../ben2-browser-mouth-style-20261229/">Previous colour/opening comparison</a></p><small>Four-second controlled render at 30fps; software render time is not device performance evidence. The current version and previous recordings are preserved. Naturalness, lip-sync and blending softness need visual review.</small><script src="../../review-mouth-bank.js"></script></html>''')
page = target / 'index.html'
page.write_text(page.read_text().replace('source 14.77s', f'source {selected_time:.2f}s').replace('DETAIL_TIME', str(selected_index / 30)))
# Only aggregate, non-image metadata goes into the public experiment report.
(target / 'measurements.json').write_text(json.dumps({k: report[k] for k in ['trainingEnd','heldOut','fps','resolution','counts','learned','summary','fixedOpening','sourceArticulationUsedAsDriver','pixelChecks','detailFrame']}, indent=2))
print(target)
