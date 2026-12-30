"""Opt-in frozen-bank server appearance comparison using earlier source evidence.

Uses the authorized private Ben fixture/cache. No providers, RTC or model weights.
Learn on 0–10s; freeze; compare identical processed poses on held-out 12–16s.
"""
import argparse,copy,ctypes,gc,hashlib,json,subprocess,time
from pathlib import Path
import cv2
import numpy as np
from live_dub.passive_mouth import PassiveCompositor
from live_dub.focused_compositor import FocusedCompositor
from live_dub.appearance_settings import AppearanceOptions,options_for,parse_options
from live_dub.appearance_history import AppearanceHistory

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=ROOT/'.run/reviews/ben2-server-appearance-20261230')
    args=parser.parse_args()
    if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():raise SystemExit('Run inside mouth-live.slice')
    out=args.out.resolve()
    if ROOT/'.run/reviews' not in out.parents:raise SystemExit('Use private review storage')
    out.mkdir(parents=True,exist_ok=True,mode=0o700);cv2.setNumThreads(1)
    source=ROOT/'.run/reviews/ben2-20261219/source.mp4'
    prior=json.loads((ROOT/'.run/reviews/ben2-appearance-20261226/baseline.json').read_text())
    if hashlib.sha256(source.read_bytes()).hexdigest()!=prior['source_video_sha256']:raise SystemExit('Source mismatch')
    points=np.load(ROOT/'.run/appearance-lab/landmarks.npy')
    if hashlib.sha256(points.tobytes()).hexdigest()!=prior.get('source_observations_sha256'):
        # The owning replay binds the .npy file bytes, not the in-memory headerless array.
        cache=ROOT/'.run/appearance-lab/landmarks.npy'
        if hashlib.sha256(cache.read_bytes()).hexdigest()!=prior['source_observations_sha256']:raise SystemExit('Observation mismatch')
    rows=prior['rows'][:len(points)]
    poses=np.asarray([row['pose_weights'] for row in rows],np.float32)
    start,end=360,480
    if len(points)<end:raise SystemExit('Source too short')
    metadata=dict(kind='Frozen earlier-bank server comparison',source_sha256=prior['source_video_sha256'],
        poses_sha256=hashlib.sha256(poses[start:end].tobytes()).hexdigest(),training_seconds=[0,10],held_out_seconds=[12,16],
        source_audio='Identical cached French recording for all candidates; no new translation',variants={})
    def create(lab):
        inner=PassiveCompositor(ROOT/'.models/face_landmarker.task',480,270,30,jaw_correction=True,steady=True,
            local_mouth_skin=True,direct_mouth_sampling=True,analytic_jaw=True,deferred_calibration=True,
            adaptive_mouth_mask=True,appearance_lab=lab)
        inner.moving_video=True;inner.worker.pose_period_ms=50
        c=FocusedCompositor(inner,(.2,.1,.6,.6),(640,360));c.moving_video=True
        return c,inner
    def render(c,inner,frame,index,values,quiet=False):
        seq=index+12;stamp=round(seq*1000/30)
        inner.worker.lab_seq=seq;inner.worker.lab_source_ms=stamp;inner.worker.lab_learn=True;inner.worker.lab_future_values=poses[index+1:index+7]
        inner.worker.prepared_observation=(stamp,points[index])
        # Direct final coefficients: no second articulation/mixer pass.
        x,y,w,h=c.region;focused=cv2.resize(frame[y:y+h,x:x+w],(480,270))
        inner.worker.evidence_frame=frame[y:y+h,x:x+w]
        begin=time.perf_counter()
        image,state=inner.worker.render(focused,values,stamp,output_ms=stamp,allow_hold=False)
        inner.worker.evidence_frame=None
        from live_dub.focused_compositor import restore_frame
        full=restore_frame(frame,focused,image,inner.worker.composite_support,c.region) if state.get('mouth_replaced') else frame.copy()
        alpha=np.zeros(frame.shape[:2],'f4')
        if state.get('mouth_replaced'):alpha[y:y+h,x:x+w]=cv2.resize(inner.worker.composite_support,(w,h))
        return full,state,alpha,(time.perf_counter()-begin)*1000
    def warm(c,inner,first):
        for k in range(12):
            inner.worker.prepared_observation=(round(k*1000/30),points[0])
            c.render(first,k,round(k*1000/30),speech_active=False)
        if inner.worker.samples!=8:raise RuntimeError('Neutral capture failed')
    def close(c):
        c.close();gc.collect();ctypes.CDLL(None).malloc_trim(0)
    cap=cv2.VideoCapture(str(source));ok,first=cap.read()
    c,inner=create(True);inner.worker.configure_appearance(parse_options({'collect':True,'colour':True}))
    try:
        warm(c,inner,first)
        cap.set(cv2.CAP_PROP_POS_FRAMES,0)
        for i in range(301):
            ok,frame=cap.read()
            if not ok:raise RuntimeError('Training clip truncated')
            render(c,inner,frame,i,poses[i])
        lab=inner.worker.mouth_lab
        if lab.future:lab.future.result(timeout=2);lab.poll(313)
        snapshot=copy.deepcopy(lab.bank.entries);source_range=list(lab.source_range);driver_range=list(lab.driver_range)
        palette=copy.deepcopy(lab.palette)
        metadata['bank']=lab.bank.report();metadata['bank']['training_note']='Earlier unique media frames only; frozen before held-out frames'
        for e in snapshot:cv2.imwrite(str(out/f"capture-{e['id']}.jpg"),e['observation'].image)
        print('Frozen bank',metadata['bank']['stored'],'states',metadata['bank']['bins'],flush=True)
    finally:close(c);del c,inner;cap.release();gc.collect();ctypes.CDLL(None).malloc_trim(0)
    base_path=out/'baseline.bgr';mask_path=out/'baseline-support.u8'
    expected=None
    for name in ('baseline','collect_only','colour','nearest','blend','personal','auto','opening'):
        c,inner=create(name!='baseline')
        cap=cv2.VideoCapture(str(source));costs=[];replaced=changed=outside=photo=interior=0;hashes=[];worst=[];interior_frames=[]
        try:
            warm(c,inner,first)
            if name!='baseline':
                options=AppearanceOptions(collect=True) if name=='collect_only' else options_for('colour' if name=='opening' else name)
                options=parse_options({'frozen':True,**({'opening_gain':.75} if name=='opening' else {})},options)
                inner.worker.configure_appearance(options);lab=inner.worker.mouth_lab
                lab.bank.entries=copy.deepcopy(snapshot);lab.bank.serial=max([e['id'] for e in snapshot],default=0);lab.bank.accepted=len(snapshot)
                lab.bank.frozen=True;lab.bank.freeze_id=1;lab.source_range.extend(source_range);lab.driver_range.extend(driver_range)
                lab.palette=copy.deepcopy(palette);lab.frozen_palette=copy.deepcopy(palette)
            baseline=np.memmap(base_path,mode='w+' if name=='baseline' else 'r',dtype='u1',shape=(end-start,360,640,3))
            supports=np.memmap(mask_path,mode='w+' if name=='baseline' else 'r',dtype='u1',shape=(end-start,360,640))
            silent=out/(name+'-silent.mp4')
            ff=subprocess.Popen(['ffmpeg','-v','error','-y','-threads','1','-f','rawvideo','-pix_fmt','bgr24','-s','640x360','-r','30','-i','pipe:0','-an','-c:v','libx264','-threads','1','-preset','veryfast','-crf','18','-bf','0','-pix_fmt','yuv420p','-movflags','+faststart',str(silent)],stdin=subprocess.PIPE)
            cap.set(cv2.CAP_PROP_POS_FRAMES,start)
            try:
                for i in range(start,end):
                    ok,frame=cap.read()
                    if not ok:raise RuntimeError('Held-out clip truncated')
                    image,state,alpha,cost=render(c,inner,frame,i,poses[i]);costs.append(cost);replaced+=bool(state.get('mouth_replaced'))
                    hashes.append(hashlib.sha256(image.tobytes()).hexdigest())
                    if name=='baseline':baseline[i-start]=image;supports[i-start]=(alpha>0).astype('u1')
                    else:
                        delta=np.any(image!=baseline[i-start],axis=2);changed+=bool(delta.any());outside+=int((delta&~((alpha>0)|(supports[i-start]>0))).sum())
                        if delta.any():worst.append((int(delta.sum()),i))
                    lab=inner.worker.mouth_lab
                    if lab:
                        photo=lab.counts['photo_frames'];previous_interior=interior;interior=lab.counts['photographed_interior_frames']
                        if interior>previous_interior:interior_frames.append(i);cv2.imwrite(str(out/f'{name}-interior-{i}.jpg'),image)
                        if i==end-1:metadata['variants'][name]=lab.report()
                    ff.stdin.write(image.tobytes())
                    if i in (390,420,450):cv2.imwrite(str(out/f'{name}-frame-{i}.jpg'),image)
            finally:ff.stdin.close();ff.wait()
            if ff.returncode:raise RuntimeError('Video encoder failed')
            if name=='baseline':expected=hashes
            if name=='collect_only' and hashes!=expected:raise RuntimeError('All-off collection changed baseline pixels')
            if outside:raise RuntimeError(f'{name}: changed protected exterior pixels')
            row=metadata['variants'].setdefault(name,{})
            row['cost_guard_triggered']=bool(row.get('photo_cost_guard',{}).get('latched'))
            row.update(frames=end-start,replacement_frames=replaced,changed_frames=changed,protected_exterior_changes=outside,photo_frames=photo,photo_interior_frames=interior,interior_frame_indices=interior_frames,
                render_median_ms=float(np.median(costs)),render_p95_ms=float(np.percentile(costs,95)),raw_hashes=hashes,largest_changes=sorted(worst,reverse=True)[:3])
            print(name,dict(changed=changed,photos=photo,interior=interior,median_ms=round(float(np.median(costs)),2)),flush=True)
            # Same source audio for all variants. The gallery plays one shared track.
            (out/(name+'.mp4')).unlink(missing_ok=True);silent.rename(out/(name+'.mp4'))
        finally:
            if 'baseline' in locals():del baseline,supports
            close(c);del c,inner;cap.release();gc.collect();ctypes.CDLL(None).malloc_trim(0)
    audio=next((ROOT/'.run/reviews/ben2-appearance-20261226').glob('replay-fr-*.m4a'))
    subprocess.run(['ffmpeg','-v','error','-y','-threads','1','-i',str(audio),'-af','atrim=start=12:end=16,asetpts=PTS-STARTPTS','-c:a','aac','-b:a','128k',str(out/'audio.m4a')],check=True)
    (out/'report.json').write_text(json.dumps(metadata,indent=2))
    print('Comparison complete',out,flush=True)

if __name__=='__main__':main()
