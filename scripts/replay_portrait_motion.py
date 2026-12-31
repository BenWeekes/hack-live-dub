"""Opt-in quiet-neutral/current-outline comparison against a preserved portrait trial.

No provider calls or live configuration changes. All media work joins mouth-live.slice.
"""
import argparse,hashlib,html,json,subprocess
from collections import Counter
from pathlib import Path
import cv2,numpy as np
from live_dub.calibration_samples import quiet_neutral_samples,extend_capture_edges
from live_dub.passive_mouth import PassiveCompositor
from live_dub.face_warp import current_lower_support
from live_dub.face_reference import uv_screen_table

ROOT=Path(__file__).resolve().parents[1]
FPS,W,H,START,END=30,540,960,600,990


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def ff(args):subprocess.run(['ffmpeg','-v','error','-y','-threads','1',*args],check=True)
def encoder(path,size,audio=None):
    args=['ffmpeg','-v','error','-y','-threads','1','-f','rawvideo','-pix_fmt','bgr24','-s',f'{size[0]}x{size[1]}','-r','30','-i','pipe:0']
    if audio:args+=['-i',str(audio),'-map','0:v:0','-map','1:a:0','-c:a','copy']
    args+=['-c:v','libx264','-threads','1','-preset','ultrafast','-crf','15','-pix_fmt','yuv420p','-t','13','-movflags','+faststart',str(path)]
    return subprocess.Popen(args,stdin=subprocess.PIPE)
def stop(process):
    if process and process.poll() is None:
        try:process.stdin.close()
        except (BrokenPipeError,ValueError):pass
        process.terminate();process.wait()
