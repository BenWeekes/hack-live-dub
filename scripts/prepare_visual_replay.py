"""Cache bounded, full-detection observations and PCM for a local A/B replay."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

import cv2
import numpy as np
from live_dub.passive_mouth import Landmarks

ROOT=Path(__file__).resolve().parents[1]


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(args):
    if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():raise SystemExit('Run inside mouth-live.slice')
    cache=args.cache.resolve()
    if ROOT/'.run' not in cache.parents:raise SystemExit('Keep observations in ignored .run storage')
    cache.mkdir(parents=True,exist_ok=True);cv2.setNumThreads(1)
    cap=cv2.VideoCapture(str(args.source))
    if (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))!=(640,360) or abs(cap.get(cv2.CAP_PROP_FPS)-30)>.01:
        raise SystemExit('Use a normalized full-frame 640x360, 30fps source')
    if not 1<=cap.get(cv2.CAP_PROP_FRAME_COUNT)<=1200:raise SystemExit('Use a source clip no longer than 40 seconds')
    def pcm(path):
        data=subprocess.check_output(['ffmpeg','-v','error','-threads','1','-i',str(path),'-vn','-ac','1','-ar','48000','-f','s16le','-'])
        return np.frombuffer(data,'<i2')
    source_audio=args.source_audio or args.source
    np.save(cache/'source-audio.npy',pcm(source_audio));np.save(cache/'dub-audio.npy',pcm(args.translated))
    tracker=Landmarks(args.landmarks,delegate=args.delegate);points=[]
    try:
        while True:
            ok,frame=cap.read()
            if not ok:break
            focused=cv2.resize(frame[36:252,128:512],(480,270))
            p=tracker.detect(focused,round(len(points)*1000/30))
            points.append(p if p is not None else np.full((468,2),np.nan))
    finally:cap.release();tracker.close()
    np.save(cache/'landmarks.npy',np.array(points,dtype='f4'))
    manifest=dict(source_video_sha256=digest(args.source),source_audio_origin_sha256=digest(source_audio),
        translated_origin_sha256=digest(args.translated),landmark_task_sha256=digest(args.landmarks),delegate=args.delegate,
        processing_region=[.2,.1,.6,.6],processing_size=[480,270],frames=len(points),
        files={name:digest(cache/name) for name in ['source-audio.npy','dub-audio.npy','landmarks.npy']})
    (cache/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print('Prepared',len(points),'source observations')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,required=True);p.add_argument('--source-audio',type=Path)
    p.add_argument('--translated',type=Path,required=True);p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--landmarks',type=Path,default=ROOT/'.models/face_landmarker.task');p.add_argument('--delegate',choices=['cpu','gpu'],default='gpu')
    prepare(p.parse_args())
