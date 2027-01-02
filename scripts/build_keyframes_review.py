"""Encode fixed/adaptive pairs and a passive time-synchronized appearance history."""
import argparse,hashlib,json,subprocess
from pathlib import Path
import cv2,numpy as np
from replay_appearance_keyframes import changed_light
ROOT=Path(__file__).resolve().parents[1]


def ff(args):subprocess.run(['ffmpeg','-v','error','-y','-threads','1',*map(str,args)],check=True)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True);p.add_argument('--cache',type=Path,required=True);p.add_argument('--review-start-source',type=float,default=20.);args=p.parse_args()
    if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():raise SystemExit('Run inside mouth-live.slice')
    root=args.root.resolve();cache=args.cache.resolve()
    if ROOT/'.run/reviews' not in root.parents:raise SystemExit('Use review storage')
    report=json.loads((root/'report.json').read_text());points=np.load(cache/'points.npy');start=round(report['start_source_seconds']*30);end=start+round(report['duration_seconds']*30);raw_frames=end-start;view_start=round(args.review_start_source*30);offset=view_start-start;frames=end-view_start
    if not 0<=offset<raw_frames:raise SystemExit('Review start must be inside rendered source window')
    report['verified']=False
    (root/'report.json').write_text(json.dumps(report,indent=2))
    review_pcm=(root/'audio.pcm').read_bytes()[offset*3200:]
    if len(review_pcm)!=frames*3200:raise SystemExit('Review PCM length mismatch')
    (root/'review-audio.pcm').write_bytes(review_pcm)
    ff(['-f','s16le','-ar','48000','-ac','1','-i',root/'review-audio.pcm','-c:a','aac','-b:a','160k',root/'review-common.m4a'])
    expected={'natural_fixed','natural_collect','natural_adaptive','light_fixed','light_adaptive'}
    if set(report['variants'])!=expected:raise SystemExit('Incomplete renders')
    v=report['variants']
    # Source cards show the actual face at the accepted source sequence, without
    # square-crop distortion. Material cards remain normalized atlas inspections.
    by_frame={}
    for variant in v.values():
        for sample in variant['captures']:by_frame.setdefault(sample['seq'],[]).append((sample,variant['controlled']))
    cap=cv2.VideoCapture(str(cache/'native.mp4'));cap.set(cv2.CAP_PROP_N_THREADS,1)
    try:
        for seq in range(max(by_frame)+1):
            ok,native=cap.read()
            if not ok:raise RuntimeError('Source preview ended early')
            for sample,controlled in by_frame.get(seq,[]):
                source=changed_light(native,seq,controlled);p=points[seq];width=np.linalg.norm(p[61]-p[291])
                lo=np.maximum(0,np.floor(p.min(0)-[width*.15,width*.25]).astype(int)*2)
                hi=np.minimum([source.shape[1],source.shape[0]],np.ceil(p.max(0)+width*.15).astype(int)*2)
                crop=source[lo[1]:hi[1],lo[0]:hi[0]];scale=min(256/crop.shape[1],256/crop.shape[0]);size=(max(1,round(crop.shape[1]*scale)),max(1,round(crop.shape[0]*scale)))
                thumb=np.full((256,256,3),[32,22,16],'u1');small=cv2.resize(crop,size,interpolation=cv2.INTER_AREA);x=(256-size[0])//2;y=(256-size[1])//2;thumb[y:y+size[1],x:x+size[0]]=small
                cv2.imwrite(str(root/(sample['prefix']+'-source.jpg')),thumb)
    finally:cap.release()
    if v['natural_collect']['raw_hashes']!=v['natural_fixed']['raw_hashes']:raise SystemExit('Collection control differs')
    for name in ('natural_adaptive','light_adaptive'):
        baseline='light_fixed' if v[name]['controlled'] else 'natural_fixed'
        if v[name]['pose_hashes']!=v[baseline]['pose_hashes'] or v[name]['geometry_hashes']!=v[baseline]['geometry_hashes'] or v[name]['rendered']!=v[baseline]['rendered']:raise SystemExit('Appearance altered animation/coverage')
        if v[name]['commits']==0:raise SystemExit('No applied material updates')
    ids=[61,291,0,17,13,14,152];lo=np.maximum(0,np.floor(np.nanmin(points[view_start:end,ids],axis=(0,1))-[45,35]).astype(int))//2*2
    hi=np.minimum([540,960],np.ceil(np.nanmax(points[view_start:end,ids],axis=(0,1))+[45,30]).astype(int))//2*2
    x,y=lo;w,h=hi-lo
    for name in ('natural_adaptive','light_adaptive','natural_collect'):
        base='light_fixed' if v[name]['controlled'] else 'natural_fixed'
        for detail in (False,True):
            suffix='-detail' if detail else '';height=round(h*540/w)//2*2 if detail else 960
            target=root/(name+suffix+'-pair.mp4')
            command=['ffmpeg','-v','error','-y','-threads','1','-f','rawvideo','-pix_fmt','bgr24','-s',f'1080x{height+40}','-r','30','-i','pipe:0','-i',str(root/'review-common.m4a'),'-map','0:v:0','-map','1:a:0','-c:a','copy','-c:v','libx264','-threads','1','-preset','ultrafast','-crf','15','-pix_fmt','yuv420p','-t',str(frames/30),'-movflags','+faststart',str(target)]
            process=subprocess.Popen(command,stdin=subprocess.PIPE)
            try:
                for i in range(offset,raw_frames):
                    left=cv2.imread(str(root/('.raw-'+base)/f'{i:04}.png'));right=cv2.imread(str(root/('.raw-'+name)/f'{i:04}.png'))
                    if left is None or right is None:raise RuntimeError('Missing raw rendered frame')
                    if hashlib.sha256(left.tobytes()).hexdigest()!=v[base]['raw_hashes'][i] or hashlib.sha256(right.tobytes()).hexdigest()!=v[name]['raw_hashes'][i]:raise RuntimeError('Raw image changed after rendering')
                    if detail:left=cv2.resize(left[y:y+h,x:x+w],(540,height));right=cv2.resize(right[y:y+h,x:x+w],(540,height))
                    pair=np.zeros((height+40,1080,3),'u1');pair[40:,:540]=left;pair[40:,540:]=right
                    for side,mode,label in [(0,base,'Fixed appearance'),(540,name,'Updating skin' if name!='natural_collect' else 'Collection only')]:
                        row=v[mode]['rows'][i];status='MESH' if row['rendered'] else 'ORIGINAL'
                        cv2.putText(pair,f'{label}: {status}',(side+8,27),cv2.FONT_HERSHEY_SIMPLEX,.63,(110,225,120) if row['rendered'] else (80,180,255),1,cv2.LINE_AA)
                    process.stdin.write(pair.tobytes())
                process.stdin.close();process.wait()
                if process.returncode:raise RuntimeError('Pair encoding failed')
            finally:
                if process.poll() is None:
                    try:process.stdin.close()
                    except (ValueError,BrokenPipeError):pass
                    process.terminate();process.wait()
            ff(['-ss','0','-i',target,'-frames:v','1','-threads','1',root/(name+suffix+'-poster.jpg')])
        print('Built',name,flush=True)
    differences=v['natural_fixed']['accepted_reference_difference']
    if differences:report['accepted_reference_summary']=dict(mean_channel_difference=float(np.mean([d['mean'] for d in differences])),mean_mouth_channel_difference=float(np.mean([d['mouth_mean'] for d in differences])),maximum_mouth_mean=float(max(d['mouth_mean'] for d in differences)),raw_equal=sum(d['raw_equal'] for d in differences),frames=len(differences))
    report['verified']=False
    report['review_start_source_seconds']=view_start/30;report['review_duration_seconds']=frames/30
    report['meaning']='Same-clip offline skin-material experiment; fixed geometry and protected mouth/interior; no live capacity claim'
    (root/'report.json').write_text(json.dumps(report,indent=2))
    # Smaller playback metadata excludes raw hashes and duplicate pose logs.
    timeline=dict(start_source_ms=view_start*1000/30,fps=30,duration=frames/30,variants={})
    for name in ('natural_adaptive','light_adaptive','natural_collect'):
        row=v[name];timeline['variants'][name]=dict(captures=row['captures'],rows=[dict(q,time=q['time']-offset/30) for q in row['rows'][offset:]],commits=row['commits'],scene_events=row['scene_events'],rejected=row['rejected'])
    (root/'timeline.json').write_text(json.dumps(timeline,separators=(',',':')))
    page='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>LiveDub · Appearance keyframes</title>
