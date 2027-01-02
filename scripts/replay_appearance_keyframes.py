"""Explicit frozen-geometry appearance-keyframe/lighting review; no live provider calls."""
import argparse,hashlib,json,os,re,shutil,subprocess
from collections import Counter
from pathlib import Path
import cv2,numpy as np
from live_dub.passive_mouth import PassiveCompositor,compact_capture,native_calibration_source
from live_dub.face_reference import uv_screen_table
from live_dub.face_warp import neck_controls
from live_dub.calibration_samples import extend_capture_edges
from live_dub.appearance_keyframes import AppearanceKeyframes,SceneLightWatch,appearance_state,refinement_weights,bounded_refinement,contour_support,eligibility_feather
ROOT=Path(__file__).resolve().parents[1]
W,H,FPS,START,END=540,960,30,540,1200


def sha(data):return hashlib.sha256(data).hexdigest()
def ff(args):subprocess.run(['ffmpeg','-v','error','-y','-threads','1',*map(str,args)],check=True)
def changed_light(frame,i,controlled):
    if not controlled or not 690<=i<990:return frame
    f=frame.astype('f4')/255
    linear=np.where(f<=.04045,f/12.92,((f+.055)/1.055)**2.4)
    linear*=np.array([.66,.76,.86],'f4')
    return np.uint8(np.clip(np.where(linear<=.0031308,linear*12.92,1.055*linear**(1/2.4)-.055)*255,0,255))
def skin_mask(worker):
    ys,xs,screen=uv_screen_table(worker.renderer,worker.atlas_size,depth_test=False)
    center=(worker.reference[0]+worker.reference[17])/2;width=np.linalg.norm(worker.reference[61]-worker.reference[291])
    outside=((abs(screen[:,0]-center[0])>width*.8)|(screen[:,1]>center[1]+width*.65))&(screen[:,1]>=min(worker.reference[234,1],worker.reference[454,1])-width*.15)
    mask=np.zeros(worker.count.shape,'u1');mask[ys[outside],xs[outside]]=1
    return mask.astype(bool)
def apply_values(worker,mask,values):
    cached=worker.pose_cache;worker.texture[mask]=values;worker.upload_calibration_texture()
    if cached:
        worker.renderer.submit(cached[1]);image,_,_=worker.renderer.collect()
        worker.pose_cache=(cached[0],cached[1],image,cached[3])
def previews(worker,mask,values,native,points,root,prefix):
    actual=worker.texture[mask].copy();cached=worker.pose_cache
    try:
        worker.texture[mask]=values;worker.upload_calibration_texture();worker.renderer.submit(np.zeros(15,'f4'));image,_,_=worker.renderer.collect()
        p=worker.reference;width=np.linalg.norm(p[61]-p[291]);cx=(p[61,0]+p[291,0])/2
        x0,x1=max(0,round(cx-width)),min(512,round(cx+width));y0,y1=max(0,round(p[2,1]-width*.1)),min(512,round(p[152,1]+width*.2))
        cv2.imwrite(str(root/(prefix+'-material.jpg')),cv2.resize(image[y0:y1,x0:x1],(256,256)))
    finally:
        worker.texture[mask]=actual;worker.upload_calibration_texture()
        if cached:worker.renderer.submit(cached[1]);worker.renderer.collect()
        worker.pose_cache=cached
    width=np.linalg.norm(points[61]-points[291]);low=np.floor([min(points[234,0],points[454,0]),points[2,1]-width*.1]).astype(int)*2
    high=np.ceil([max(points[234,0],points[454,0]),points[152,1]+width*.2]).astype(int)*2
    low=np.maximum(low,0);high=np.minimum(high,[native.shape[1],native.shape[0]])
    cv2.imwrite(str(root/(prefix+'-source.jpg')),cv2.resize(native[low[1]:high[1],low[0]:high[0]],(256,256)))
