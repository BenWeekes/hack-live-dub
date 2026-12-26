"""Measure quiet/closed opportunities and baseline exterior error without learning.

This measures photometric mismatch, not realism, segmentation or lip-sync quality.
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from live_dub.progressive_appearance import to_linear
from live_dub.source_activity import SourceQuietTimeline
from live_dub.replay_evidence import verify_source,digest,region_masks

ROOT=Path(__file__).resolve().parents[1]


def measure(args):
    if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():raise SystemExit('Use mouth-live.slice')
    out=args.out.resolve()
    if ROOT/'.run/reviews' not in out.parents:raise SystemExit('Use ignored review storage')
    out.mkdir(parents=True,exist_ok=True);cv2.setNumThreads(1)
    report=json.loads(args.report.read_text());verify_source(report,args.source)
    manifest=json.loads((args.cache/'manifest.json').read_text())
    for name in ['landmarks.npy','source-audio.npy']:
        if digest(args.cache/name)!=manifest['files'][name]:raise ValueError('Cache evidence mismatch')
    if digest(args.cache/'landmarks.npy')!=report['source_observations_sha256']:raise ValueError('Observation/replay mismatch')
    p=np.load(args.cache/'landmarks.npy');audio=np.load(args.cache/'source-audio.npy')
    timeline=SourceQuietTimeline(history_seconds=40)
    for start in range(0,len(audio),480):timeline.add(start,audio[start:start+480].astype('<i2').tobytes())
    rows=[];active=[];windows=[];contexts={'quiet':0,'speech':0,'unknown':0}
    source=cv2.VideoCapture(str(args.source));baseline=cv2.VideoCapture(str(args.baseline))
    if int(source.get(cv2.CAP_PROP_FRAME_COUNT))!=len(p) or int(baseline.get(cv2.CAP_PROP_FRAME_COUNT))!=len(report['rows']):
        raise ValueError('Source/baseline frame counts do not match evidence')
    for i,points in enumerate(p):
        ok,a=source.read();okb,b=baseline.read()
        if not ok or not okb:raise ValueError('Incomplete matched source/baseline')
        if a.shape!=b.shape or a.shape[:2]!=(360,640) or report['rows'][i]['source_frame']!=i:raise ValueError('Replay frame mapping mismatch')
        width=float(np.linalg.norm(points[61]-points[291]));gap=float(np.linalg.norm(points[13]-points[14])/max(width,1))
        quiet=timeline.quiet(i*1600)
        contexts[{True:'quiet',False:'speech',None:'unknown'}[quiet]]+=1
        opportunity=quiet is True and gap<.06 and np.isfinite(points).all()
        if opportunity:active.append(i)
        elif active:
            windows.append(active);active=[]
        if not opportunity or not report['rows'][i]['mouth_replaced']:continue
        # Map focused processing points back to the unchanged full source scene.
        points=points*.8+[128,36]
        regions={}
        for name,valid in region_masks(points,a.shape).items():
            if not valid.any():raise ValueError('Empty diagnostic region')
            regions[name]=dict(pixels=int(valid.sum()),mean_abs_srgb=float(np.abs(a[valid].astype('f4')-b[valid]).mean()),
                               mean_abs_linear=float(np.abs(to_linear(a[valid])-to_linear(b[valid])).mean()),
                               opaque_composite_fraction=report['rows'][i].get('region_opaque_fraction',{}).get(name))
        rows.append(dict(frame=i,source_seconds=i/30,source_gap_ratio=gap,regions=regions))
    if active:windows.append(active)
    source.release();baseline.release()
    sustained=[w for w in windows if len(w)>=8]
    independent=[]
    for window in sustained:
        if not independent or window[0]-independent[-1][-1]>30:independent.append(window)
    if contexts['quiet']+contexts['speech']==0:raise ValueError('No known source-audio context')
    result=dict(kind='photometric diagnostic, not perceptual improvement',source_sha256=report['source_video_sha256'],quiet_context_counts=contexts,
                quiet_closed_windows=[dict(start_frame=w[0],end_frame=w[-1],duration_seconds=len(w)/30) for w in windows],
                sustained_windows=len(sustained),independent_sustained_windows=len(independent),held_out_progression_feasible=len(independent)>=4,
                evaluation='A useful split requires at least four sustained windows more than one second apart; do not relax gates to manufacture them',rows=rows)
    (out/'headroom.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True);parser.add_argument('--baseline',type=Path,required=True)
    parser.add_argument('--report',type=Path,required=True);parser.add_argument('--cache',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True);measure(parser.parse_args())
