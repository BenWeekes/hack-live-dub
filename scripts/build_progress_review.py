"""Publish bounded experiment evidence, never the local browser client bundle."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess

import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[1]


def build(args):
    if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():raise SystemExit('Use mouth-live.slice')
    root=args.out.resolve()
    if ROOT/'.run/reviews' not in root.parents:raise SystemExit('Use ignored authenticated review storage')
    root.mkdir(parents=True,exist_ok=True);cv2.setNumThreads(1)
    base=json.loads((args.pair/'baseline.json').read_text());candidate=json.loads((args.pair/'placement.json').read_text())
    for key in ['source_video_sha256','source_observations_sha256','body_pcm_sha256','model_padded_input_f32_sha256']:
        if base[key]!=candidate[key]:raise ValueError('Paired input mismatch: '+key)
    changes=[];raw_changes=[]
    for a,b in zip(base['rows'],candidate['rows'],strict=True):
        for key in ['source_frame','pose_weights','rigid_transform']:
            if a[key]!=b[key]:raise ValueError('Actual render/input trace mismatch: '+key)
        if (a['mouth_replaced'],a['reason'])!=(b['mouth_replaced'],b['reason']):changes.append(a['frame'])
        if a['raw_output_sha256']!=b['raw_output_sha256']:raw_changes.append(a['frame'])
    if changes!=[191] or not raw_changes or raw_changes[0]!=191 or max(raw_changes)>210:raise ValueError('Unexpected paired change outside dropout/settling window')
    raw_differences=[]
    for i in raw_changes:
        a=cv2.imread(str(args.pair/f'baseline-raw-{i}.png'));b=cv2.imread(str(args.pair/f'placement-raw-{i}.png'))
        if a is None or b is None:raise ValueError('Export raw diagnostic frames for changed-frame analysis')
        delta=np.abs(a.astype('f4')-b)
        raw_differences.append(dict(frame=i,mean_abs_rgb=float(delta.mean()),maximum=float(delta.max()),changed_pixels=int((delta>0).any(2).sum()),
                                    before_jaw_identity=base['rows'][i]['jaw_identity_delta'],after_jaw_identity=candidate['rows'][i]['jaw_identity_delta']))
    evidence=dict(frames=len(candidate['rows']),changed_replacement_frames=changes,changed_raw_pixel_frames=raw_changes,
                  same_actual_rigid_transforms=True,same_pose_weights=True,same_pcm=True,
                  baseline_generated=base['counts']['generated'],candidate_generated=candidate['counts']['generated'],
                  control='A constant23.9px threshold also admits frame191; this clip alone does not establish the calibrated-size rule as superior',
                  only_new_admission=dict(measured=candidate['rows'][191]['measured_mouth_width'],physical=candidate['rows'][191]['size_gate_width']))
    evidence['raw_differences']=raw_differences
    evidence['after_effect']='Additional admitted observation updates the existing 80ms chin residual filter; following frames can differ briefly. No raw-pixel equality claim is made during that settling interval.'
    (root/'placement-check.json').write_text(json.dumps(evidence,indent=2)+'\n')
    def ff(*parts):
        if args.page_only:return
        subprocess.run(['ffmpeg','-v','error','-y','-threads','1','-filter_threads','1','-filter_complex_threads','1',*map(str,parts)],check=True)
    for label,variant in [('before','baseline'),('candidate','placement')]:
        source=args.pair/(variant+'-full.mp4');cap=cv2.VideoCapture(str(source));cap.set(cv2.CAP_PROP_POS_FRAMES,191);ok,image=cap.read();cap.release()
        if not ok:raise ValueError('Missing paired frame')
        cv2.imwrite(str(root/f'placement-{label}.png'),image[135:215,268:380])
        ff('-ss',5,'-i',source,'-t',3,'-c:v','libx264','-threads',1,'-preset','ultrafast','-crf',18,'-c:a','aac','-movflags','+faststart',root/f'placement-{label}.mp4')
    graph="[0:v]drawtext=text='Before':x=12:y=12:fontsize=22:fontcolor=white:box=1:boxcolor=black@0.6[a];[1:v]drawtext=text='Candidate - size gate':x=12:y=12:fontsize=22:fontcolor=white:box=1:boxcolor=black@0.6[b];[a][b]hstack[v]"
    ff('-i',root/'placement-before.mp4','-i',root/'placement-candidate.mp4','-filter_complex',graph,'-map','[v]','-map','0:a','-c:v','libx264','-threads',1,'-preset','ultrafast','-crf',18,'-c:a','copy','-movflags','+faststart',root/'placement-compare.mp4')
    for stem in ['placement-compare','placement-floor','browser-proof']:
        ff('-i',root/(stem+'.mp4'),'-frames:v',1,root/(stem+'.jpg'))
    # Explicit allowlist: never copy bundle.json, mesh/texture arrays or pose outputs.
    for name in ['browser-check.json','parity-check.json','browser-page.png']:
        shutil.copyfile(args.browser_root/name,root/name)
    h=json.loads((root/'headroom.json').read_text());table=''
    for region in ['left_cheek','right_cheek','chin','forehead_control']:
        values=[r['regions'][region]['mean_abs_srgb'] for r in h['rows']]
        coverage=[r['regions'][region]['opaque_composite_fraction'] for r in h['rows']]
        coverage=[x for x in coverage if x is not None]
        support=f'{100*np.mean(coverage):.1f}% ({len(coverage)}/{len(values)} frames)' if coverage else 'unknown'
        table+=f'<tr><td>{region.replace("_"," ")}</td><td>{np.mean(values):.2f}/255</td><td>{support}</td></tr>'
    page='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>LiveDub · four workstreams</title><style>*{box-sizing:border-box}body{margin:24px auto;padding:0 20px;max-width:1400px;background:#0b1119;color:#edf5ff;font:17px/1.5 system-ui}h1{font-size:32px}h2{margin-top:36px}p,li{color:#b7c8db}a,summary{color:#c8fa64}video{width:100%;display:block;background:#101924;border-radius:10px}.pair{display:grid;grid-template-columns:1fr 1fr;gap:16px;max-width:1000px}.pair img{width:100%;height:auto}figure{margin:0}details{padding:16px;margin:18px 0;border:1px solid #405168;border-radius:10px}summary{cursor:pointer}table{border-collapse:collapse}td,th{padding:8px 16px;border-bottom:1px solid #405168;text-align:left}.reference{max-width:500px;width:100%}</style>
<h1>LiveDub · four workstreams</h1><p><a href="#placement">Placement</a> · <a href="#browser">Browser integration</a> · <a href="#interior">Mouth interior</a> · <a href="#exterior">Exterior skin</a></p><p>Placement has a visible before/after fix. Browser integration is in progress. Mouth-interior lighting has alternatives to compare. Exterior skin refinement has no confirmed visible gain yet.</p>
<article id="placement"><h2>1 · Placement: one-frame dropout removed</h2><p>Source 5–8 seconds. Before on the left, candidate on the right. The original-only flash at 6.367s is removed. Admitting that observation also briefly changes the existing chin filter; the raw-frame report measures those following-frame differences.</p><video controls playsinline preload="none" poster="placement-compare.jpg" src="placement-compare.mp4"></video><details><summary>Exact frame at 6.367s</summary><div class="pair"><figure><figcaption>Before · original-only frame</figcaption><img src="placement-before.png" alt="Original-only dropout frame"></figure><figure><figcaption>Candidate · generated replacement</figcaption><img src="placement-candidate.png" alt="Same source frame, generated replacement"></figure></div><p>Current lip width: 23.957px; calibrated rigid size: 29.922px. The candidate retains frontal/support guards, a provisional contour ratio and a conservative 23px measured-width floor. A 23.9px constant threshold would also fix this one frame; this clip alone does not establish the new rule as superior.</p><a href="placement-check.json">Raw-frame, actual-transform, pose and PCM checks</a></details><details><summary>Tracking diagnostic: a deliberately moved still photo</summary><p>This is not an appearance before/after. A still frame is deliberately shifted, scaled and rolled through known positions. Yellow marks show where anchors should be; green marks show where tracking places them. Their small differences measure tracking error. The photo moving is intentional and does not show the face improving over time.</p><video controls playsinline preload="none" poster="placement-floor.jpg" src="placement-floor.mp4"></video><p>It tests controlled 2D movement, not natural 3D head turns. <a href="placement-floor.json">Measurements</a></p></details></article>
<article id="browser"><h2>2 · Browser integration: personalized overlay is next</h2><p>The target is standalone LiveDub in this repo: subscribe to live Agora video and render the personalized mouth entirely in the browser. Adapt only the needed Trulience components. Test tracking, texture/rig calibration and A2C locally; use server help only for a measured browser/device limitation. Final appearance should match the server reference.</p><p><a href="../../browser-test.html">Run the client-side pipeline test</a>: real local tracking, neutral capture, WebGPU video rendering and an optional local audio/model benchmark. Start explicitly and copy the report. Personalized rig fitting and the generated-mouth overlay are still unfinished.</p><details><summary>Check this browser’s GPU/media API availability</summary><p>This checks your own browser, on demand. It starts no camera, microphone, subscription or playback and uploads nothing. Availability does not prove model support, frame rate or appearance quality.</p><button type="button" data-browser-capabilities>Check this browser</button><pre data-capability-result style="white-space:pre-wrap;overflow-wrap:anywhere">Not checked.</pre></details><details><summary>Earlier renderer component check · generic avatar</summary><p>This silent recording checks the earlier WebGL2 renderer port. The generic avatar beside your video is not the intended final composite, and it is not a live browser dubbing demo.</p><video controls playsinline preload="none" poster="browser-proof.jpg" src="browser-proof.mp4"></video><p>Tracking, translation and A2C are precomputed here. Only the rendered recording is shared; its local client bundle contains no trained weights or provider keys. Device speed and received RTC sync remain unproven.</p><a href="browser-check.json">Functional checks</a> · <a href="parity-check.json">Pixel comparison</a></details></article>
<article id="interior"><h2>3 · Mouth interior: lighting alternatives to compare</h2><p>Compare the cavity darkness and tooth highlights below. Both pictures use the same generic mesh and mouth pose; only the material settings change. They are not personalized teeth, and lighter is not automatically more realistic.</p><div class="pair"><figure><figcaption>Baseline interior lighting</figcaption><img src="interior-166-baseline.png" alt="Generic mouth baseline lighting at fixed pose"></figure><figure><figcaption>Candidate interior lighting</figcaption><img src="interior-166-candidate.png" alt="Same generic mouth pose with candidate lighting"></figure></div><p><a href="interior.html">All three lighting settings, more poses and your original mouth detail</a></p></article>
<article id="exterior"><h2>4 · Exterior skin: no confirmed visible improvement yet</h2><p>This work aims to improve the captured lips, cheeks and chin as a call continues. There is no new winning before/after to show yet. The current clip gives only one sustained quiet, closed-mouth observation window; repeating it does not provide independent evidence of learning.</p><p>Progressive refinement remains disabled in the hosted service. The tracking-marker clip belongs to Placement above and is not a skin-improvement demonstration.</p><p><a href="../ben2-appearance-20261226/frames.html">Earlier exterior/interior matched-frame comparisons</a></p><details><summary>Technical measurements for exterior refinement</summary><p>Mean decoded-pixel mismatch on the quiet/closed frames, with forehead as an untouched control. Support averages use only frames with saved support data. These values include compression and warping; they are not realism or improvement scores.</p><table><tr><th>Region</th><th>Mean mismatch</th><th>Opaque support</th></tr>TABLE</table><p><a href="headroom.json">Quiet-window inventory and measurements</a></p></details></article>
<p><a href="../ben2-appearance-20261226/">Previous appearance trials</a> · <a href="../ben2-palabra-selected-20261220/">Accepted language recordings</a> · <a href="../ben2-presentation-20261220/">Presentation</a></p><script src="../../review-player.js" defer></script></html>'''
    pending=root/'index.pending.html';pending.write_text(page.replace('TABLE',table));pending.replace(root/'index.html')
    print('Progress gallery ready:',root)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True);parser.add_argument('--pair',type=Path,required=True)
    parser.add_argument('--browser-root',type=Path,required=True);parser.add_argument('--page-only',action='store_true',help='Preserve existing movie/poster files while updating the page');build(parser.parse_args())