def finish(process):
    process.stdin.close();process.wait()
    if process.returncode:raise RuntimeError('Video encoding failed')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--cache',type=Path,required=True);p.add_argument('--previous',type=Path,required=True);p.add_argument('--out',type=Path,required=True);args=p.parse_args()
    if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():raise SystemExit('Run inside mouth-live.slice')
    cache,previous,out=(getattr(args,key).resolve() for key in ('cache','previous','out'))
    if ROOT/'.run' not in cache.parents or any(ROOT/'.run/reviews' not in x.parents for x in (previous,out)):raise SystemExit('Use private runtime caches and review storage')
    if out.exists():raise SystemExit('Preserve earlier trials: choose a new output directory')
    manifest=json.loads((cache/'manifest.json').read_text());old=json.loads((previous/'report.json').read_text())
    if set(manifest['files'])!={'native.mp4','points.npy','poses.npy','dub.pcm','source16.pcm','calibration.json'}:raise SystemExit('Incomplete portrait cache')
    for name,value in manifest['files'].items():
        if name not in ('native.mp4','points.npy','poses.npy','dub.pcm','source16.pcm','calibration.json') or digest(cache/name)!=value:raise SystemExit('Portrait cache integrity mismatch')
    pipeline=hashlib.sha256(b''.join((ROOT/name).read_bytes() for name in ('live_dub/render_config.json','live_dub/mixer.py','live_dub/continuity.py'))).hexdigest()
    if manifest['pose_pipeline_sha256']!=pipeline or digest(ROOT/'.models/face_landmarker.task')!=manifest['landmarks_sha256']:raise SystemExit('Pose pipeline or tracker changed')
    points=np.load(cache/'points.npy');poses=np.load(cache/'poses.npy');pcm=(cache/'dub.pcm').read_bytes()[START*3200:END*3200]
    if points.shape!=(1200,468,2) or poses.shape!=(1200,15) or manifest['language']!='fr':raise SystemExit('Unexpected portrait fixture')
    if old['input_pose_sha256']!=hashlib.sha256(poses[START:END].tobytes()).hexdigest() or old['body_pcm_sha256']!=hashlib.sha256(pcm).hexdigest() or old['normalized_source_sha256']!=manifest['files']['native.mp4']:raise SystemExit('Previous comparison has different source/audio/poses')
    selection=quiet_neutral_samples(points,np.fromfile(cache/'source16.pcm','<i2'),return_report=True);selected=selection['frames']
    out.mkdir(mode=0o700);cv2.setNumThreads(1);report=dict(verified=False,calibration_frames=selected,selection=selection,evidence_before_seconds=18,evaluation_seconds=[20,33],input_pose_sha256=old['input_pose_sha256'],body_pcm_sha256=old['body_pcm_sha256'],variants={},previous=previous.name)
    for name,boundary,edge in [('initial',False,False),('neutral',False,False),('boundary',True,False),('edge',True,True)]:
        calibration=json.loads((cache/'calibration.json').read_text()) if name=='initial' else selected
        folder=out/('.raw-'+name);folder.mkdir();rows=[];cv2.setRNGSeed(0);cap=cv2.VideoCapture(str(cache/'native.mp4'));cap.set(cv2.CAP_PROP_N_THREADS,1)
        inner=PassiveCompositor(ROOT/'.models/face_landmarker.task',W,H,FPS,jaw_correction=True,steady=True,local_mouth_skin=True,direct_mouth_sampling=True,analytic_jaw=True,deferred_calibration=True,adaptive_mouth_mask=True)
        worker=inner.worker;worker.pose_period_ms=50;worker.current_face_boundary=boundary;exterior_changes=[0]
        def draw(i,native,values):
            frame=cv2.resize(native,(W,H),interpolation=cv2.INTER_AREA);ms=round(i*1000/FPS);worker.prepared_observation=(ms,points[i]);image,state=worker.render(frame,values,ms,output_ms=400+i*1000/FPS,allow_hold=False)
            support=worker.composite_support if state.get('mouth_replaced') else np.zeros((H,W),'f4')
            changed=int(np.count_nonzero(np.any(image!=frame,axis=2)&(support<=0)))
            if i>=START:exterior_changes[0]+=changed
            if changed:raise RuntimeError('Pixels outside generated/jaw support changed')
            return image,state
        try:
            edge_report={};identity=material=None;boundary_checks=[0]
            for i in range(END):
                ok,native=cap.read()
                if not ok:raise RuntimeError('Source ended early')
                if i in calibration:
                    draw(i,native,np.zeros(15,'f4'))
                    if i==calibration[-1]:
                        if worker.samples!=8:raise RuntimeError('Quiet closed observations did not calibrate')
                        if edge:
                            ys,xs,screen=uv_screen_table(worker.renderer,worker.atlas_size,depth_test=False)
                            center=(worker.reference[0]+worker.reference[17])/2;mouth_width=np.linalg.norm(worker.reference[61]-worker.reference[291])
                            exterior=((abs(screen[:,0]-center[0])>mouth_width*.8)|(screen[:,1]>center[1]+mouth_width*.65))&(screen[:,1]>=min(worker.reference[234,1],worker.reference[454,1])-mouth_width*.15)
                            skin_mask=np.zeros(worker.count.shape,'u1');skin_mask[ys[exterior],xs[exterior]]=1
                            worker.texture[:],edge_report=extend_capture_edges(worker.texture,worker.count,skin_mask)
                            worker.upload_calibration_texture()
                            worker.pose_cache=None
                        identity=digest_bytes(worker.shape.tobytes());material=digest_bytes(worker.texture.tobytes())
                        if boundary:
                            composite=worker.patch.composite
                            def checked_composite(*pos,**kw):
                                image,state=composite(*pos,**kw)
                                if state.get('mouth_replaced'):
                                    limit=current_lower_support(kw['boundary_landmarks'],pos[0].shape)
                                    if np.any(worker.patch.last_alpha>limit):raise RuntimeError('Current boundary was lost during localized compositing')
                                    if i>=START:boundary_checks[0]+=1
                                return image,state
                            worker.patch.composite=checked_composite
                if i<540:continue
                image,state=draw(i,native,poses[i])
                if i>=START:
                    if name=='initial' and digest_bytes(image.tobytes())!=old['variants']['baseline']['raw_hashes'][i-START]:raise RuntimeError('Same-harness initial reference changed preserved baseline pixels')
                    rows.append(dict(frame=i,t=(i-START)/FPS,**state));cv2.imwrite(str(folder/f'{i-START:04}.png'),image,[cv2.IMWRITE_PNG_COMPRESSION,1])
            if material!=digest_bytes(worker.texture.tobytes()):raise RuntimeError('Evaluation changed frozen material')
            if identity!=digest_bytes(worker.shape.tobytes()):raise RuntimeError('Evaluation changed calibrated identity')
        finally:cap.release();inner.close()
        report['variants'][name]=dict(replaced=sum(bool(q.get('mouth_replaced')) for q in rows),replaced_6_to_8=sum(bool(q.get('mouth_replaced')) for q in rows[180:240]),reasons=dict(Counter(q.get('reason','generated') for q in rows)),states=rows,protected_exterior_changes=exterior_changes[0],identity_sha256=identity,material_sha256=material,edge_extension=edge_report,boundary_asserted_frames=boundary_checks[0])
        (out/'report.json').write_text(json.dumps(report,indent=2))
        print(name,report['variants'][name]['replaced'],report['variants'][name]['replaced_6_to_8'],flush=True)
    if report['variants']['neutral']['identity_sha256']!=report['variants']['boundary']['identity_sha256']:raise RuntimeError('Boundary trial changed identity')
    for trial in ('boundary','edge'):
        if not report['variants'][trial]['replaced'] or report['variants'][trial]['boundary_asserted_frames']!=report['variants'][trial]['replaced']:raise RuntimeError('Boundary verification missed generated frames')
    if report['variants']['edge']['identity_sha256']!=report['variants']['neutral']['identity_sha256'] or report['variants']['neutral']['material_sha256']!=report['variants']['boundary']['material_sha256']:raise RuntimeError('Independent trial parameters changed')
    old_usage={q['frame']-START:q for q in old['variants']['nearest']['usage']};original=[];photo_original=[]
    if set(old_usage)!=set(range(END-START)):raise RuntimeError('Photo usage frame IDs do not cover the comparison')
    cap=cv2.VideoCapture(str(cache/'native.mp4'));cap.set(cv2.CAP_PROP_N_THREADS,1)
    for _ in range(START):
        if not cap.read()[0]:raise RuntimeError('Reference source unavailable')
    for j in range(END-START):
        ok,native=cap.read()
        if not ok:raise RuntimeError('Reference ended early')
        frame=cv2.resize(native,(W,H),interpolation=cv2.INTER_AREA)
        image=cv2.imread(str(previous/'.raw-baseline'/f'{j:04}.png'))
        if digest_bytes(image.tobytes())!=old['variants']['baseline']['raw_hashes'][j]:raise RuntimeError('Preserved baseline raw frame mismatch')
        original.append(bool(np.array_equal(image,frame)))
        photo_original.append(old['variants']['nearest']['raw_hashes'][j]==digest_bytes(frame.tobytes()))
    cap.release();report['previous_original_frames']=sum(original);report['previous_original_frames_6_to_8']=sum(original[180:240])
    if sum(original)!=old['variants']['baseline']['counts']['original_only'] or old['variants']['nearest']['counts']['original_only']!=sum(photo_original):raise RuntimeError('Original-only labels disagree with preserved trial')
    for trial in ('boundary','edge'):
        report['variants'][trial]['changed_frames_from_neutral']=sum(not np.array_equal(cv2.imread(str(out/('.raw-neutral')/f'{j:04}.png')),cv2.imread(str(out/('.raw-'+trial)/f'{j:04}.png'))) for j in range(END-START))
    report['variants']['edge']['changed_frames_from_boundary']=sum(not np.array_equal(cv2.imread(str(out/'.raw-boundary'/f'{j:04}.png')),cv2.imread(str(out/'.raw-edge'/f'{j:04}.png'))) for j in range(END-START))
    for trial,v in report['variants'].items():
        flags=[bool(q.get('mouth_replaced')) for q in v['states']]
        v['mesh_original_transitions_6_to_8']=sum(flags[j]!=flags[j-1] for j in range(181,240))
    report['initial_raw_baseline_equal']=True
    report['previous_transitions_6_to_8']=sum(original[j]!=original[j-1] for j in range(181,240))
    def metrics(indices):
        data=points[indices];eye=data[:,263]-data[:,33];span=np.linalg.norm(eye,axis=1);vertical=np.c_[-eye[:,1],eye[:,0]]/span[:,None];corners=(data[:,61]+data[:,291])/2;middle=(data[:,13]+data[:,14])/2
        return dict(indices=indices,span_seconds=(indices[-1]-indices[0])/FPS,mouth_width_over_eye=float(np.median(np.linalg.norm(data[:,61]-data[:,291],axis=1)/span)),corner_lift_over_eye=float(np.median(np.sum((middle-corners)*vertical,axis=1)/span)))
    report['calibration_metrics']={'initial':metrics(json.loads((cache/'calibration.json').read_text())),'quiet_closed':metrics(selected)}
    (out/'report.json').write_text(json.dumps(report,indent=2))
    x,y,cw,ch=old['detail_crop'];choices=[]
    for name,candidate,photo,title in [('edge','edge',False,'Quiet reference + boundary + extrapolated skin edge'),('boundary','boundary',False,'Quiet reference + boundary'),('neutral','neutral',False,'Quiet reference only'),('photo_compare','edge',True,'Previous photos versus revised mesh')]:
        for detail in (False,True):
            suffix='-detail' if detail else '';target=out/(name+suffix+'-pair.mp4');height=round(ch*W/cw)//2*2 if detail else H;process=encoder(target,(W*2,height+40),previous/'common.m4a')
            dec=cv2.VideoCapture(str(previous/'nearest-silent.mp4')) if photo else None
            if dec:dec.set(cv2.CAP_PROP_N_THREADS,1)
            try:
                for j in range(END-START):
                    left=cv2.imread(str(previous/'.raw-baseline'/f'{j:04}.png'))
                    if photo:
                        ok,left=dec.read()
                        if not ok or left.shape!=(H,W,3):raise RuntimeError('Previous photo movie ended early or changed dimensions')
                    right=cv2.imread(str(out/('.raw-'+candidate)/f'{j:04}.png'))
                    if detail:left=cv2.resize(left[y:y+ch,x:x+cw],(W,height));right=cv2.resize(right[y:y+ch,x:x+cw],(W,height))
                    frame=np.zeros((height+40,W*2,3),'u1');frame[40:,:W]=left;frame[40:,W:]=right
                    usage=old_usage.get(j,{});status='ORIGINAL' if (photo_original[j] if photo else original[j]) else ('PHOTO + INTERIOR' if usage.get('interior') else 'PHOTO LIPS') if photo and usage.get('photos') else 'MESH'
                    current='MESH' if report['variants'][candidate]['states'][j].get('mouth_replaced') else 'ORIGINAL'
                    for text,offset,state in [('Previous photos' if photo else 'Previous mesh',0,status),('Revised mesh',W,current)]:cv2.putText(frame,f'{text}: {state}',(offset+10,27),cv2.FONT_HERSHEY_SIMPLEX,.62,(90,220,110) if state=='MESH' else (70,185,255),1,cv2.LINE_AA)
                    process.stdin.write(frame.tobytes())
                    if j==195:cv2.imwrite(str(out/(name+suffix+'-still.png')),frame)
                finish(process)
            finally:
                stop(process)
                if dec:dec.release()
            ff(['-ss','1','-i',str(target),'-frames:v','1','-threads','1',str(out/(name+suffix+'-poster.jpg'))])
        v=report['variants'][candidate];info=f"Revised mesh on {v['replaced']}/390 frames; {v['replaced_6_to_8']}/60 during 6–8s. No photo layer is used on the right."
        choices.append(f'<option value="{name}" data-info="{html.escape(info)}" data-still-time="Matched 6.5s stress frame">{title}</option>')
    report['verified']=True
    (out/'report.json').write_text(json.dumps(report,indent=2))
    initial=report['variants']['edge'];info=f"Revised mesh on {initial['replaced']}/390 frames; {initial['replaced_6_to_8']}/60 during 6–8s. No photo layer is used on the right."
    gaps=[q['t'] for q in initial['states'] if not q.get('mouth_replaced')]
    fallback_note=(f'Original-only frames remain: {len(gaps)}; first at {min(gaps):.2f}s and last at {max(gaps):.2f}s.' if gaps else 'No original-only frames in this diagnostic.')
    page=f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Daniel · Mouth placement comparison</title><style>body{{max-width:1200px;margin:24px auto;padding:0 16px;background:#101620;color:#eef3fa;font:16px system-ui;line-height:1.5}}a{{color:#a9d1ff}}video{{display:block;width:100%;max-height:88vh;object-fit:contain;background:#000}}select{{font:inherit;padding:8px;max-width:100%}}summary{{cursor:pointer}}details{{margin:20px 0}}img{{max-width:100%}}</style>
<h1>Daniel · Mouth placement comparison</h1><p>Left: preserved previous recording. Right: revised mesh calibration, with optional current face boundary. Both use exactly the same French soundtrack, animation input and source timing. Watch 6–8s; frame labels show when a side returns to the original.</p><select data-appearance-choice>{''.join(choices)}</select><p id="appearance-choice-info">{info}</p>
<video id="appearance-pair" controls playsinline preload="metadata" poster="edge-poster.jpg" src="edge-pair.mp4"></video><p><a id="appearance-download" href="edge-pair.mp4" download>Download comparison</a></p><h2>Mouth close-up</h2><video id="appearance-detail" controls playsinline preload="metadata" poster="edge-detail-poster.jpg" src="edge-detail-pair.mp4"></video>
<details><summary>Matched stress frame</summary><p id="appearance-still-time">Matched 6.5s stress frame</p><img id="appearance-still" src="edge-still.png" alt="Previous versus revised at the same time"></details>
<details><summary>Original English passage</summary><video controls playsinline preload="none" poster="../{previous.name}/original-poster.jpg" src="../{previous.name}/original.mp4"></video></details>
<details><summary>What changed and what remains</summary><p>{fallback_note}</p><p>Initial and revised source-sample mouth/eye width ratios are {report['calibration_metrics']['initial']['mouth_width_over_eye']:.3f} and {report['calibration_metrics']['quiet_closed']['mouth_width_over_eye']:.3f}. These measure sample expression, not stable anatomy. Quiet closure can still include a smile or lip press. This prewarmed trial selects eight quiet observations with at least 250ms consecutive visual closure, all from before source 18s. It freezes that calibration before the 20–33s evaluation. The skin-edge option extends only nearby captured atlas colours by at most 32 texels into unobserved template areas within the same allowed skin UV component, with the mouth core excluded; it adds no observations or recovered detail. The boundary option limits generated skin to the current cheek/jaw/upper-neck outline, including the existing jaw correction. Coverage, nose/frontal and registration gates remain active; the current video is retained when replacement is refused.</p><p>The revised side uses mesh throughout accepted frames, so it cannot switch between photographs and mesh. A same-harness initial-reference control reproduces all 390 previous baseline hashes; photographic reconstruction remains experimental. There are still original-only frames and this does not establish general head-turn robustness, a live identity-refresh policy or live capacity. The photo comparison decodes the previously compressed photo video, while revised outputs use raw pixels; do not infer a texture-sharpness advantage from that pair. This diagnostic was designed after viewing this same clip. Earlier 2D/3D fit diagnostics alone did not establish a quality gain. Source articulation never drives generated mouth motion.</p><a href="report.json">Per-frame rendering report</a> · <a href="validation.json">Media checks</a></details><p><a href="../{previous.name}/">Previous photo experiments, unchanged</a> · <a href="../daniel-source-20261230/">Original source preview</a></p><p>Wikitongues, Inc. · Daniel speaking English (2025) · <a href="https://wikitongues.org/videos/daniel_20250704_eng/">Source</a> · <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>. Edited footage shared under the same licence: trim, resize, French dub, generated lower face and comparison labels; no endorsement implied.</p><script src="../../review-player.js" defer></script></html>'''
    (out/'index.html').write_text(page);print('Motion comparison ready',out,flush=True)


def digest_bytes(value):return hashlib.sha256(value).hexdigest()
if __name__=='__main__':main()
