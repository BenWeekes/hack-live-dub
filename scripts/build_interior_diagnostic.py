"""Fixed-pose interior material comparison; no anatomy or identity personalization."""
import argparse
import json
from pathlib import Path
import subprocess

import cv2
import numpy as np
from live_dub.renderer import Renderer

ROOT=Path(__file__).resolve().parents[1]


def build(args):
    if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():raise SystemExit('Use mouth-live.slice')
    out=args.out.resolve()
    if ROOT/'.run/reviews' not in out.parents:raise SystemExit('Use ignored review storage')
    out.mkdir(parents=True,exist_ok=True);cv2.setNumThreads(1)
    report=json.loads(args.report.read_text());cfg=json.loads((ROOT/'live_dub/render_config.json').read_text())
    cfg['render'].update(width=512,height=512,supersample=1,rvec=[float(np.pi),0,0],tvec=[0,-.15,12.3257],background=0)
    cfg['render'].pop('frameRef',None)
    renderer=Renderer(cfg,ROOT/'live_dub/assets/reference',cfg['resultOrder'])
    settings=[('baseline',[.64,.69,.74],[.012,.018,.035]),('midpoint',[.67,.715,.76],[.0185,.025,.04]),('candidate',[.70,.74,.78],[.025,.032,.045])]
    panels=[];stats=[]
    try:
        for frame in [0,166,443]:
            if report['rows'][frame]['pose_weights'] is None:raise ValueError('Missing recorded articulation')
            cards=[]
            crops=[]
            for name,gain,fill in settings:
                renderer.mouth_highlight_gain=gain;renderer.mouth_shadow_fill=fill
                renderer.submit(np.asarray(report['rows'][frame]['pose_weights'],np.float32));image,_,_=renderer.collect()
                crop=image[260:345,175:335];target=f'interior-{frame}-{name}.png';cv2.imwrite(str(out/target),crop)
                crops.append(crop.copy())
                # Fixed crop includes lips and skin; quantiles are diagnostic only.
                luma=cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY)
                stats.append(dict(frame=frame,setting=name,crop_luma_p10_p50_p90=np.percentile(luma,[10,50,90]).tolist()))
                cards.append(f'<figure><figcaption>{name}</figcaption><img src="{target}" alt="{name}, fixed pose {frame}"></figure>')
            if any(np.array_equal(a,b) for a,b in zip(crops,crops[1:])):raise ValueError('Material diagnostic has no visible-pixel sensitivity')
            panels.append(f'<h2>Recorded pose · source {frame/30:.3f}s</h2><div class="grid">'+''.join(cards)+'</div>')
    finally:renderer.ctx.release()
    points=np.load(args.cache/'landmarks.npy')
    gaps=np.linalg.norm(points[:,13]-points[:,14],axis=1)/np.maximum(np.linalg.norm(points[:,61]-points[:,291],axis=1),1)
    i=int(np.nanargmax(gaps));stamp=i/30
    data=subprocess.check_output(['ffmpeg','-v','error','-threads','1','-ss',str(stamp),'-i',str(args.original),'-frames:v','1','-f','image2pipe','-c:v','png','-threads','1','-'])
    image=cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)
    p=(points[i]*.8+[128,36])*[image.shape[1]/640,image.shape[0]/360]
    center=(p[0]+p[17])/2;width=np.linalg.norm(p[61]-p[291]);x0,y0=np.maximum(np.floor(center-[width*1.3,width*.8]).astype(int),0)
    x1,y1=np.minimum(np.ceil(center+[width*1.3,width*.8]).astype(int),[image.shape[1],image.shape[0]])
    cv2.imwrite(str(out/'source-interior-detail.png'),image[y0:y1,x0:x1])
    (out/'interior-material.json').write_text(json.dumps(dict(kind='fixed-pose generic interior, not dental segmentation or personalization',settings=settings,settings_channel_order='BGR linear-light gain/fill',
        crop=[175,260,160,85],source_detail_seconds=stamp,source_detail='nearest original VFR frame at selected normalized source time; not a translated-pose ground truth',rows=stats),indent=2)+'\n')
    page='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>LiveDub · interior materials</title><style>body{background:#0b1119;color:#edf5ff;font:17px/1.5 system-ui;margin:24px auto;padding:0 20px;max-width:1300px}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}figure{margin:0}img{width:100%;height:auto}p{color:#b7c8db}a{color:#c8fa64}.reference{max-width:420px}@media(max-width:650px){.grid{grid-template-columns:1fr}}</style><h1>Interior material diagnostic</h1><p>Same geometry and recorded articulation in each row; only cavity-fill and highlight materials change. These are generic demonstration interiors, not personalized teeth. Larger crops expose shading independently of the small full-scene face.</p><p>Baseline, midpoint and candidate are alternatives to inspect. Lighter is not automatically more realistic. This diagnostic does not establish a preferred setting.</p>'''
    page+=''.join(panels)+f'<h2>Your original detail · approximately {stamp:.3f}s</h2><img class="reference" src="source-interior-detail.png" alt="Native original mouth detail"><p>A naturally open source mouth is a visual reference. It is a different articulation and anatomy from the rig; it is not a pixel-error target or a segmented teeth sample.</p><p><a href="interior-material.json">Material settings and crop statistics</a> · <a href="./">All progress</a></p></html>'
    (out/'interior.html').write_text(page);print('Interior diagnostic ready')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,required=True);parser.add_argument('--cache',type=Path,required=True)
    parser.add_argument('--original',type=Path,required=True);parser.add_argument('--out',type=Path,required=True);build(parser.parse_args())
