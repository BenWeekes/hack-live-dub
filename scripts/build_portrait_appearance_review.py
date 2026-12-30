"""Create one passive page and synchronized side-by-side portrait comparisons."""
import argparse,html,json,subprocess
from pathlib import Path
import cv2,numpy as np
ROOT=Path(__file__).resolve().parents[1]

def ff(command):subprocess.run(['ffmpeg','-v','error','-y','-threads','1',*command],check=True)
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True);p.add_argument('--cache',type=Path,required=True);args=p.parse_args()
 if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():raise SystemExit('Run inside mouth-live.slice')
 root=args.root.resolve();cache=args.cache.resolve()
 if ROOT/'.run/reviews' not in root.parents:raise SystemExit('Use authenticated review storage')
 r=json.loads((root/'report.json').read_text());x,y,w,h=r['detail_crop'];start,end=r['evaluation_seconds'];duration=end-start
 options=[];default=None
 for name,row in r['variants'].items():
  if name in ('baseline','collect_only'):continue
  title=row['title'];base=root/'baseline-silent.mp4';candidate=root/(name+'-silent.mp4')
  for detail in (False,True):
   suffix='-detail' if detail else '';target=root/(name+suffix+'-pair.mp4')
   a=f'crop={w}:{h}:{x}:{y},scale=540:-2:flags=neighbor,' if detail else ''
   label=title.replace(':',' ')
   graph=f"[0:v]{a}pad=iw:ih+36:0:36:color=0x111722,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:text='Baseline mesh':x=12:y=8:fontsize=19:fontcolor=white:expansion=none[l];[1:v]{a}pad=iw:ih+36:0:36:color=0x111722,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:text='{label}':x=12:y=8:fontsize=19:fontcolor=white:expansion=none[q];[l][q]hstack=inputs=2[v]"
   ff(['-i',str(base),'-i',str(candidate),'-i',str(root/'common.m4a'),'-filter_complex_threads','1','-filter_complex',graph,'-map','[v]','-map','2:a:0','-c:v','libx264','-threads','1','-preset','ultrafast','-crf','15','-pix_fmt','yuv420p','-c:a','copy','-t',str(duration),'-movflags','+faststart',str(target)])
   ff(['-ss','1','-i',str(target),'-frames:v','1','-threads','1',str(root/(name+suffix+'-poster.jpg'))])
  stills=sorted(root.glob(name+'-interior-*.png'))
  if stills:
   raw=stills[0];index=int(raw.stem.rsplit('-',1)[1])
  else:raw=root/(name+'-raw-still.png');index=120
  if not raw.exists():raise RuntimeError('A matched uncompressed candidate still is required')
  left=cv2.imread(str(root/'.raw-baseline'/f'{index:04}.png'));right=cv2.imread(str(raw))
  if left is None or right is None:raise RuntimeError('Missing matched still')
  a=cv2.resize(left[y:y+h,x:x+w],(540,round(h*540/w)),interpolation=cv2.INTER_NEAREST)
  b=cv2.resize(right[y:y+h,x:x+w],(540,a.shape[0]),interpolation=cv2.INTER_NEAREST)
  cv2.imwrite(str(root/(name+'-still.png')),np.hstack((a,b)))
  c=row['counts'];message=f"{c['replacement']}/{c['frames']} generated frames. Photos on {c.get('photo_frames',0)} frames; photographed interior on {c.get('photo_interior_frames',0)}. Other valid frames use mesh."
  if name=='skin' and not row['applied_skin_updates']:message+=' No exterior update passed the learning gates; this is not a demonstrated skin improvement.'
  if name=='opening_fit' and row.get('lab') and row['lab']['opening']['source_samples']<30:message+=' Too few source range samples: automatic fitting has not converged.'
  if row.get('cost_guard_latch_source_frame') is not None:message+=' Cost guard latched; do not judge this run as sustained photo rendering.'
  attrs={'value':name,'data-info':message,'data-still-time':f'Matched source frame at {start+index/r["fps"]:.2f}s'}
  text=' '.join(f'{k}="{html.escape(str(v),quote=True)}"' for k,v in attrs.items())
  options.append(f'<option {text}>{html.escape(title)}</option>')
  if default is None or name=='nearest':default=(name,title,message,f'Matched source frame at {start+index/r["fps"]:.2f}s')
  print('Built paired movies',name,flush=True)
 if not default:
  name=next(n for n in r['variants'] if n not in ('baseline','collect_only'));default=(name,r['variants'][name]['title'],'','')
 name,title,message,still_time=default
 options=''.join(options).replace(f'value="{name}"',f'value="{name}" selected',1)
 # A reference with the original speech remains separate from the French comparisons.
 ff(['-ss',str(start),'-i',str(cache/'native.mp4'),'-f','s16le','-ar','16000','-ac','1','-ss',str(start),'-i',str(cache/'source16.pcm'),'-t',str(duration),'-map','0:v','-map','1:a','-vf','scale=540:960','-c:v','libx264','-threads','1','-preset','ultrafast','-crf','15','-c:a','aac','-b:a','128k','-movflags','+faststart',str(root/'original.mp4')])
 ff(['-ss','1','-i',str(root/'original.mp4'),'-frames:v','1','-threads','1',str(root/'original-poster.jpg')])
 bank=''.join(f'<figure><a href="capture-{e["id"]}.jpg"><img loading="lazy" src="capture-{e["id"]}.jpg" alt="Earlier source mouth {e["id"]}"></a><figcaption>#{e["id"]} · {e["source_ms"]/1000:.1f}s · {"closed" if e["gap"]<.045 else "open"} · {e["native_width"]:.0f}px</figcaption></figure>' for e in r['bank']['entries'])
 page=f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Daniel · Mesh and photo comparison</title>
