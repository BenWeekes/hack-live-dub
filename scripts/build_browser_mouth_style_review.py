"""Measure actual rendered material colours and publish matched private comparisons."""
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[1]


def build():
    source=ROOT/'.run/browser-mouth-style'
    before=json.loads((source/'before.json').read_text());after=json.loads((source/'after.json').read_text())
    target=ROOT/'.run/reviews/ben2-browser-mouth-style-20261229';target.mkdir(parents=True,exist_ok=True)
    tones=after['materials']['tones'];targets={name:[round(v*255) for v in tones[key]] for name,key in [('teeth','tooth'),('tissue','tissue'),('cavity','cavity')]}
    evidence=[];sections=[];seen=set();scores={name:{'generic':[],'matched':[]} for name in targets}
    def measure(mask,legacy,matched,valid):
        results={}
        for c,name in enumerate(['teeth','tissue','cavity']):
            core=valid&(mask[:,:,c]>250)&(mask[:,:,[j for j in range(3) if j!=c]].max(axis=2)<5)
            mode='full coverage'
            if int(core.sum())<4:
                core=valid&(mask[:,:,c]>216)&(mask[:,:,[j for j in range(3) if j!=c]].max(axis=2)<5);mode='near-full coverage; thin/occluded surface'
            count=int(core.sum())
            if not count:continue
            result={'pixels':count,'coverage':mode,'targetRGB':targets[name]};seen.add(name)
            for phase,image in [('generic',legacy),('matched',matched)]:
                median=np.median(image[core],axis=0);error=float(np.abs(median-targets[name]).mean())
                result[phase]={'medianRGB':median.tolist(),'meanRGBError':round(error,2)};scores[name][phase].append(error)
            if max(abs(np.array(result['matched']['medianRGB'])-targets[name]))>12:raise ValueError('Rendered '+name+' colour does not match history target')
            results[name]=result
        return results
    for i,(old,new) in enumerate(zip(before['frames'],after['frames'],strict=True)):
        if abs(old['sourceTime']-new['sourceTime'])>1e-6:raise ValueError('Source time mismatch')
        original=Image.open(source/f'before-{i}-source.png').convert('RGB');current=Image.open(source/f'after-{i}-source.png').convert('RGB')
        if not np.array_equal(original,current):raise ValueError('Original source pixels changed')
        images={'source':original,'before':Image.open(source/f'before-{i}-output.png').convert('RGB'),
                'after':Image.open(source/f'after-{i}-output.png').convert('RGB'),
                'fitted':Image.open(source/f'after-{i}-fittedOutput.png').convert('RGB')}
        w,h=original.size;support=Image.new('1',(w,h));ImageDraw.Draw(support).polygon([tuple(p) for p in new['support']],fill=1)
        valid=np.asarray(support,dtype=bool);mask=np.asarray(Image.open(source/f'after-{i}-fittedMask.png').convert('RGB'))
        legacy=np.asarray(Image.open(source/f'after-{i}-legacyFitted.png').convert('RGB'))
        row={'sourceTime':new['sourceTime'],'regions':measure(mask,legacy,np.asarray(images['fitted']),valid)}
        row['outsideChanges']={}
        for phase in ('after','fitted'):
            changed=np.any(np.asarray(images[phase])!=np.asarray(original),axis=2)
            row['outsideChanges'][phase]=int((changed&~valid).sum())
            if row['outsideChanges'][phase]:raise ValueError('Current background support changed')
        row['opening']=new.get('fittedOpening');evidence.append(row);cards=[]
        for phase,label in [('source','Original source'),('before','Previous browser mouth'),('after','Matched colours · same opening'),('fitted','Matched colours + fitted opening')]:
            images[phase].save(target/f'{phase}-{i}.png')
            images[phase].crop((int(w*.365),int(h*.20),int(w*.60),int(h*.64))).save(target/f'{phase}-{i}-face.png')
            cls='after colourOnly' if phase=='after' else 'after fitted' if phase=='fitted' else ''
            cards.append(f'<figure class="{cls}"><a href="{phase}-{i}.png"><img src="{phase}-{i}-face.png" alt="{label}"></a><figcaption>{label}</figcaption></figure>')
        sections.append(f'<section><h2>Source {new["sourceTime"]:.3f}s</h2><div class="grid">'+''.join(cards)+'</div></section>')
    for i,check in enumerate(after.get('colourChecks',[])):
        mask=np.asarray(Image.open(source/f'colour-{i}-mask.png').convert('RGB'));legacy=np.asarray(Image.open(source/f'colour-{i}-legacy.png').convert('RGB'));matched=np.asarray(Image.open(source/f'colour-{i}-normal.png').convert('RGB'))
        evidence.append({'sourceTime':check['sourceTime'],'regions':measure(mask,legacy,matched,np.ones(mask.shape[:2],bool))})
    if seen!=set(targets):raise ValueError('Missing visible material class')
    aggregate={name:{phase:round(float(np.mean(errors)),2) for phase,errors in values.items()} for name,values in scores.items()}
    if any(v['matched']>=v['generic'] for v in aggregate.values()):raise ValueError('Material matching did not improve every observed class')
    summary={'method':'Median actual RGB under core generic-material diagnostic masks; same geometry for colour comparison. Masks are not anatomical ground truth.',
             'targets':targets,'meanAbsoluteRGBError':aggregate,'frames':evidence,'opening':after['renderer']['opening'],
             'openingPixelCheck':next(f['openingPixelCheck'] for f in after['frames'] if f.get('openingPixelCheck'))}
    (target/'summary.json').write_text(json.dumps(summary,indent=2))
    rows=''.join(f'<tr><td>{name}</td><td>{targets[name]}</td><td>{v["generic"]:.2f}</td><td>{v["matched"]:.2f}</td></tr>' for name,v in aggregate.items())
    profile=summary['opening'];ranges=profile['range']
    page=f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>LiveDub · Mouth colour and opening</title>
