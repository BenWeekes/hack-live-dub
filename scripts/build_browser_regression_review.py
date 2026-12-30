"""Export matched GPU regression stills; preserve all earlier reviews."""
from pathlib import Path
import json
import numpy as np
from PIL import Image

root=Path(__file__).resolve().parents[1]
source=root/'.run/browser-regression'
r=json.loads((source/'report.json').read_text())
assert r['cachedReplay']['previousPixelsReproduced'] and not r['cachedReplay']['gpuErrors']
target=root/'.run/reviews/ben2-browser-boundary-20261230'
target.mkdir(parents=True,exist_ok=True)


def inside_polygon(shape,polygon):
    yy,xx=np.mgrid[:shape[0],:shape[1]]
    xx=xx+.5;yy=yy+.5
    inside=np.zeros(shape,dtype=bool)
    for a,b in zip(polygon,polygon[1:]+polygon[:1]):
        if a[1]==b[1]:continue
        inside^=((a[1]>yy)!=(b[1]>yy))&(xx<(b[0]-a[0])*(yy-a[1])/(b[1]-a[1])+a[0])
    return inside


sections=[];checks=[]
for index,row in enumerate(r['frames']):
    original=Image.open(source/f'previous-{index}-source.png').convert('RGB')
    before=Image.open(source/f'previous-{index}-output.png').convert('RGB')
    after=Image.open(source/f'corrected-{index}-output.png').convert('RGB')
    a,b,c=map(np.asarray,[original,before,after])
    support=inside_polygon(a.shape[:2],row['support'])
    generated=inside_polygon(a.shape[:2],row['generatedOutline'])
    before_delta=np.any(b!=a,axis=2);after_delta=np.any(c!=a,axis=2)
    entry=dict(time=row['time'],previousExperimentChangedPixels=row['pixelChecks']['priorChanged'],
        correctedChangedPixels=int(np.any(b!=c,axis=2).sum()),
        beforeOutsideMask=int((before_delta&~generated).sum()),
        correctedOutsideMask=int((after_delta&~generated).sum()),
        correctedOutsideSourceSupport=int((after_delta&~support).sum()))
    assert entry['previousExperimentChangedPixels']==0
    assert entry['correctedOutsideMask']==0 and entry['correctedOutsideSourceSupport']==0,entry
    checks.append(entry)
    points=row['points'];width=abs(points[61]['x']-points[291]['x'])*1280
    cx=(points[13]['x']+points[14]['x'])*640;cy=(points[13]['y']+points[14]['y'])*360
    crop=tuple(round(x) for x in (cx-2*width,cy-1.6*width,cx+2*width,cy+1.4*width))
    for name,image in [('source',original),('previous',before),('corrected',after)]:
        image.save(target/f'{name}-{index}.png')
        image.crop(crop).resize((480,360),Image.Resampling.LANCZOS).save(target/f'{name}-{index}-face.png')
    sections.append(f'''<section><h2>Source {row['time']:.2f}s</h2><div class="pair"><figure><figcaption>Previous browser · 9aae0fa</figcaption><a href="previous-{index}.png"><img src="previous-{index}-face.png" alt="Previous browser lower face at {row['time']:.2f} seconds"></a></figure><figure><figcaption>Boundary and interior corrections</figcaption><a href="corrected-{index}.png"><img src="corrected-{index}-face.png" alt="Corrected browser lower face at {row['time']:.2f} seconds"></a></figure></div><details><summary>Original English source · appearance reference, different speech pose</summary><a href="source-{index}.png"><img class="original" src="source-{index}-face.png" alt="Original source appearance"></a></details></section>''')

(target/'index.html').write_text('''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>LiveDub · Browser boundary comparison</title><link rel="icon" href="data:,"><style>
:root{color-scheme:dark;font:16px system-ui;background:#101620;color:#edf3fa}body{max-width:1500px;padding:24px;margin:auto}h1{font-size:27px}h2{font-size:20px;margin-top:30px}p{line-height:1.5;color:#bed0df}a{color:#8fcaff}.pair{display:grid;grid-template-columns:1fr 1fr;gap:24px}figure{margin:0}figcaption{padding:8px 0}img{width:100%;display:block}details{margin:14px 0}.original{max-width:480px}section{border-bottom:1px solid #34465c;padding-bottom:20px}@media(max-width:700px){.pair{grid-template-columns:1fr}body{padding:12px}}
</style><h1>Browser mask and mouth interior · matched frames</h1><p>Same source pixels, tracking, neutral calibration, French cached articulation and opening gain. The previous browser and experimental commit produced identical default-renderer pixels in these four samples. These stills isolate the corrections; they do not establish live timing or server-quality parity.</p><p>The corrected renderer shares forward/inverse triangle connectivity, handles transparent colour consistently, leaves uncovered source pixels unwarped, softens the inner mask edge and retains tooth shadows with a cavity-colour floor. Generic teeth/tongue geometry remains; the interior is still not a reconstruction of the source photos.</p><p><a href="../../browser-test.html#appearance">Current live browser test</a> · <a href="../../browser-baseline/9aae0fa/#appearance">Pinned previous browser</a> · <a href="../../?source=reference">Live server reference test</a></p>'''+''.join(sections)+'''<p>Click any image for the complete unzoomed frame. Enlargements add no new detail. Original English frames show the person's real appearance; their mouth pose differs from French articulation.</p></html>''')
(target/'measurements.json').write_text(json.dumps(dict(checks=checks,previousPixelsReproduced=True,gpuErrors=[],reference=r['reference']),indent=2))
print(json.dumps(dict(url='https://sa-dev.agora.io/live-dub/review/ben2-browser-boundary-20261230/',checks=checks),indent=2))
