"""Build passive authenticated A/B pages for the explicit frozen-bank replay."""
import argparse,html,json,subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
NAMES={'colour':'Colour-matched mesh','nearest':'Real mouth photos','blend':'Blend lips','personal':'Fitted lips + lighting','auto':'Auto','opening':'Opening trim 75% + colour'}

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=ROOT/'.run/reviews/ben2-server-appearance-20261230');a=p.parse_args();root=a.root.resolve()
 if ROOT/'.run/reviews' not in root.parents:raise SystemExit('Use private review storage')
 if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():raise SystemExit('Run inside mouth-live.slice')
 report=json.loads((root/'report.json').read_text());audio=root/'audio.m4a'
 for name in ('baseline',*NAMES):
  video=root/(name+'.mp4');temp=root/(name+'-mux.mp4')
  subprocess.run(['ffmpeg','-v','error','-y','-threads','1','-i',str(video),'-i',str(audio),'-map','0:v','-map','1:a','-c','copy','-t','4','-movflags','+faststart',str(temp)],check=True);temp.replace(video)
  subprocess.run(['ffmpeg','-v','error','-y','-threads','1','-i',str(video),'-an','-vf','crop=80:62:280:145,scale=560:434:flags=neighbor','-c:v','libx264','-threads','1','-preset','veryfast','-crf','15','-movflags','+faststart',str(root/(name+'-detail.mp4'))],check=True)
  for suffix in ('','-detail'):
   subprocess.run(['ffmpeg','-v','error','-y','-threads','1','-ss',str(20/30),'-i',str(root/(name+suffix+'.mp4')),'-frames:v','1','-threads','1',str(root/(name+suffix+'-poster.jpg'))],check=True)
 nav=' · '.join(f'<a href="{n}.html">{html.escape(t)}</a>' for n,t in NAMES.items())
 for name,title in NAMES.items():
  v=report['variants'][name]
  guard='<p><strong>Cost guard triggered: this variant falls back to mesh. Do not use this run to judge photo quality.</strong></p>' if v.get('cost_guard_triggered') else ''
  cells=''
  for stem,label in [('baseline','Baseline'),(name,title),('baseline-detail','Baseline · mouth detail'),(name+'-detail',title+' · mouth detail')]:
   cells+=f'<article id="{stem}"><h2>{html.escape(label)}</h2><video playsinline preload="metadata" {"" if stem=="baseline" else "muted"} poster="{stem}-poster.jpg" src="{stem}.mp4"></video><button data-fullscreen="{stem}">Fullscreen</button></article>'
  captures=''.join(f'<figure><img loading="lazy" src="capture-{e["id"]}.jpg" alt="Earlier source mouth"><figcaption>#{e["id"]} · {e["source_ms"]/1000:.1f}s · {"Closed" if e["gap"]<.045 else "Open"} · {e["native_width"]:.1f}px</figcaption></figure>' for e in report['bank']['entries'])
  text=f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Server mouth lab · {html.escape(title)}</title>
<style>body{{background:#10141c;color:#e8edf5;font:16px system-ui;margin:20px auto;max-width:1440px;padding:0 14px}}a{{color:#9ec7ff}}nav,p{{line-height:1.6}}.grid{{display:grid;grid-template-columns:1fr 1fr;gap:18px}}article{{min-width:0;background:#1c2330;padding:8px;border-radius:10px}}h2{{font-size:18px;margin:5px}}video{{width:100%;max-height:430px;background:#000;object-fit:contain}}button{{padding:8px 16px;margin:5px;font:inherit}}input[type=range]{{width:35%}}.captures{{display:flex;gap:10px;flex-wrap:wrap}}figure{{margin:0}}img{{width:160px;height:130px;object-fit:contain;image-rendering:pixelated}}figcaption{{font-size:12px}}@media(max-width:700px){{.grid{{grid-template-columns:1fr}}}}</style>
<h1>Server mouth lab · {html.escape(title)}</h1><nav>{nav}</nav>
<p>Frozen earlier bank: source 0–10s. Held-out comparison: source 12–16s. Same French audio and processed mouth poses. Explicit experiments; perceptual improvement is not established. Detail views enlarge native pixels.</p>
<div><button id="play">Play comparison</button><button id="step">Next frame</button><input id="seek" aria-label="Time" type="range" min="0" max="3.966667" step="0.033333" value="0"><span id="clock">0 / 4.00 s</span><label><input id="audio" type="checkbox" checked>French audio</label></div>
{guard}<div class="grid">{cells}</div>
<p>Applied photos on {v['photo_frames']}/120 frames; photographed interior on {v['photo_interior_frames']}/120. Remaining frames use the mesh. {v['protected_exterior_changes']} changed pixels outside generated support. Collection-only raw hashes equal baseline on all 120 frames. Opening trim is compared separately.</p>
<p>The source mouth is only 19–27 native pixels. Tooth colour may remain generic when source evidence is insufficient. Photo seams and interior switches remain quality checks; captured images are evidence, not improvements.</p>
<details><summary>{report['bank']['stored']} earlier source captures · open and closed</summary><div class="captures">{captures}</div></details>
<p><a href="../../?source=reference">Live server lab</a> · <a href="../ben2-palabra-selected-20261220/">Accepted recordings</a> · <a href="report.json">Comparison metadata</a></p><script src="../../review-mouth-bank.js" defer></script></html>'''
  (root/(name+'.html')).write_text(text)
  if name=='nearest':(root/'index.html').write_text(text)
 print('Built six passive A/B pages; existing accepted recordings untouched')

if __name__=='__main__':main()
