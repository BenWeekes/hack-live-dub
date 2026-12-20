"""Build the large, passive four-video gallery; diagnostics stay in the full review."""
from pathlib import Path
import json
import shutil

ROOT=Path(__file__).resolve().parents[1]


def build():
    directory=ROOT/'.run/reviews/ben2-selected-20261219'
    directory.mkdir(parents=True,exist_ok=True)
    archive=ROOT/'.run/reviews/ben2-selected-before-clock-20261220'
    if not (archive/'index.html').exists() and (directory/'index.html').exists():
        archive.mkdir(parents=True,exist_ok=True,mode=0o700)
        shutil.copyfile(directory/'index.html',archive/'index.html')
    source='../ben2-20261219/'
    clips=[('Original English','source'),('German · Gemini','clock-final-gemini-de'),
           ('Spanish · Palabra Delta2','clock-final-palabra-es'),('French · Gemini','clock-final-gemini-fr')]
    cards=[]
    for title,label in clips:
        media=ROOT/'.run/reviews/ben2-20261219'
        if not all((media/(label+suffix)).is_file() for suffix in ('.mp4','.jpg')):raise ValueError('Missing comparison media: '+label)
        if label!='source' and json.loads((media/(label+'.json')).read_text()).get('status')!='completed':raise ValueError('Unverified comparison: '+label)
        cards.append(f'<article><h2>{title}</h2><video controls playsinline preload="none" poster="{source}{label}.jpg" src="{source}{label}.mp4"></video></article>')
    page='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Live Dub · language comparisons</title>
<style>*{box-sizing:border-box}html,body{margin:0;width:100%;height:100%;background:#10151d;color:#e8edf5;font:16px system-ui}body{padding:12px;display:grid;grid-template-rows:auto minmax(0,1fr);gap:8px}nav{font-size:14px;line-height:20px}nav a{color:#b8d7ff;margin-right:20px}main{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:repeat(2,minmax(0,1fr));gap:12px;height:100%}article{display:grid;grid-template-rows:auto minmax(0,1fr);min-width:0;min-height:0;padding:8px;border:1px solid #465166;border-radius:8px}h2{font-size:18px;font-weight:600;line-height:1.25;margin:0 0 6px}video{display:block;width:100%;height:100%;min-height:0;background:#000;object-fit:contain}@media(max-width:760px){html,body{height:auto;min-height:100%}body{display:block}nav{margin-bottom:10px}main{height:auto;grid-template-columns:1fr;grid-template-rows:none}article{display:block}video{height:auto;aspect-ratio:16/9}}</style><nav aria-label="Recording comparisons"><a href="../ben2-selected-before-clock-20261220/">Previous comparison</a><a href="../ben2-20261219/">All recordings</a></nav><main>'''
    page+=''.join(cards)+'</main><script src="../../review-player.js" defer></script></html>'
    temporary=directory/'index.tmp'
    temporary.write_text(page);temporary.replace(directory/'index.html')
    print('https://sa-dev.agora.io/live-dub/review/ben2-selected-20261219/')


if __name__=='__main__':build()