def safe_state(state):
    return {k:(v.tolist() if isinstance(v,np.ndarray) else v) for k,v in state.items()}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--cache',type=Path,required=True);parser.add_argument('--previous',type=Path,required=True);parser.add_argument('--out',type=Path,required=True);parser.add_argument('--software',action='store_true');parser.add_argument('--references',type=Path);args=parser.parse_args()
    if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():raise SystemExit('Run inside mouth-live.slice')
    cache,old,out=args.cache.resolve(),args.previous.resolve(),args.out.resolve()
    if ROOT/'.run' not in cache.parents or any(ROOT/'.run/reviews' not in q.parents for q in (old,out)):raise SystemExit('Use private runtime/review storage')
    if out.exists():raise SystemExit('Preserve completed trials; use a new output path')
    manifest=json.loads((cache/'manifest.json').read_text());old_report=json.loads((old/'report.json').read_text())
    if not old_report.get('verified'):raise SystemExit('Use a verified frozen reference')
    if set(manifest['files'])!={'native.mp4','source16.pcm','dub.pcm','points.npy','poses.npy','calibration.json'}:raise SystemExit('Incomplete source cache')
    for name,digest in manifest['files'].items():
        if sha((cache/name).read_bytes())!=digest:raise SystemExit('Source cache integrity mismatch')
    if sha((ROOT/'.models/face_landmarker.task').read_bytes())!=manifest['landmarks_sha256']:raise SystemExit('Landmark model changed')
    pipeline=sha(b''.join((ROOT/name).read_bytes() for name in ('live_dub/render_config.json','live_dub/mixer.py','live_dub/continuity.py')))
    if pipeline!=manifest['pose_pipeline_sha256']:raise SystemExit('Pose pipeline changed')
    prior=old_report.get('previous','')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',prior):raise SystemExit('Missing source reference binding')
    original_report=json.loads((old.parent/prior/'report.json').read_text())
    if original_report['normalized_source_sha256']!=manifest['files']['native.mp4']:raise SystemExit('Accepted source video changed')
    points=np.load(cache/'points.npy');poses=np.load(cache/'poses.npy');audio=np.fromfile(cache/'source16.pcm','<i2').astype('f4');calibration=old_report['calibration_frames']
    if points.shape!=(1200,468,2) or poses.shape!=(1200,15) or max(calibration)>=START:raise SystemExit('Unexpected fixture')
    if old_report['input_pose_sha256']!=sha(poses[600:990].tobytes()) or old_report['body_pcm_sha256']!=sha((cache/'dub.pcm').read_bytes()[600*3200:990*3200]):raise SystemExit('Frozen input binding mismatch')
    out.mkdir(mode=0o700);cv2.setNumThreads(1)
    report=dict(verified=False,software=args.software,start_source_seconds=START/FPS,duration_seconds=(END-START)/FPS,fps=FPS,source_sha256=manifest['files']['native.mp4'],pose_sha256=sha(poses[START:END].tobytes()),variants={})
    if args.references:
        reference=args.references.resolve()
        if ROOT/'.run/reviews' not in reference.parents:raise SystemExit('Use review reference storage')
        saved=json.loads((reference/'report.json').read_text())
        if not saved.get('verified') or saved['source_sha256']!=report['source_sha256'] or saved['pose_sha256']!=report['pose_sha256'] or saved['software']!=args.software:raise SystemExit('Reference control binding mismatch')
        for name in ('natural_fixed','light_fixed'):
            row=saved['variants'][name]
            if row['adapt'] or row['collect']:raise SystemExit('Reference is not a frozen control')
            folder=out/('.raw-'+name);folder.mkdir()
            for i,digest in enumerate(row['raw_hashes']):
                source=reference/('.raw-'+name)/f'{i:04}.png'
                if sha(cv2.imread(str(source)).tobytes())!=digest:raise SystemExit('Reference raw frame changed')
                os.link(source,folder/source.name)
            for sample in row['captures']:
                for suffix in ('source','material'):shutil.copy2(reference/(sample['prefix']+'-'+suffix+'.jpg'),out/(sample['prefix']+'-'+suffix+'.jpg'))
            report['variants'][name]=row
        report['reused_frozen_controls']=reference.name
    pcm=(cache/'dub.pcm').read_bytes()[START*3200:END*3200];(out/'audio.pcm').write_bytes(pcm)
    ff(['-f','s16le','-ar','48000','-ac','1','-i',out/'audio.pcm','-c:a','aac','-b:a','160k',out/'common.m4a'])
    for name,controlled,collect,adapt in [('natural_fixed',False,False,False),('natural_collect',False,True,False),('natural_adaptive',False,True,True),('light_fixed',True,False,False),('light_adaptive',True,True,True)]:
        if name in report['variants']:continue
        print('Start',name,flush=True);folder=out/('.raw-'+name);folder.mkdir();cv2.setRNGSeed(0)
        cap=cv2.VideoCapture(str(cache/'native.mp4'));cap.set(cv2.CAP_PROP_N_THREADS,1)
        compositor=PassiveCompositor(ROOT/'.models/face_landmarker.task',W,H,FPS,jaw_correction=True,steady=True,local_mouth_skin=True,direct_mouth_sampling=True,analytic_jaw=True,deferred_calibration=True,adaptive_mouth_mask=True)
        worker=compositor.worker
        backend=worker.renderer.ctx.info['GL_RENDERER']
        if args.software and 'llvmpipe' not in backend.lower():
            cap.release();compositor.close();raise RuntimeError('Software trial requires explicit llvmpipe context')
        worker.pose_period_ms=50;worker.current_face_boundary=True
        bank=mask=seed=identity=protected=spatial_weights=None;watch=SceneLightWatch();rows=[];captures=[];raw_hashes=[];pose_hashes=[];geometry_hashes=[];reference_diff=[];last_capture=-1e9;stable_since=None;previous_state=None;rejects=Counter();capture_attempts=0;commits=0
        try:
            for i in range(END):
                ok,native=cap.read()
                if not ok:raise RuntimeError('Source ended early')
                native=changed_light(native,i,controlled);frame=cv2.resize(native,(W,H),interpolation=cv2.INTER_AREA);ms=i*1000/FPS
                if i in calibration:
                    worker.prepared_observation=(round(ms),points[i]);worker.render(frame,np.zeros(15,'f4'),round(ms),output_ms=400+ms,allow_hold=False)
                    if i==calibration[-1]:
                        if worker.samples!=8:raise RuntimeError('Quiet calibration failed')
                        edge_mask=skin_mask(worker);worker.texture[:],_=extend_capture_edges(worker.texture,worker.count,edge_mask);worker.upload_calibration_texture();worker.pose_cache=None
                        ys,xs,screen=uv_screen_table(worker.renderer,worker.atlas_size)
                        if np.any(refinement_weights(worker.reference,worker.reference[[0,17,13,14,61,291,152]])>0):raise RuntimeError('Protected landmark has refinement influence')
                        spatial_weights=np.zeros(worker.count.shape,'f4');spatial_weights[ys,xs]=refinement_weights(worker.reference,screen)
                        spatial_weights*=eligibility_feather(worker.count>0)
                        mask=(spatial_weights>0)&(worker.count>0)
                        if mask.sum()<1024:raise RuntimeError('Insufficient observed skin support')
                        seed=worker.texture.copy();protected=sha(seed[~mask].tobytes());identity=sha(worker.shape.tobytes())
                        state=appearance_state(frame,points[i]);bank=AppearanceKeyframes(seed[mask],state,i,ms,worker.identity_revision)
                        previews(worker,mask,seed[mask],native,points[i],out,name+'-key-1')
                        captures.append(dict(id=1,seq=i,source_ms=ms,state=safe_state(state),prefix=name+'-key-1',kind='seed',changed_skin_texels=0))
                if i<START:continue
                state=appearance_state(frame,points[i]);illumination=watch.observe(state,ms)
                if adapt:
                    values=bank.step(state,i,ms)
                    if values is not None:
                        apply_values(worker,mask,values);commits+=1
                        if sha(worker.texture[~mask].tobytes())!=protected:raise RuntimeError('Protected mouth material changed')
                worker.prepared_observation=(round(ms),points[i]);image,status=worker.render(frame,poses[i],round(ms),output_ms=400+ms,allow_hold=False)
                support=worker.composite_support if status.get('mouth_replaced') else np.zeros((H,W),'f4')
                if np.any(np.any(image!=frame,axis=2)&(support<=0)):raise RuntimeError('Protected video pixels changed')
                key=sha(image.tobytes());raw_hashes.append(key)
                if name=='natural_fixed' and 600<=i<990:
                    accepted=cv2.imread(str(old/'.raw-edge'/f'{i-600:04}.png'))
                    diff=abs(image.astype('f4')-accepted.astype('f4'))
                    cx,cy=np.rint((points[i,13]+points[i,14])/2).astype(int)
                    reference_diff.append(dict(source_frame=i,mean=float(diff.mean()),mouth_mean=float(diff[max(0,cy-60):cy+80,max(0,cx-90):cx+90].mean()),raw_equal=key==sha(accepted.tobytes())))
                    expected=old_report['variants']['edge']['states'][i-600].get('mouth_replaced',False)
                    if bool(status.get('mouth_replaced'))!=bool(expected):raise RuntimeError('Software changed accepted reference coverage')
                    if args.software and (reference_diff[-1]['mean']>.10 or reference_diff[-1]['mouth_mean']>.75):raise RuntimeError('Software differs too much from accepted reference')
                    if not args.software and not reference_diff[-1]['raw_equal']:raise RuntimeError('Frozen revised mesh regressed')
                if name=='natural_collect' and key!=report['variants']['natural_fixed']['raw_hashes'][i-START]:raise RuntimeError('Collection altered the frozen output')
                pose_hashes.append(sha(worker.pose_cache[1].tobytes()) if worker.pose_cache else None)
                cv2.imwrite(str(folder/f'{i-START:04}.png'),image,[cv2.IMWRITE_PNG_COMPRESSION,1])
                bank.note_rendered_source(i,ms)
                geometry_hashes.append(sha(json.dumps({key:status.get(key) for key in ('rigid_transform','jaw_max_displacement_px','size_gate_width','samples')},sort_keys=True).encode()+np.asarray(support,'f4').tobytes()))
                snapshot=dict(time=(i-START)/FPS,source_ms=ms,seq=i,rendered=bool(status.get('mouth_replaced')),render_reason=status.get('reason'),view=safe_state(state) if state is not None else None,lighting=illumination,**bank.report())
                rows.append(snapshot)
                # Observations occur AFTER this source frame renders; selection uses only seq<i.
                lo=max(0,round(ms*16)-4000);hi=round(ms*16);quiet=hi-lo==4000 and np.sqrt(np.mean(audio[lo:hi]**2))<160
                good=collect and quiet and state is not None and state['gap']<.045 and status.get('mouth_replaced')
                if good and previous_state is not None:
                    good=abs(state['yaw']-previous_state['yaw'])<.012 and abs(state['pitch']-previous_state['pitch'])<.015
                if good:
                    if stable_since is None:stable_since=ms
                else:stable_since=None
                previous_state=state
                if not collect:continue
                if stable_since is None or ms-stable_since<250:rejects['waiting for quiet stable closure']+=1;continue
                if ms-last_capture<1000:continue
                last_capture=ms;capture_attempts+=1
                projected=worker.atlas_map.apply(neck_controls(points[i]));_,native_projected=native_calibration_source(frame,projected,native,.5)
                eligible=worker.atlas_map.valid&(native_projected[:,0]>=0)&(native_projected[:,0]<native.shape[1]-1)&(native_projected[:,1]>=0)&(native_projected[:,1]<native.shape[0]-1)&mask[worker.ys,worker.xs]
                visible=contour_support(points[i],projected)
                eligible&=visible>0
                allowed=worker.atlas_map.valid&mask[worker.ys,worker.xs]
                importance=spatial_weights[worker.ys,worker.xs]
                coverage=float(importance[eligible].sum()/max(float(importance[allowed].sum()),1e-6))
                if eligible.sum()<1024 or coverage<.80:rejects['insufficient weighted skin coverage']+=1;continue
                sample=compact_capture(native,native_projected)
                if np.mean((sample[eligible]<4)|(sample[eligible]>250))>.10:rejects['clipped source colour']+=1;continue
                candidate=seed.copy();candidate[worker.ys[eligible],worker.xs[eligible]]=sample[eligible]
                visibility=np.zeros(worker.count.shape,'f4');visibility[worker.ys[eligible],worker.xs[eligible]]=visible[eligible]
                valid_uv=np.zeros(worker.count.shape,'u1');valid_uv[worker.ys[eligible],worker.xs[eligible]]=1
                capture_weights=spatial_weights*visibility*eligibility_feather(valid_uv)
                extension=dict(dynamic_extrapolation=False,visible_samples=int(eligible.sum()),weighted_coverage=coverage)
                gray=cv2.cvtColor(native,cv2.COLOR_BGR2GRAY);center=(points[i,13]+points[i,14]);width=state['width']*2
                x,y=np.rint(center).astype(int);crop=gray[max(0,round(y-width*.5)):round(y+width*.5),max(0,round(x-width)):round(x+width)]
                quality=float(np.mean(abs(np.diff(crop.astype('f4'),axis=1))))
                refined=bounded_refinement(seed[mask],candidate[mask],capture_weights[mask])
                entry=bank.capture(refined,state,i,ms,quality,worker.identity_revision)
                if entry:
                    prefix=name+f'-key-{entry["id"]}';previews(worker,mask,entry['values'],native,points[i],out,prefix)
                    captures.append(dict(id=entry['id'],seq=i,source_ms=ms,state=safe_state(state),prefix=prefix,kind='captured',changed_skin_texels=int(np.any(refined!=seed[mask],axis=1).sum()),maximum_channel_delta=float(np.max(abs(refined-seed[mask]))),extension=extension))
            if sha(worker.shape.tobytes())!=identity:raise RuntimeError('Identity geometry changed')
            if sha(worker.texture[~mask].tobytes())!=protected:raise RuntimeError('Protected core changed')
            if collect:
                baseline=report['variants']['light_fixed' if controlled else 'natural_fixed']
                if pose_hashes!=baseline['pose_hashes'] or geometry_hashes!=baseline['geometry_hashes']:raise RuntimeError('Material changed articulation/placement/support')
        finally:cap.release();compositor.close()
        report['variants'][name]=dict(backend=backend,accepted_reference_difference=reference_diff,controlled=controlled,collect=collect,adapt=adapt,rendered=sum(r['rendered'] for r in rows),frames=len(rows),commits=commits,capture_attempts=capture_attempts,captures=captures,rows=rows,raw_hashes=raw_hashes,pose_hashes=pose_hashes,geometry_hashes=geometry_hashes,identity_sha256=identity,protected_core_sha256=protected,scene_events=list(watch.events),rejected=dict(rejects))
        (out/'report.json').write_text(json.dumps(report,indent=2));print('Complete',name,'captures',len(captures),'commits',commits,'scene events',len(watch.events),flush=True)
    if len({v['identity_sha256'] for v in report['variants'].values()})!=1:raise RuntimeError('Mode changed geometry')
    (out/'report.json').write_text(json.dumps(report,indent=2));print('Keyframe renders complete',flush=True)


if __name__=='__main__':main()