<style>body{{max-width:1200px;margin:24px auto;padding:0 16px;background:#101620;color:#eef3fa;font:16px system-ui;line-height:1.5}}a{{color:#a9d1ff}}h1{{font-size:28px}}h2{{font-size:20px}}video{{display:block;width:100%;max-height:88vh;background:#000;object-fit:contain}}select{{font:inherit;padding:8px;max-width:100%}}.note{{color:#b5c3d7;font-size:13px}}details{{margin:24px 0}}.photos{{display:flex;gap:10px;flex-wrap:wrap}}figure{{margin:0}}.photos img{{width:160px;height:145px;object-fit:contain}}figcaption{{font-size:12px}}#appearance-still{{width:100%;image-rendering:pixelated}}#original-video{{max-height:70vh}}summary{{cursor:pointer}}</style>
<h1>Daniel · Mesh and photo comparison</h1><p>Left: the usual server mesh. Right: the selected experiment. Every pair shares the same French audio, source frames and animation track.</p>
<label>Experiment <select data-appearance-choice>{options}</select></label><p id="appearance-choice-info" class="note">{html.escape(message)}</p>
<video id="appearance-pair" controls playsinline preload="metadata" poster="{name}-poster.jpg" src="{name}-pair.mp4"></video>
<p><a id="appearance-download" href="{name}-pair.mp4" download>Download this side-by-side video</a></p>
<h2>Mouth close-up</h2><video id="appearance-detail" controls playsinline preload="metadata" poster="{name}-detail-poster.jpg" src="{name}-detail-pair.mp4"></video>
<details><summary>Matched still · uncompressed render pixels</summary><p id="appearance-still-time">{html.escape(still_time)}</p><img id="appearance-still" src="{name}-still.png" alt="Baseline mesh left and selected experiment right at the same source frame"></details>
<details><summary>Earlier source mouth photos · {r['bank']['stored']} states</summary><div class="photos">{bank}</div></details>
<details><summary>Original English reference</summary><video id="original-video" controls playsinline preload="none" poster="original-poster.jpg" src="original.mp4"></video></details>
<details><summary>Comparison setup and limits</summary><p>Earlier source 0–{r['learning_seconds'][1]:g}s supplies the bank, including neutral calibration. Explicit learning uses {r['explicit_learning_seconds'][0]:g}–{r['explicit_learning_seconds'][1]:g}s; following context frames arm the target mouth with learning frozen. Evaluation is source {start:g}–{end:g}s. Source detail is 1080×1920; every output is 540×960. Frame identity was checked for collection-only; raw pixels outside generated support are checked for every variant.</p>
<p>This is an offline server-renderer appearance comparison, with a {r.get('photo_budget_ms',12)}ms photo cost budget. The deployed live budget remains 12ms. Timing reports do not establish live capacity. Photo modes retain a mesh underneath and fall back for unsupported states. They can show lip seams or distorted boundaries and are not assumed to improve the baseline. Source utterance timestamps organize the shared captured French audio; fixed source timing is preserved, with optional bounded speech fitting. This is not a new live streaming/deadline validation.</p>
<p>Native skin capture samples the same neutral frames before processing resize. Opening-fit and combined modes can change opening amplitude; the input animation track remains identical. A captured source photograph or a changed pixel is not proof of better appearance.</p><a href="report.json">Frame, timing and donor-use report</a> · <a href="validation.json">Media and audio checks</a></details>
<p class="note">Source: <a href="https://wikitongues.org/videos/daniel_20250704_eng/">Wikitongues, Inc., Daniel speaking English (2025)</a>, <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>. These edited clips are shared under CC BY-SA 4.0. Changes include trimming, resizing, French dubbing, generated mouth/skin experiments and paired comparison layout; no endorsement is implied.</p>
<p><a href="../daniel-source-20261230/">Source preview</a> · <a href="../ben2-server-appearance-20261230/">Previous Ben comparisons</a> · <a href="../../?source=reference">Live lab</a></p><script src="../../review-player.js" defer></script></html>'''
 (root/'index.html').write_text(page);print('Portrait comparison page ready',flush=True)

if __name__=='__main__':main()
