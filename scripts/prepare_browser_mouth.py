"""Prepare the existing demo rig and accepted French motion/audio for browser rendering.

Only reference assets already included with permission for this demonstration are used.
No A2C model, training material, sibling checkout or person-specific server fit is read.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

import cv2
import numpy as np
from scipy.spatial import Delaunay
from live_dub.renderer import Renderer
from live_dub.passive_mouth import Landmarks
from live_dub.face_warp import neck_controls

ROOT=Path(__file__).resolve().parents[1]


def encoded(array,dtype):
    return base64.b64encode(np.ascontiguousarray(array,dtype=dtype).tobytes()).decode()


def prepare(args):
    if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():
        raise SystemExit('Run within mouth-live.slice')
    out=args.out.resolve()
    if out != (ROOT/'.run/browser-mouth').resolve():raise ValueError('Use the fixed ignored browser-mouth directory')
    out.mkdir(parents=True,exist_ok=True,mode=0o700);cv2.setNumThreads(1)
    cfg=json.loads((ROOT/'live_dub/render_config.json').read_text())
    cfg['render'].update(width=512,height=512,supersample=1,rvec=[float(np.pi),0,0],tvec=[0,-.15,12.3257],background=0,
                         mouthHighlightGain=[.64,.69,.74],mouthShadowFill=[.012,.018,.035])
    cfg['render'].pop('frameRef',None)
    renderer=Renderer(cfg,ROOT/'live_dub/assets/reference',cfg['resultOrder'])
    try:
        renderer.submit(np.zeros(len(cfg['resultOrder']),np.float32));neutral,_,_=renderer.collect()
        detector=Landmarks(args.landmarks,video=False)
        try:reference=detector.detect(neutral)
        finally:detector.close()
        if reference is None:raise ValueError('Reference rig landmarks unavailable')
        reference=neck_controls(reference)
        primitives=[];candidates=[]
        rotation=cv2.Rodrigues(renderer.rvec)[0]
        for primitive_index,p in enumerate(renderer.prims):
            neutral_v=p['V']+np.einsum('i,ijk->jk',renderer.offset_cols[p['cols']],p['M'])
            cam=neutral_v@rotation.T+renderer.tvec
            screen=cam[:,:2]/cam[:,2:]*renderer.focal+[256,256]
            if p['role'] in ('opaque','skin'):
                for i in np.argsort(((screen-reference[152])**2).sum(1))[:3]:
                    candidates.append((float(np.linalg.norm(screen[i]-reference[152])),primitive_index,int(i)))
            item=dict(role=p['role'],vertices=encoded(p['V'],'<f4'),uv=encoded(p['U'],'<f4'),
                      indices=encoded(p['F'],'<u4'),morph=encoded(p['M'],'<f4'),cols=p['cols'],
                      vertex_count=len(p['V']),index_count=p['F'].size)
            if p['role'] in ('mouth','bag'):
                texture=p['T'];scale=min(1,512/max(texture.shape[:2]))
                if scale<1:texture=cv2.resize(texture,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
                ok,png=cv2.imencode('.png',texture)
                if not ok:raise ValueError('Texture encoding failed')
                item['texture_png']=base64.b64encode(png).decode()
            primitives.append(item)
        pack=dict(schema=1,terms='Reference demo assets: NOTICE.md; no trained weights.',
                  material_regions={'teeth_u_max':.245},
                  camera=dict(focal=renderer.focal,tvec=renderer.tvec.tolist(),rotation=rotation.flatten(order='F').tolist()),
                  offsets=renderer.offset_cols.tolist(),primitives=primitives,
                  reference=reference.tolist(),triangles=Delaunay(reference).simplices.flatten().tolist(),
                  chin_bindings=[list(c[1:]) for c in sorted(candidates)[:3]],
                  shading=dict(highlight=[.74,.69,.64],shadow=[.035,.018,.012]))
    finally:renderer.ctx.release()
    # Existing, verified reference replay: motion is cached; no inference runs here.
    replay_bytes=(args.replay/'bundle.json').read_bytes()
    expected=json.loads((args.replay/'bundle-sha256.json').read_text())['sha256']
    if hashlib.sha256(replay_bytes).hexdigest()!=expected:raise ValueError('Replay motion binding mismatch')
    replay=json.loads(replay_bytes)
    media=args.replay/'source-fr.mp4'
    if hashlib.sha256(media.read_bytes()).hexdigest()!=replay['media_sha256']:
        raise ValueError('Reference media binding mismatch')
    (out/'rig.json').write_text(json.dumps(pack,separators=(',',':')))
    if args.source_video:
        subprocess.run(['ffmpeg','-v','error','-y','-threads','1','-filter_threads','1','-i',str(args.source_video),'-i',str(media),
            '-map','0:v:0','-map','1:a:0','-vf','fps=30,setpts=PTS-STARTPTS','-frames:v',str(len(replay['frames'])),
            '-c:v','libx264','-preset','veryfast','-crf','18','-threads','1','-c:a','copy','-t',str(len(replay['frames'])/30),
            '-movflags','+faststart',str(out/'reference.mp4')],check=True)
    else:shutil.copyfile(media,out/'reference.mp4')
    probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height,nb_frames,avg_frame_rate,start_time','-of','json',str(out/'reference.mp4')]))['streams'][0]
    if probe['avg_frame_rate']!='30/1' or int(probe['nb_frames'])!=len(replay['frames']) or abs(float(probe['start_time']))>1e-6:raise ValueError('Reference video timeline mismatch')
    (out/'reference.json').write_text(json.dumps(dict(schema=1,fps=replay['fps'],frames=replay['frames'],
        media_sha256=hashlib.sha256((out/'reference.mp4').read_bytes()).hexdigest(),source_sha256=replay['source_sha256'],pcm_sha256=replay['pcm_sha256'],
        original_video_sha256=hashlib.sha256(args.source_video.read_bytes()).hexdigest() if args.source_video else None,
        resolution=[probe['width'],probe['height']],articulation='Cached accepted French A2C coefficients; not browser inference'),separators=(',',':')))
    manifest={name:dict(bytes=(out/name).stat().st_size,sha256=hashlib.sha256((out/name).read_bytes()).hexdigest())
              for name in ['rig.json','reference.json','reference.mp4']}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2))
    print(json.dumps(dict(files=manifest,reference_points=len(reference),primitives=len(primitives))))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,default=ROOT/'.run/browser-mouth')
    p.add_argument('--landmarks',type=Path,default=ROOT/'.models/face_landmarker.task')
    p.add_argument('--replay',type=Path,default=ROOT/'.run/browser-render-lab')
    p.add_argument('--source-video',type=Path,help='Authorized original recording, preserving full resolution and scene')
    prepare(p.parse_args())
