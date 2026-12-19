"""Build the private four-clip shortlist; recordings stay outside Git."""
from pathlib import Path
import json

ROOT=Path(__file__).resolve().parents[1]

def build():
    directory=ROOT/'.run/reviews/ben2-selected-20261219'
    directory.mkdir(parents=True,exist_ok=True)
    cards=[]
    clips=[('Original English','source','Original supplied recording; no dubbing.'),
           ('German · Gemini','v3-gemini-de','Selected v3 German recording.'),
           ('Spanish · Palabra Delta2','v4-palabra-es','Selected v4 Spanish recording.'),
           ('French · Gemini','v3-gemini-fr','Selected v3 French recording.')]
    source='../ben2-20261219/'
    for title,label,note in clips:
        cards.append(f'<article><h2>{title}</h2><video controls playsinline preload="none" src="{source}{label}.mp4"></video><p>{note}</p></article>')
    retests=[]
    for title,label in [('Spanish · Palabra Delta2','audio-v4-palabra-es'),('German · Gemini','audio-v2-gemini-de'),('French · Gemini','audio-v2-gemini-fr')]:
        if (ROOT/'.run/reviews/ben2-20261219'/f'{label}.mp4').exists():
            data=json.loads((ROOT/'.run/reviews/ben2-20261219'/f'{label}.json').read_text())
            drops=data.get('counts',{}).get('midphrase_audio_underruns',0)
            onset=data.get('received_audio_onset',{}).get('after_source_ms')
            onset='not measured' if onset is None else f'{onset/1000:.2f}s'
            retests.append(f'<article><h2>{title} · continuity retest</h2><video controls playsinline preload="none" src="{source}{label}.mp4"></video><p>Fresh full-pipeline recording after audio scheduling changes. The selected earlier take remains above for comparison. Inserted mid-phrase gaps: {drops}; first received energetic audio: {onset} after source onset. Speech reserve: {data.get("audio_continuation_ms","unknown")}ms; video buffer: 2.5s.</p><a href="{source}{label}.json">Measurements</a></article>')
    page='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Live Dub · selected comparisons</title>
<style>body{font:16px system-ui;background:#10151d;color:#e8edf5;max-width:1200px;margin:auto;padding:24px}h1,h2{line-height:1.2}h2{font-size:21px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:20px}article{padding:16px;border:1px solid #465166;border-radius:10px;min-width:0}video{width:100%;background:black}p{line-height:1.5}a{color:#a9d4ff}@media(max-width:760px){.grid{grid-template-columns:1fr}}</style>
<h1>Live Dub · selected comparisons</h1><p>The original English and Ben’s three selected dubbed takes. Play any clip to pause the others. Dubbed source video has a 2.5-second buffer; provider speech timing varies. No playback starts on page load. These selected recordings are preserved unchanged; <a href="#continuity">new audio continuity retests</a> below demonstrate the playback changes.</p><main class="grid">'''
    page+=''.join(cards)+'</main>'
    if retests:page+='<h2>Audio continuity improvements · fresh recordings</h2><p>Earlier takes are preserved. These are new translations, so wording and delivery can vary.</p><section id="continuity" class="grid">'+''.join(retests)+'</section>'
    page+='<p><a href="../ben2-20261219/">Full language review and earlier iterations</a></p><script src="../../review-player.js" defer></script></html>'
    (directory/'index.html').write_text(page)
    print('https://sa-dev.agora.io/live-dub/review/ben2-selected-20261219/')

if __name__=='__main__':build()
