"""Controlled local visual replay using fixed source frames and translated PCM.

No provider calls or live Agora publication. Run within mouth-live.slice; media,
landmarks, model marks and diagnostics stay in ignored runtime review storage.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import time

import cv2
import numpy as np
from dotenv import dotenv_values
from live_dub.passive_mouth import PassiveCompositor,balanced_similarity,ANCHORS
from live_dub.focused_compositor import FocusedCompositor
from live_dub.live_audio import LiveAudio
from live_dub.replay_evidence import region_masks

ROOT=Path(__file__).resolve().parents[1]


def replay(args):
    startup_begin=time.monotonic()
    if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():raise SystemExit('Run inside mouth-live.slice')
    out=args.out.resolve()
    if ROOT/'.run/reviews' not in out.parents:raise SystemExit('Use ignored review storage')
    out.mkdir(parents=True,exist_ok=True)
    cv2.setNumThreads(1)
    cache=args.cache.resolve()
    manifest=json.loads((cache/'manifest.json').read_text())
    digest=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
    if digest(args.source)!=manifest['source_video_sha256']:raise SystemExit('Cached observations belong to another source')
    if manifest['landmark_task_sha256']!=digest(ROOT/'.models/face_landmarker.task'):raise SystemExit('Landmark task changed since capture')
    if set(manifest['files'])!={'source-audio.npy','dub-audio.npy','landmarks.npy'}:raise SystemExit('Incomplete replay manifest')
    for name,value in manifest['files'].items():
        if name not in ('source-audio.npy','dub-audio.npy','landmarks.npy') or digest(cache/name)!=value:raise SystemExit('Replay cache integrity mismatch')
    probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height,avg_frame_rate','-of','json',str(args.source)]))['streams'][0]
    rate=probe['avg_frame_rate'].split('/')
    if (probe['width'],probe['height'])!=(640,360) or abs(float(rate[0])/float(rate[1])-30)>.01:raise SystemExit('Replay requires normalized 640x360, 30fps input')
    points=np.load(cache/'landmarks.npy')
    if points.ndim!=3 or points.shape[1:]!=(468,2) or not 1<=len(points)<=1200:raise SystemExit('Invalid observation cache')
    source_audio=np.load(cache/'source-audio.npy');dub_audio=np.load(cache/'dub-audio.npy')
    n=len(points);duration=n*args.cycles/30
    dump_frames=set(args.dump_frames)
    if len(dump_frames)>32 or any(i<0 or i>=n*args.cycles for i in dump_frames):raise ValueError('At most32 valid diagnostic frame exports')
    total=n*1600
    dub=np.tile(np.pad(dub_audio[:total],(0,max(0,total-len(dub_audio)))),args.cycles)
    pcm_hash=hashlib.sha256(dub.astype('<i2').tobytes()).hexdigest()
    common=out/f'replay-fr-{pcm_hash[:16]}.m4a';raw=out/f'replay-fr-{pcm_hash[:16]}.pcm'
    raw.write_bytes(dub.astype('<i2').tobytes())
    if not common.exists():
        subprocess.run(['ffmpeg','-v','error','-y','-threads','1','-f','s16le','-ar','48000','-ac','1','-i',str(raw),'-c:a','aac','-b:a','160k',str(common)],check=True)
    config=dotenv_values(ROOT/'.env');model=Path(config['A2C_MODEL_PATH']).expanduser()
    model_hash=hashlib.sha256(model.read_bytes()).hexdigest()
    frontend_hash=hashlib.sha256((ROOT/'live_dub/a2c52.py').read_bytes()+(ROOT/'live_dub/live_audio.py').read_bytes()+b'warm=19200;tail=24000;rate=48000').hexdigest()
    pcm=np.r_[np.zeros(19200,np.float32),dub.astype('f4')/32768,np.zeros(24000,np.float32)]
    padded_hash=hashlib.sha256(pcm.tobytes()).hexdigest()
    marks_path=cache/f'marks-{pcm_hash[:16]}-{model_hash[:16]}-{frontend_hash[:16]}.json'
    if marks_path.exists():
        saved=json.loads(marks_path.read_text())
        if saved['padded_pcm_sha256']!=padded_hash or saved['marks_sha256']!=hashlib.sha256(json.dumps(saved['marks']).encode()).hexdigest():raise SystemExit('Cached model marks do not match replay audio')
        marks=saved['marks']
    else:
        a2c=LiveAudio(model,48000)
        marks=a2c.push(pcm,final=True)
        assert marks and marks[0]['t_ms']==0 and np.allclose([r['t_ms'] for r in marks],np.arange(len(marks))*40)
        marks_path.write_text(json.dumps(dict(marks=marks,padded_pcm_sha256=padded_hash,marks_sha256=hashlib.sha256(json.dumps(marks).encode()).hexdigest())))
        print('Prepared',len(marks),'audio marks',flush=True)
    inner=PassiveCompositor(ROOT/'.models/face_landmarker.task',480,270,30,jaw_correction=True,steady=True,
        local_mouth_skin=True,direct_mouth_sampling=True,analytic_jaw=True,landmark_delegate='gpu',
        deferred_calibration=True,adaptive_mouth_mask=True,progressive_appearance=args.variant=='progressive',rigid_size_gate=args.variant=='placement')
    inner.moving_video=True;inner.worker.pose_period_ms=50
    if args.variant=='interior':
        inner.worker.renderer.mouth_shadow_fill=(.025,.032,.045)
        inner.worker.renderer.mouth_highlight_gain=(.70,.74,.78)
    compositor=FocusedCompositor(inner,(.2,.1,.6,.6),(640,360));compositor.moving_video=True
    cap=cv2.VideoCapture(str(args.source));ok,first=cap.read()
    if not ok:raise SystemExit('No source frames')
    silent=out/(args.variant+'-silent.mp4')
    encoder=subprocess.Popen(['ffmpeg','-v','error','-y','-threads','1','-f','rawvideo','-pix_fmt','bgr24','-s','640x360','-r','30','-i','pipe:0','-an',
        '-c:v','libx264','-threads','1','-preset','ultrafast','-crf','18','-bf','0','-pix_fmt','yuv420p','-movflags','+faststart',str(silent)],stdin=subprocess.PIPE)
    rows=[];counts=Counter();mi=0;clock=0
    def render(frame,p,frame_id,quiet,speaking):
        nonlocal mi
        stamp=round(frame_id*1000/30)
        batch=[]
        while mi<len(marks) and marks[mi]['t_ms']<=stamp+160:batch.append(marks[mi]);mi+=1
        if batch:inner.push_marks(batch)
        inner.worker.prepared_observation=(stamp,None if not np.isfinite(p).all() else p)
        begin=time.monotonic();image,state=compositor.render(frame,frame_id,stamp,source_time_ms=stamp,speech_active=speaking,source_quiet=quiet)
        return image,state,(time.monotonic()-begin)*1000
    try:
        warmup_costs=[]
        for k in range(12):
            image,state,cost=render(first,points[0],k,None,False)
            warmup_costs.append(cost)
        if inner.worker.samples!=8:raise RuntimeError('Warmup did not establish eight-sample baseline: '+str(state))
        startup_ms=(time.monotonic()-startup_begin)*1000
        frozen=inner.worker.shape.copy();patch=inner.worker.patch
        frozen_samples=inner.worker.samples;frozen_shapes=len(inner.worker.shapes)
        for cycle in range(args.cycles):
            if cycle and inner.worker.appearance is not None:
                inner.worker.pause_appearance_sampling()
            cap.set(cv2.CAP_PROP_POS_FRAMES,0)
            for i in range(n):
                ok,frame=cap.read()
                if not ok:raise RuntimeError('Source replay ended early')
                idx=cycle*n+i
                original=source_audio[i*1600:(i+1)*1600].astype('f4')
                quiet=bool(len(original) and np.sqrt(np.mean(original*original))<160)
                output=dub[idx*1600:(idx+1)*1600].astype('f4')
                speaking=bool(len(output) and np.sqrt(np.mean(output*output))>160)
                image,state,cost=render(frame,points[i],idx+12,quiet,speaking)
                np.testing.assert_array_equal(inner.worker.shape,frozen)
                assert inner.worker.samples==frozen_samples and len(inner.worker.shapes)==frozen_shapes and inner.worker.patch is patch
                encoder.stdin.write(image.tobytes())
                row=dict(frame=idx,source_frame=i,source_seconds=i/30,elapsed_seconds=idx/30,source_quiet=quiet,render_ms=cost,
                    mouth_replaced=bool(state.get('mouth_replaced')),reason=state.get('reason'),registration_error=state.get('registration_error'),appearance=state.get('appearance'),pose_weights=inner.worker.pose_cache[1].tolist() if inner.worker.pose_cache else None)
                row['rigid_transform']=state.get('rigid_transform')
                row['raw_output_sha256']=hashlib.sha256(image.tobytes()).hexdigest()
                row['jaw_identity_delta']=inner.worker.jaw_identity_delta
                if idx in dump_frames:cv2.imwrite(str(out/f'{args.variant}-raw-{idx}.png'),image)
                if quiet and compositor.composite_alpha is not None:
                    full_points=points[i]*.8+[128,36]
                    row['region_opaque_fraction']={name:float(np.mean(compositor.composite_alpha[mask]>=.98))
                        for name,mask in region_masks(full_points,image.shape).items() if mask.any()}
                for key in ['size_gate_width','measured_mouth_width','admitted_by_rigid_size']:
                    if key in state:row[key]=state[key]
                rows.append(row);counts['frames']+=1;counts['generated' if row['mouth_replaced'] else 'original_only']+=1
                if idx%300==0:print(args.variant,'frame',idx,'appearance',(state.get('appearance') or {}).get('revision'),flush=True)
        encoder.stdin.close();encoder.wait()
        if encoder.returncode:raise RuntimeError('Encoder failed')
    finally:
        cap.release();compositor.close()
        if encoder.poll() is None:
            encoder.stdin.close();encoder.terminate();encoder.wait()
    target=out/(args.variant+'-full.mp4')
    subprocess.run(['ffmpeg','-v','error','-y','-i',str(silent),'-i',str(common),'-map','0:v:0','-map','1:a:0','-c','copy','-t',str(duration),'-movflags','+faststart',str(target)],check=True)
    report=dict(kind='controlled local replay, not a live provider or Agora capacity test',variant=args.variant,source=str(args.source),cycles=args.cycles,
        material_activation='asynchronous CPU completion; source frames and poses are fixed, activation frames can vary',warmup_render_ms=warmup_costs,startup_ms=startup_ms,
        repeated_source_disclosure=f'{args.cycles} repetitions of the same {n/30:.3f}s clip; no new speaker observations are invented',duration_seconds=duration,
        counts=dict(counts),frozen_identity_geometry=True,source_video_sha256=manifest['source_video_sha256'],source_observations_sha256=manifest['files']['landmarks.npy'],body_pcm_sha256=hashlib.sha256(raw.read_bytes()).hexdigest(),model_warmup_pcm_samples=19200,model_body_offset_ms=400,
        model_padded_input_f32_sha256=padded_hash,model_marks_source_body_pcm_sha256=pcm_hash,quiet_gate='33ms source RMS <160 with separate sustained closure/motion dwell; not semantic VAD',
        final_appearance=rows[-1]['appearance'],rows=rows)
    (out/(args.variant+'.json')).write_text(json.dumps(report,indent=2)+'\n');print('Ready:',target,'counts',dict(counts),'appearance',report['final_appearance'],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,required=True);p.add_argument('--cache',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--variant',choices=['baseline','progressive','interior','placement'],required=True);p.add_argument('--cycles',type=int,choices=[1,2,3],default=3)
    p.add_argument('--dump-frames',type=int,nargs='*',default=[])
    replay(p.parse_args())
