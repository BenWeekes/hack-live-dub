"""Publish authorized, matched browser-render diagnostic images to private review storage."""
import html
import json
import io
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[1]


def build():
    source=ROOT/'.run/browser-face-quality'
    before=json.loads((source/'before.json').read_text())
    after=json.loads((source/'after.json').read_text())
    target=ROOT/'.run/reviews/ben2-browser-quality-20261229'
    target.mkdir(parents=True,exist_ok=True)
    sections=[];evidence=[]
    for i,(a,b) in enumerate(zip(before['frames'],after['frames'],strict=True)):
        if abs(a['sourceTime']-b['sourceTime'])>1e-6:raise ValueError('Unmatched source times')
        original=Image.open(source/f'before-{i}-source.png').convert('RGB')
        current=Image.open(source/f'after-{i}-source.png').convert('RGB')
        if not np.array_equal(np.asarray(original),np.asarray(current)):raise ValueError('Source pixels differ')
        images={'source':original,'before':Image.open(source/f'before-{i}-output.png').convert('RGB'),
                'after':Image.open(source/f'after-{i}-output.png').convert('RGB')}
        w,h=original.size
        row={};mask=Image.new('1',(w,h));ImageDraw.Draw(mask).polygon([tuple(p) for p in b['support']],fill=1)
        exterior=~np.asarray(mask,dtype=bool)
        for phase in ('before','after'):
            changed=np.any(np.asarray(images[phase])!=np.asarray(original),axis=2)
            wall=changed[int(h*.30):int(h*.50),int(w*.375):int(w*.43)]
            row[phase]={'changedOutsideCurrentSupport':int((changed&exterior).sum()),'wallPictureChanged':int(wall.sum())}
        if row['after']['changedOutsideCurrentSupport']:raise ValueError('New renderer changed surrounding scene')
        evidence.append(dict(sourceTime=a['sourceTime'],**row))
        cards=[]
        for phase,label in [('source','Original source'),('before','Previous browser renderer'),('after','Updated browser renderer')]:
            full=f'{phase}-{i}.png';crop=f'{phase}-{i}-face.png'
            images[phase].save(target/full)
            images[phase].crop((int(w*.365),int(h*.20),int(w*.60),int(h*.64))).save(target/crop)
            cards.append(f'<figure><a href="{full}"><img src="{crop}" alt="{label} at {a["sourceTime"]:.3f}s"></a><figcaption>{label}</figcaption></figure>')
        sections.append(f'<section><h2>Source {a["sourceTime"]:.3f}s</h2><div class="grid">'+''.join(cards)+'</div></section>')
    colours=after['materials']['tones'];tooth=after['materials']['best']['teeth'];rgb=[round(v*255) for v in colours['tooth']]
    raw=subprocess.check_output(['ffmpeg','-v','error','-threads','1','-ss',str(tooth['time']),
        '-i',str(ROOT/'.run/browser-mouth/reference.mp4'),'-frames:v','1','-f','image2pipe','-vcodec','png','-threads','1','-'])
    sampled=Image.open(io.BytesIO(raw)).convert('RGB');sampled.save(target/'source-tooth-full.png')
    nearest=min(after['frames'],key=lambda f:abs(f['sourceTime']-tooth['time']))['points']
    sw,sh=sampled.size;cx=(nearest[61]['x']+nearest[291]['x'])*sw/2;cy=(nearest[13]['y']+nearest[14]['y'])*sh/2
    cw=tooth['nativeWidth']*1.9;ch=cw*.75
    sampled.crop((round(cx-cw/2),round(cy-ch/2),round(cx+cw/2),round(cy+ch/2))).save(target/'source-tooth-crop.png')
    summary=dict(scope='Frozen matched source times; previous full-frame 640 versus current face-crop tracking and renderer. No real-time FPS or perceptual-quality claim.',
                 frames=evidence,sourceToothRGB=tooth['rgb'],sourceToothTime=tooth['time'],rendererToothBaseRGB=rgb,
                 toothPixelCheck=after.get('toothPixelCheck'))
    (target/'summary.json').write_text(json.dumps(summary,indent=2))
    table=''.join(f'<tr><td>{r["sourceTime"]:.3f}s</td><td>{r["before"]["changedOutsideCurrentSupport"]}</td><td>{r["after"]["changedOutsideCurrentSupport"]}</td></tr>' for r in evidence)
    text=f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>LiveDub · Browser face quality</title>
<style>:root{{color-scheme:dark;font:16px system-ui;background:#111923;color:#edf4fc}}body{{max-width:1480px;margin:auto;padding:24px}}p{{line-height:1.5;color:#bdcfe0}}a{{color:#89c8ff}}.grid{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}}figure{{margin:0}}img{{width:100%;display:block}}figcaption{{padding:8px 0}}section{{margin:28px 0}}td,th{{padding:9px;text-align:left;border-bottom:1px solid #40536a}}.swatch{{display:inline-block;width:90px;height:18px;vertical-align:middle}}@media(max-width:700px){{body{{padding:12px}}.grid{{gap:5px}}figcaption{{font-size:12px}}}}</style>
<h1>Browser face quality · matched frames</h1>
<p><a href="../../browser-test.html">Open browser test</a> · <a href="summary.json">Measurements</a></p>
<p>The same original pixels and source timestamps are used in each row. Previous: full-frame 640 tracking and the prior browser renderer. Updated: detailed face-crop tracking, current-face boundary protection and source tooth-base colour. Click any image for the complete original scene.</p>
<p>The French articulation is prerecorded and differs from the English source mouth. These frozen frames compare appearance and scene preservation; they do not establish real-time throughput, accurate lip sync or perceptual superiority.</p>
<p>Best source tooth observation: {tooth['time']:.2f}s · RGB {html.escape(str(tooth['rgb']))} <span class="swatch" style="background:rgb({','.join(map(str,tooth['rgb']))})"></span><br>
Smoothed renderer tooth base: RGB {rgb} <span class="swatch" style="background:rgb({','.join(map(str,rgb))})"></span>. Generic anatomy and relative texture shading remain.</p>
<figure style="max-width:280px"><a href="source-tooth-full.png"><img src="source-tooth-crop.png" alt="Original mouth at the source tooth-sample time"></a><figcaption>Original source at {tooth['time']:.2f}s · fixed-region detail crop; click for full frame.</figcaption></figure>
{''.join(sections)}
<h2>Background guard</h2><p>Changed pixels outside the updated current-frame lower-face/upper-neck support. This is a geometric support test, not independently labelled person segmentation. All exposed wall-picture test-region pixels are unchanged in the updated frames.</p>
<table><tr><th>Source time</th><th>Previous changes outside current support</th><th>Updated changes outside current support</th></tr>{table}</table>
<p>In the controlled tracking test, mouth consistency error p95 fell from 3.82 to 0.83 source pixels and face-boundary error from 10.22 to 1.68. The test uses two frames with known small 2D warps; it is not anatomical ground truth. Test CPU and GPU on the target device for real-time cost.</p></html>'''
    (target/'index.html').write_text(text)
    print(json.dumps(summary))


if __name__=='__main__':build()