<style>body{max-width:1500px;margin:22px auto;padding:0 18px;background:#101620;color:#eef3fa;font:16px system-ui;line-height:1.45}a{color:#a9d1ff}h1{font-size:27px}h2{font-size:19px}select,button{font:inherit;max-width:100%;padding:7px}video{display:block;width:100%;max-height:83vh;object-fit:contain;background:#000}.layout{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:22px}.history{position:sticky;top:10px;align-self:start;max-height:85vh;overflow:auto;background:#182230;padding:12px}.samples{display:grid;gap:10px}.keyframe{border:2px solid #37495f;padding:8px}.keyframe.applied{border-color:#56cb8b}.images{display:grid;grid-template-columns:1fr 1fr;gap:5px}.images img{width:100%;aspect-ratio:1;object-fit:contain}figure{margin:0}figcaption,.note{font-size:12px;color:#b9c8da}.swatches{display:flex;gap:6px}.swatch{display:inline-block;width:22px;height:22px;border:1px solid #738298}details{margin:20px 0}summary{cursor:pointer}#keyframe-lighting,#keyframe-applied{font-size:13px}.inspect{width:100%;margin:0 auto}#keyframe-inspect img{width:48%}@media(max-width:850px){.layout{grid-template-columns:1fr}.history{position:static;max-height:none}}</style>
<h1>Appearance keyframes · stable mesh</h1><p>Left: fixed appearance. Right: exterior skin conservatively refined from earlier quiet source samples. The mesh shape, mouth interior, articulation and source clocks stay fixed. This excerpt starts at source 20s, matching the prior stable comparison. Earlier keyframes are already available; press Play to see later samples arrive.</p>
<div data-keyframe-review><label>Test <select data-keyframe-mode><option value="natural_adaptive">Natural clip · updating skin</option><option value="light_adaptive">Controlled scene dimming · updating skin</option><option value="natural_collect">Collection control · no material changes</option></select></label><p id="keyframe-case" class="note">Natural lighting; measured changes are not assumed.</p>
<div class="layout"><main><video id="keyframe-main" controls playsinline preload="metadata" poster="natural_adaptive-poster.jpg" src="natural_adaptive-pair.mp4"></video><p id="keyframe-time">Source 20.00s · review 0.00s</p><h2>Mouth close-up</h2><video id="keyframe-detail" controls playsinline preload="metadata" poster="natural_adaptive-detail-poster.jpg" src="natural_adaptive-detail-pair.mp4"></video><p><a id="keyframe-download" download href="natural_adaptive-pair.mp4">Download this comparison</a></p><details><summary>Inspect a keyframe</summary><div id="keyframe-inspect">Select an appearance sample from the history.</div></details></main>
<aside class="history"><h2>Appearance history</h2><p id="keyframe-count">Loading measured history…</p><p id="keyframe-applied"></p><p id="keyframe-lighting"></p><div id="keyframe-swatches" class="swatches"></div><p id="keyframe-events" class="note"></p><div id="keyframe-samples" class="samples"></div></aside></div></div>
<details><summary>Samples, keyframes and lighting · what this shows</summary><p>An appearance sample is a source observation. A material keyframe is a conservative skin-colour refinement mapped onto the same fixed rig, not a pasted source frame. The left image in each card is the source sample; the right is a canonical neutral material preview with frozen mouth/interior. A new sample is not proof of improvement. Green outlines and reported weights show actual applied material, including crossfades. Retired keyframes remain visible in the replay history but cannot be selected by the renderer.</p><p>Capture requires quiet source audio, sustained closure, stable pose, valid skin coverage and an admitted current-frame overlay. Refinement feathers across the cheeks, excludes the lips and chin/neck, and caps each channel change at 20/255 from the seed; it cannot reproduce arbitrary lighting or recover unseen detail. Selection uses only earlier samples, persists for 400ms and crossfades for 600ms. Collection is limited to 1Hz, uploads to 10Hz and resident materials to six. Images appear only after their source time; rewinding hides later evidence.</p><p>Lighting checks compare both cheeks with three fixed upper-background tiles outside an expanded head box. A sustained change in face and background corroborates a scene/camera illumination change. Face-only shading is kept separate. This cannot distinguish physical lighting from camera exposure/white balance, moving backgrounds or camera motion.</p><p>The controlled test dims and warms the whole source at review 3–13s (source 23–33s). It reuses natural-source tracking observations to isolate material response, so it does not test tracker robustness in low light. Skin updates may wait for a suitable quiet sample. The source speech, French soundtrack and cached animation remain identical in all pairs.</p><p>This is an offline, same-clip R&amp;D replay with actual material commits, not a newly deployed live adaptation feature. Protected lips/interior remain frozen and are not reconstructed from photographs. The prior stable comparison and live defaults remain unchanged. Rendered-frame counts are not evidence of realism or independent translation/lip-sync quality.</p><a href="report.json">Complete rendering report</a> · <a href="timeline.json">Playback events</a></details>
<p><a href="../daniel-motion-fix-20261231/">Previous stable mesh comparison</a> · <a href="../daniel-appearance-20261230/">Earlier photo experiments</a> · <a href="../../?source=reference">Live server lab</a></p><p class="note">Wikitongues, Inc. · <a href="https://wikitongues.org/videos/daniel_20250704_eng/">Daniel speaking English (2025)</a> · <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>. Edited footage shared under the same licence: trimming, resize, French dub, generated lower face, material updates and labelled synthetic lighting; no endorsement implied.</p><script src="../../review-player.js" defer></script></html>'''
    if report.get('software'):
        summary=report['accepted_reference_summary']
        note=f'<p>This run uses software OpenGL because the host GPU is unavailable. Its fixed reference differs from the accepted GPU recording by mean {summary["mean_mouth_channel_difference"]:.3f}/255 per mouth-crop channel; it is not bit-identical. All within-page controls use the same backend.</p>'
        page=page.replace('<details><summary>Samples, keyframes and lighting · what this shows</summary>', '<details><summary>Samples, keyframes and lighting · what this shows</summary>'+note)
    (root/'index.html').write_text(page)
    report['media_files']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in root.glob('*pair.mp4')}
    report['verified']=True
    (root/'report.json').write_text(json.dumps(report,indent=2))
    print('Keyframe page ready',flush=True)


if __name__=='__main__':main()
