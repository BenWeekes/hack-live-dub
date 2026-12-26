"""Local-only WebGL parity bundle. No trained model or credentials are exported.

Reference assets retain NOTICE.md terms. Keep the bundle on loopback until client
distribution permission is confirmed; source-code publication grants no new rights.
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
from live_dub.renderer import Renderer
from live_dub.replay_evidence import verify_source,verify_cached_audio,local_bundle_directory

ROOT=Path(__file__).resolve().parents[1]


def encoded(array,dtype):
    return base64.b64encode(np.ascontiguousarray(array,dtype=dtype).tobytes()).decode()


def export(args):
    if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():raise SystemExit('Use mouth-live.slice')
    out=local_bundle_directory(args.out,ROOT)
    out.mkdir(parents=True,exist_ok=True,mode=0o700);out.chmod(0o700);cv2.setNumThreads(1)
    baseline=json.loads(args.report.read_text());n=len(baseline['rows'])//baseline['cycles']
    verify_source(baseline,args.source);audio_binding=verify_cached_audio(baseline,args.audio)
    cfg=json.loads((ROOT/'live_dub/render_config.json').read_text())
    cfg['render'].update(width=512,height=512,supersample=1,rvec=[float(np.pi),0,0],tvec=[0,-.15,12.3257],background=0,
                         mouthHighlightGain=[.64,.69,.74],mouthShadowFill=[.012,.018,.035])
    cfg['render'].pop('frameRef',None)
    renderer=Renderer(cfg,ROOT/'live_dub/assets/reference',cfg['resultOrder'])
    try:
        primitives=[]
        for p in renderer.prims:
            # Native textures are BGR, bottom-up; WebGL is RGB, bottom-up.
            texture=np.ascontiguousarray(p['T'][::-1,:,::-1])
            uv=np.column_stack((p['U'][:,0],1-p['U'][:,1]))
            primitives.append(dict(role=p['role'],vertices=encoded(p['V'],'<f4'),uv=encoded(uv,'<f4'),
                indices=encoded(p['F'],'<u4'),morph=encoded(p['M'],'<f4'),cols=p['cols'],
                vertex_count=len(p['V']),index_count=p['F'].size,
                texture=dict(width=texture.shape[1],height=texture.shape[0],pixels=encoded(texture,'u1'))))
        frames=[r['pose_weights'] for r in baseline['rows'][:n]]
        if any(p is None for p in frames):raise SystemExit('Missing pose evidence')
        parity=[]
        for i in [0,166,443]:
            renderer.submit(np.asarray(frames[i],np.float32));image,_,_=renderer.collect()
            name=f'parity-{i}.png';cv2.imwrite(str(out/name),image)
            parity.append(dict(frame=i,image=name))
        pack=dict(kind='LOCAL browser render replay; no live tracking, translation or RTC publication',
                  source_sha256=baseline['source_video_sha256'],pcm_sha256=baseline['body_pcm_sha256'],
                  report_sha256=hashlib.sha256(args.report.read_bytes()).hexdigest(),
                  fps=30,frames=frames,primitives=primitives,parity=parity,
                  camera=dict(focal=renderer.focal,tvec=renderer.tvec.tolist(),rotation=cv2.Rodrigues(renderer.rvec)[0].flatten(order='F').tolist(),size=[512,512],planes=[1,200]),
                  shading=dict(highlight_rgb=list(renderer.mouth_highlight_gain)[::-1],shadow_rgb=list(renderer.mouth_shadow_fill)[::-1]),
                  offsets=renderer.offset_cols.tolist(),asset_terms='NOTICE.md; local-only client bundle')
        pack['verified_inputs']=audio_binding
    finally:renderer.ctx.release()
    for name in ['browser-lab.html','browser-lab.js']:
        shutil.copyfile(ROOT/'live_dub/web'/name,out/name)
    subprocess.run(['ffmpeg','-v','error','-y','-threads','1','-i',str(args.source),'-i',str(args.audio),
                    '-map','0:v:0','-map','1:a:0','-c','copy','-t',str(n/30),'-movflags','+faststart',str(out/'source-fr.mp4')],check=True)
    pack['media_sha256']=hashlib.sha256((out/'source-fr.mp4').read_bytes()).hexdigest()
    probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries',
        'stream=start_time,avg_frame_rate,nb_frames','-of','json',str(out/'source-fr.mp4')]))['streams'][0]
    if float(probe['start_time'])!=0 or probe['avg_frame_rate']!='30/1' or int(probe['nb_frames'])!=n:
        raise ValueError('Browser replay requires zero-start constant30fps with matching frame count')
    pts=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_packets',
        '-show_entries','packet=pts_time','-of','json',str(out/'source-fr.mp4')]))['packets']
    stamps=sorted(float(p['pts_time']) for p in pts)
    if len(stamps)!=n or any(abs(stamp-i/30)>.00001 for i,stamp in enumerate(stamps)):
        raise ValueError('Video frame PTS does not match the constant30fps pose timeline')
    payload=json.dumps(pack,separators=(',',':'));(out/'bundle.json').write_text(payload)
    (out/'bundle-sha256.json').write_text(json.dumps(dict(sha256=hashlib.sha256(payload.encode()).hexdigest())))
    print('Local browser bundle prepared:',out,'bytes',len(payload))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,required=True);parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--audio',type=Path,required=True);parser.add_argument('--out',type=Path,required=True)
    export(parser.parse_args())
