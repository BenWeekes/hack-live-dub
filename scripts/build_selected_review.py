"""Build the large, passive four-video gallery; diagnostics stay in the full review."""
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def build():
    directory=ROOT/'.run/reviews/ben2-selected-20261219'
    directory.mkdir(parents=True,exist_ok=True)
    source='../ben2-20261219/'
    clips=[('Original English','source'),('German · Gemini','chinfix-gemini-de'),
           ('Spanish · Palabra Delta2','chinfix-v3-palabra-es'),('French · Gemini','chinfix-gemini-fr')]
    cards=[]
    for title,label in clips:
        cards.append(f'<article><h2>{title}</h2><video controls playsinline preload="none" poster="{source}{label}.jpg" src="{source}{label}.mp4"></video></article>')
    page='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Live Dub · language comparisons</title>
<style>*{box-sizing:border-box}html,body{margin:0;width:100%;height:100%;background:#10151d;color:#e8edf5;font:16px system-ui}body{padding:12px}main{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:repeat(2,minmax(0,1fr));gap:12px;height:100%}article{display:grid;grid-template-rows:auto minmax(0,1fr);min-width:0;min-height:0;padding:8px;border:1px solid #465166;border-radius:8px}h2{font-size:18px;font-weight:600;line-height:1.25;margin:0 0 6px}video{display:block;width:100%;height:100%;min-height:0;background:#000;object-fit:contain}@media(max-width:760px){html,body{height:auto;min-height:100%}main{height:auto;grid-template-columns:1fr;grid-template-rows:none}article{display:block}video{height:auto;aspect-ratio:16/9}}</style><main>'''
    page+=''.join(cards)+'</main><script src="../../review-player.js" defer></script></html>'
    (directory/'index.html').write_text(page)
    print('https://sa-dev.agora.io/live-dub/review/ben2-selected-20261219/')


if __name__=='__main__':build()