<style>:root{{color-scheme:dark;font:16px system-ui;background:#111923;color:#eef5fc}}body{{max-width:1480px;margin:auto;padding:24px}}p{{line-height:1.5;color:#bcd0e2}}a{{color:#8acaee}}figure{{margin:0}}img{{width:100%;display:block}}figcaption{{padding:8px 0}}.grid{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}}section{{margin:26px 0}}#fit:checked~.comparisons .colourOnly{{display:none}}#fit:not(:checked)~.comparisons .fitted{{display:none}}table{{border-collapse:collapse}}td,th{{padding:10px;text-align:left;border-bottom:1px solid #3c536a}}@media(max-width:700px){{body{{padding:12px}}.grid{{gap:4px}}figcaption{{font-size:12px}}td,th{{padding:4px}}}}</style>
<h1>Mouth colour and opening · matched browser frames</h1><p><a href="../../browser-test.html#appearance">Try the controls</a> · <a href="summary.json">Measurements</a> · <a href="../ben2-browser-quality-20261229/">Previous comparison</a></p>
<p>Same source pixels and cached French articulation. Tracking is the detailed face crop in both versions. The updated material palette follows the Appearance History targets for teeth, tissue and cavity; texture contrast is 35%. Generic tooth anatomy remains. These frozen comparisons are prewarmed with two passes of the reference clip; they do not establish real-time throughput or perceptual naturalness.</p>
<p>Typical active opening above rest: source {ranges['source']:.3f} of mouth width; unscaled translated rig {ranges['driver']:.3f}. Learned opening factor ×{profile['automaticScale']:.2f}. This fits range while translated audio retains articulation timing. The live Mouth opening slider adjusts the amount independently.</p>
<input id="fit" type="checkbox" checked><label for="fit">Show fitted opening (uncheck to isolate the colour change)</label>
<div class="comparisons">{''.join(sections)}</div>
<h2>Actual rendered colour measurements</h2><p>Mean absolute channel error on a 0–255 RGB scale. Generic and matched shading use the same fitted geometry, with extra real reference poses at 7.667s and 15.433s. Targets come from the selected history samples. Diagnostic masks identify template material regions, not ground-truth source segmentation. Thin teeth can have only a few nearly covered pixels; soft boundaries still mix colours. Counts and per-frame measurements are in the JSON.</p>
<table><tr><th>Region</th><th>History target RGB</th><th>Generic shading error</th><th>Matched error</th></tr>{rows}</table>
<p>All pixels outside the current face/upper-neck support remain unchanged in both updated variants. Prior accepted recordings and comparisons are preserved.</p></html>'''
    (target/'index.html').write_text(page);print(json.dumps(summary))


if __name__=='__main__':build()
