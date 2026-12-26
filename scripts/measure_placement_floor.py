"""Known in-plane image warps; not a test of natural head turns or live capacity."""
import argparse
from collections import deque
import json
from pathlib import Path
import subprocess

import cv2
import numpy as np
from live_dub.passive_mouth import Landmarks,PassiveMouth,balanced_similarity,ANCHORS
from live_dub.current_observation import current_landmarks

ROOT=Path(__file__).resolve().parents[1]


def run(args):
    if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():raise SystemExit('Use mouth-live.slice')
    out=args.out.resolve()
    if ROOT/'.run/reviews' not in out.parents:raise SystemExit('Use ignored review storage')
    out.mkdir(parents=True,exist_ok=True);cv2.setNumThreads(1)
    cap=cv2.VideoCapture(str(args.source));ok,scene=cap.read();cap.release()
    if not ok or scene.shape[:2]!=(360,640):raise ValueError('Use normalized full scene')
    image=cv2.resize(scene[36:252,128:512],(480,270))
    tracker=Landmarks(ROOT/'.models/face_landmarker.task',delegate='gpu')
    encoder=subprocess.Popen(['ffmpeg','-v','error','-y','-threads','1','-f','rawvideo','-pix_fmt','bgr24','-s','480x270','-r','30','-i','pipe:0','-an','-c:v','libx264','-threads','1','-preset','ultrafast','-crf','18','-movflags','+faststart',str(out/'placement-floor.mp4')],stdin=subprocess.PIPE)
    refs=deque(maxlen=3);rows=[]
    try:
        neutral=tracker.detect(image,0)
        if neutral is None:raise ValueError('No initial face')
        worker=PassiveMouth.__new__(PassiveMouth);worker.shape=worker.reference=neutral
        worker.samples=8;worker.jaw_correction=True;worker.rigid_size_gate=True
        for i in range(150):
            t=i/30
            if i<30:dx=.35*np.sin(i/4);dy=.25*np.sin(i/6);angle=0;scale=1
            else:
                u=(i-30)/30;dx=8*np.sin(u*1.8);dy=3*np.sin(u*1.3)
                angle=2*np.sin(u*1.1);scale=1+.015*np.sin(u*1.5)
            truth=cv2.getRotationMatrix2D((240,135),angle,scale);truth[:,2]+=[dx,dy]
            current=cv2.warpAffine(image,truth,(480,270),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)
            direct=tracker.detect(current,round((i+1)*1000/30)) if i%3==0 else None
            points,flow,attempts=current_landmarks(current,direct,((a,p) for a,p in reversed(refs)),worker.accepts_observation)
            if direct is not None:refs.append((current.copy(),direct.copy()))
            expected=cv2.transform(neutral[ANCHORS][None],truth)[0]
            row=dict(frame=i,phase='subpixel' if i<30 else 'pan_scale_roll',kind='missing' if points is None else 'flow' if flow else 'exact',pose_bucket=int((i*1000/30)//50),known_transform=truth.tolist())
            if points is not None:
                estimated=balanced_similarity(neutral,points)
                predicted=cv2.transform(neutral[ANCHORS][None],estimated)[0]
                error=np.linalg.norm(predicted-expected,axis=1)*.8
                mouth_ids=[61,291,13,14,0,17]
                expected_mouth=cv2.transform(neutral[mouth_ids][None],truth)[0]
                estimated_mouth=cv2.transform(neutral[mouth_ids][None],estimated)[0]
                mouth_error=np.linalg.norm(expected_mouth-estimated_mouth,axis=1)*.8
                row.update(estimated_transform=estimated.tolist(),mean_anchor_error_full_frame_px=float(error.mean()),p95_anchor_error_full_frame_px=float(np.percentile(error,95)))
                row['mean_mouth_error_full_frame_px']=float(mouth_error.mean())
                for a,b in zip(expected,predicted):
                    cv2.circle(current,tuple(np.rint(a).astype(int)),2,(0,220,255),-1)
                    cv2.circle(current,tuple(np.rint(b).astype(int)),1,(30,240,30),-1)
            cv2.putText(current,'Synthetic in-plane warp: yellow known / green tracked',(8,18),cv2.FONT_HERSHEY_SIMPLEX,.40,(255,255,255),1)
            cv2.putText(current,f'{row["phase"]} | {row["kind"]} | frame {i}',(8,255),cv2.FONT_HERSHEY_SIMPLEX,.45,(255,255,255),1)
            encoder.stdin.write(current.tobytes());rows.append(row)
    finally:
        tracker.close();encoder.stdin.close();encoder.wait()
    if encoder.returncode:raise RuntimeError('Encoder failed')
    summary={}
    for phase in ('subpixel','pan_scale_roll'):
        for kind in ('exact','flow'):
            values=[r['mean_anchor_error_full_frame_px'] for r in rows if r['phase']==phase and r['kind']==kind]
            mouth_values=[r['mean_mouth_error_full_frame_px'] for r in rows if r['phase']==phase and r['kind']==kind]
            if values:summary[phase+'_'+kind]=dict(frames=len(values),mean=float(np.mean(values)),p95=float(np.percentile(values,95)),maximum=float(max(values)),mouth_p95=float(np.percentile(mouth_values,95)))
    result=dict(kind='synthetic 2D warp measurement floor; no natural 3D-head robustness or latency claim',
                truth='known image similarity applied to a supplied source still; reference anchors come from the first detection',
                missing=sum(r['kind']=='missing' for r in rows),summary=summary,rows=rows)
    (out/'placement-floor.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(summary,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True);parser.add_argument('--out',type=Path,required=True);run(parser.parse_args())
