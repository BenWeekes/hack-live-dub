"""Build matched short visual comparisons under ignored review storage.

No provider calls. Run inside mouth-live.slice after replay_visual_trial.py.
"""
from pathlib import Path
import subprocess,json
import argparse
ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--out',type=Path,required=True)
args=parser.parse_args()
if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():raise SystemExit('Run inside mouth-live.slice')
root=args.out.resolve()
if ROOT/'.run/reviews' not in root.parents:raise SystemExit('Use ignored review storage')
def ff(*args):subprocess.run(['ffmpeg','-v','error','-y','-threads','1','-filter_complex_threads','1',*args],check=True)
def compare(variant,start,duration=10):
 paths=[]
 for label,inputname in [('before','baseline'),('after',variant)]:
  path=root/f'{variant}-{label}.mp4';paths.append(path)
  ff('-ss',str(start),'-i',str(root/(inputname+'-full.mp4')),'-t',str(duration),'-c:v','libx264','-threads','1','-preset','ultrafast','-crf','18','-bf','0','-c:a','aac','-b:a','160k','-movflags','+faststart',str(path))
  ff('-i',str(path),'-frames:v','1','-threads','1',str(path.with_suffix('.jpg')))
 # Preserve the full scene in the top row. Bottom row is a clearly labelled detail.
 graph="[0:v]split[a][ac];[1:v]split[b][bc];[a]drawtext=text='Before':x=14:y=14:fontsize=22:fontcolor=white:box=1:boxcolor=black@0.65[at];[b]drawtext=text='Candidate':x=14:y=14:fontsize=22:fontcolor=white:box=1:boxcolor=black@0.65[bt];[at][bt]hstack[top];[ac]crop=112:63:268:143,scale=640:360,drawtext=text='Detail - before':x=14:y=14:fontsize=22:fontcolor=white:box=1:boxcolor=black@0.65[ad];[bc]crop=112:63:268:143,scale=640:360,drawtext=text='Detail - candidate':x=14:y=14:fontsize=22:fontcolor=white:box=1:boxcolor=black@0.65[bd];[ad][bd]hstack[bottom];[top][bottom]vstack[v]"
 target=root/(variant+'-compare.mp4')
 ff('-i',str(paths[0]),'-i',str(paths[1]),'-filter_complex',graph,'-map','[v]','-map','0:a','-t',str(duration),'-c:v','libx264','-threads','1','-preset','ultrafast','-crf','18','-c:a','copy','-movflags','+faststart',str(target))
 ff('-i',str(target),'-frames:v','1','-threads','1',str(target.with_suffix('.jpg')))
 print('Comparison ready',variant,start,flush=True)
# Fail before presenting a comparison if source, animation or fallback differs.
reports={name:json.loads((root/(name+'.json')).read_text()) for name in ['baseline','progressive','interior']}
base=reports['baseline'];checks={}
for name in ['progressive','interior']:
    candidate=reports[name]
    for key in ['source_video_sha256','source_observations_sha256','body_pcm_sha256','model_padded_input_f32_sha256','cycles','duration_seconds']:
        if candidate[key]!=base[key]:raise SystemExit('Comparison inputs differ: '+name+' '+key)
    if len(candidate['rows'])!=len(base['rows']):raise SystemExit('Comparison frame counts differ')
    for a,b in zip(base['rows'],candidate['rows']):
        for key in ['source_frame','mouth_replaced','reason','rigid_transform','pose_weights']:
            if a.get(key)!=b.get(key):raise SystemExit('Comparison geometry/pose/fallback differs: '+name+' '+str(a['frame'])+' '+key)
    times=[r['render_ms'] for r in candidate['rows']]
    checks[name]=dict(counts=candidate['counts'],same_rigid_transforms=True,same_pose_weights=True,same_pcm=True,
        same_replacement_and_reason_sequence=True,original_only_source_frames=[r['source_frame'] for r in candidate['rows'] if not r['mouth_replaced']],
        render_ms_max=max(times),final_appearance=candidate['final_appearance'])
(root/'comparison-check.json').write_text(json.dumps(checks,indent=2)+'\n')
compare('interior',8)
meta=json.loads((root/'progressive.json').read_text())
if not meta.get('final_appearance',{}).get('revision'):raise SystemExit('No accepted appearance updates: do not present a no-result as an improvement')
start=meta['duration_seconds']/meta['cycles']*(meta['cycles']-1)+8
compare('progressive',start)

page='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>LiveDub · appearance comparisons</title><style>*{box-sizing:border-box}body{margin:24px auto;padding:0 20px;max-width:1400px;background:#0b1119;color:#edf5ff;font:17px/1.5 system-ui}h1{font-size:30px}h2{font-size:23px}p,li{color:#b7c8db}a{color:#c8fa64}article{margin:28px 0}video{width:100%;display:block;background:#000;border-radius:12px}details{margin:20px 0;padding:16px;border:1px solid #405168;border-radius:10px}summary{cursor:pointer;color:#c8fa64}.links{display:flex;flex-wrap:wrap;gap:18px;margin-top:10px}</style><h1>LiveDub · before / after</h1><p>Two 10-second visual trials, using your source clip and the accepted French audio. Before is on the left, candidate on the right. Full scene above; detail view below.</p><article><h2>1 · Mouth-interior lighting</h2><video controls playsinline preload="none" poster="interior-compare.jpg" src="interior-compare.mp4"></video><div class="links"><a href="interior-before.mp4">Before only</a><a href="interior-after.mp4">Candidate only</a></div></article><article><h2>2 · Progressive exterior refinement</h2><video controls playsinline preload="none" poster="progressive-compare.jpg" src="progressive-compare.mp4"></video><div class="links"><a href="progressive-before.mp4">Before only</a><a href="progressive-after.mp4">Candidate only</a></div></article><p>For each trial: which looks more natural—before, candidate, or no visible difference? Note any flicker, sliding or changes you dislike.</p><details><summary>How these comparisons were made</summary><ul><li>Controlled local renderer replay; these are experimental candidates. The accepted live recordings and presentation are preserved.</li><li>The same 20.867-second source is repeated three times. This tests accumulation over about a minute; repeated observations do not establish performance on a longer natural call.</li><li>Both variants receive the same cached tracking observations, animation poses and French PCM. Rigid transforms and applied mouth-pose weights are identical.</li><li>The interior trial changes cavity fill and tooth highlight material settings. It does not reconstruct personal teeth.</li><li>The exterior trial accepts three bounded updates to calibrated, stable skin texels. The moving lip core is protected. The excerpt begins after about 50 seconds of the repeated-source replay.</li><li>Generated replacement covers 1,875 of 1,878 frames in every variant; the remaining three frames use current original video. This is local replay coverage, not live capacity or a perceptual lip-sync score.</li><li>Appearance updates still cause render-thread spikes (up to about 484ms here), so progressive learning remains disabled in the live service.</li></ul><a href="comparison-check.json">Timing, geometry and update evidence</a></details><p><a href="../ben2-palabra-selected-20261220/">Accepted language recordings</a> · <a href="../ben2-presentation-20261220/">Presentation</a></p><script src="../../review-player.js" defer></script></html>'
page=page.replace('up to about 484ms here',f'up to about {round(checks["progressive"]["render_ms_max"])}ms in this run')
(root/'index.html').write_text(page)
if (root/'frames.html').is_file():
    (root/'index.html').write_text(page.replace('<article>', '<p><a href="frames.html">Inspect matched still frames · larger crops and before/candidate toggles</a></p><article>', 1))
print('Review page ready:',root)
