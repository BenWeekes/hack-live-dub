"""Build full-frame comparisons with posters and explicit timing overruns."""
from pathlib import Path
import html
import json

ROOT=Path(__file__).resolve().parents[1]
BATCH=ROOT/'.run/reviews/ben2-20261219'

def build():
    directory=ROOT/'.run/reviews/ben2-selected-20261219';directory.mkdir(parents=True,exist_ok=True)
    source='../ben2-20261219/'
    def video(label):
        return f'<video controls playsinline preload="none" poster="{source}{label}.jpg" src="{source}{label}.mp4"></video>'
    cards=['<article><h2>Original English</h2>'+video('source')+'<p>20.87 seconds · original full camera area · no dubbing.</p></article>']
    for title,label,older in [('German · Gemini','chinfix-gemini-de','v3-gemini-de'),('Spanish · Palabra Delta2','chinfix-v3-palabra-es','v4-palabra-es'),('French · Gemini','chinfix-gemini-fr','v3-gemini-fr')]:
        path=BATCH/(label+'.json')
        data=json.loads(path.read_text()) if path.exists() else None
        body='<p>Full-frame recording is being prepared.</p>'
        if data and data.get('status')=='completed':
            duration=data.get('viewing_duration_seconds',0);spill=data.get('speech_overrun_ms',0)
            timing=f'Source {data["clip_seconds"]:.2f}s · dubbed {duration:.2f}s. Translated speech extends {spill/1000:.2f}s past the fixed 2.5s delayed source window.' if spill else f'Source {data["clip_seconds"]:.2f}s · dubbed {duration:.2f}s · speech fits the delayed source window.'
            timing+=f' Render target {data.get("render_fps",30)}fps.'
            body=video(label)+'<p>'+timing+'</p><details><summary>Timing and continuity measurements</summary><pre>'+html.escape(json.dumps({k:data.get(k) for k in ['render_fps','source_framing','processing_region','render_median_ms','post_activation_replacement_pct','counts','received_audio_onset','speech_overrun_ms','viewing_policy']},indent=2))+'</pre><p><a href="'+source+data['full_video']+'">Full diagnostic recording including test preparation</a></p></details>'
        before={'chinfix-gemini-de':'fullframe-gemini-de','chinfix-v3-palabra-es':'fullframe-fast-palabra-es','chinfix-gemini-fr':'fullframe-gemini-fr'}[label]
        cards.append('<article><h2>'+title+'</h2>'+body+'<details><summary>Earlier iterations</summary><h3>Before chin-boundary fix</h3>'+video(before)+'<h3>Earlier selected cropped take</h3>'+video(older)+'</details></article>')
    page='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Live Dub · full-frame comparisons</title>
<style>body{font:16px system-ui;background:#10151d;color:#e8edf5;max-width:1100px;margin:auto;padding:24px}h1,h2{line-height:1.2}h2{font-size:19px;margin:0 0 10px}h3{font-size:16px}main{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px}article{padding:12px;border:1px solid #465166;border-radius:10px;margin:0;min-width:0}video{display:block;width:100%;background:black;object-fit:contain;aspect-ratio:16/9}p{line-height:1.45}article p{font-size:13px;margin:8px 0}article summary{font-size:13px}a{color:#a9d4ff}pre{white-space:pre-wrap;overflow-wrap:anywhere}summary{cursor:pointer;padding:6px 0}.chin-pair{display:grid;grid-template-columns:1fr 1fr;gap:12px}.chin-pair figure{margin:0}.chin-pair img{width:100%}@media(max-width:760px){main,.chin-pair{grid-template-columns:1fr}}</style>
<h1>Live Dub · full-frame comparisons</h1><p>Original English, German, Spanish and French. The complete original camera area stays visible. Preview images load without starting media; playing one clip pauses the others.</p><p>Calibration and silent test padding are removed from the new recordings. Every translated ending is retained, and real timing overruns are shown. The live source-video buffer remains 2.5 seconds.</p><main>'''
    diagnostics=[]
    for label,title in [('continuous-fullframe-palabra-es','Spanish · Palabra'),('continuous-fullframe-gemini-de','German · Gemini')]:
        path=BATCH/(label+'.json')
        if path.exists():
            data=json.loads(path.read_text())
            if data.get('status')=='completed':
                delay=data.get('received_audio_end',{}).get('after_source_end_ms')
                delay='not measured' if delay is None else f'{delay/1000:.2f}s'
                diagnostics.append(f'<p>{title}: {data.get("source_content_seconds",0):.2f}s continuous input, final energetic speech {delay} after source end, inserted mid-phrase gaps: {data["counts"].get("midphrase_audio_underruns",0)}. <a href="{source}{label}.mp4">Full paced trial</a> · <a href="{source}{label}.json">Measurements</a></p>')
    page+=''.join(cards)+'</main>'
    if (BATCH/'chin-boundary-after.jpg').is_file():
        page+='<details id="chin-check"><summary>Chin boundary: controlled before/after at one second</summary><p>Same source frame and closed generated pose. Enlarged details for inspection; the videos above retain the complete camera area.</p><div class="chin-pair"><figure><img src="'+source+'chin-boundary-before.jpg" alt="Before: visible horizontal chin boundary"><figcaption>Before</figcaption></figure><figure><img src="'+source+'chin-boundary-after.jpg" alt="After: blend extends smoothly below the chin"><figcaption>After</figcaption></figure></div></details>'
    if diagnostics:page+='<details><summary>Earlier continuous live pacing checks</summary><p>These captures predate the chin-boundary update. Three source copies played back to back, with no extra silence between copies. These checks distinguish end draining from accumulating lag; they are not a guarantee of long-run performance.</p>'+''.join(diagnostics)+'</details>'
    page+='<p><a href="../ben2-20261219/">All language trials and previous iterations</a></p><script src="../../review-player.js" defer></script></html>'
    (directory/'index.html').write_text(page)
    print('https://sa-dev.agora.io/live-dub/review/ben2-selected-20261219/')

if __name__=='__main__':build()
