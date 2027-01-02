"""Export a single-video view with chronological material history; no new rendering."""
import argparse,hashlib,json,subprocess,tempfile,re
from pathlib import Path
import cv2
ROOT=Path(__file__).resolve().parents[1]


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def atomic_json(path,data):
    temporary=path.with_name(path.stem+'-building.json');temporary.write_text(json.dumps(data,indent=2));temporary.replace(path)


def invalidate_watch(root):
    (root/'watch.html').unlink(missing_ok=True)
    atomic_json(root/'watch-report.json',dict(verified=False,meaning='Watch export in progress; previous verification invalidated'))


def read_watch_inputs(root):
    invalidate_watch(root)
    report_bytes=(root/'report.json').read_bytes();timeline_bytes=(root/'timeline.json').read_bytes()
    hashes=dict(source_report_sha256=hashlib.sha256(report_bytes).hexdigest(),timeline_sha256=hashlib.sha256(timeline_bytes).hexdigest())
    return json.loads(report_bytes),json.loads(timeline_bytes),hashes


def publish_watch(root,staging,page,evidence):
    for artifact in sorted(staging.iterdir()):artifact.replace(root/artifact.name)
    page_file=root/'watch-building.html';page_file.write_text(page);page_file.replace(root/'watch.html')
    atomic_json(root/'watch-report.json',evidence)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--root',type=Path,required=True);args=parser.parse_args()
    if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():raise SystemExit('Run inside mouth-live.slice')
    root=args.root.resolve()
    if root.parent!=ROOT/'.run/reviews':raise SystemExit('Use a direct review batch directory')
    source=root/'report.json';report,timeline,input_hashes=read_watch_inputs(root)
    if not report.get('verified') or report.get('fps')!=30:raise SystemExit('Use a verified 30fps keyframe review')
    start=round(report['review_start_source_seconds']*30);context=round(report['start_source_seconds']*30);frames=round(report['review_duration_seconds']*30);offset=start-context
    if start!=600 or frames!=600 or offset!=60 or timeline.get('start_source_ms')!=start*1000/30 or timeline.get('duration')!=20:raise SystemExit('Unexpected review window')
    if timeline.get('fps')!=30:raise SystemExit('Timeline cadence mismatch')
    outputs={};soundtracks={};cv2.setNumThreads(1)
    with tempfile.TemporaryDirectory(prefix='.watch-build-',dir=root) as directory:
        staging=Path(directory)
        for name in ('natural_adaptive','light_adaptive','natural_collect'):
            row=report['variants'][name];small=timeline['variants'][name]
            expected=[dict(q,time=q['time']-offset/30) for q in row['rows'][offset:]]
            if small['rows']!=expected or small['captures']!=row['captures']:raise SystemExit('Timeline differs from verified rendering')
            soundtrack=root/(name+'-pair.mp4')
            if sha(soundtrack)!=report['media_files'][soundtrack.name]:raise SystemExit('Verified soundtrack movie changed')
            soundtracks[soundtrack.name]=sha(soundtrack)
            original=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(soundtrack)]))
            pair_video=[s for s in original['streams'] if s['codec_type']=='video'];pair_audio=[s for s in original['streams'] if s['codec_type']=='audio']
            if len(pair_video)!=1 or len(pair_audio)!=1 or pair_video[0]['nb_frames']!='600' or abs(float(pair_video[0]['duration'])-20)>.01:raise RuntimeError('Source pair window mismatch')
            if abs(float(pair_audio[0]['start_time']))>.001 or not 19.98<=float(pair_audio[0]['duration'])<=20.05:raise RuntimeError('Source audio window mismatch')
            target=staging/(name+'-watch.mp4');temporary=target.with_name(target.stem+'-building.mp4')
            command=['ffmpeg','-v','error','-y','-threads','1','-f','rawvideo','-pix_fmt','bgr24','-s','540x960','-r','30','-i','pipe:0','-i',str(soundtrack),'-map','0:v:0','-map','1:a:0','-c:a','copy','-c:v','libx264','-threads','1','-preset','ultrafast','-crf','15','-pix_fmt','yuv420p','-t','20','-movflags','+faststart',str(temporary)]
            process=subprocess.Popen(command,stdin=subprocess.PIPE)
            try:
                for i in range(frames):
                    image=cv2.imread(str(root/('.raw-'+name)/f'{i+offset:04}.png'))
                    if image is None or image.shape!=(960,540,3) or hashlib.sha256(image.tobytes()).hexdigest()!=row['raw_hashes'][i+offset]:raise RuntimeError('Rendered frame changed')
                    if i==0:cv2.imwrite(str(staging/(name+'-watch-poster.jpg')),image)
                    process.stdin.write(image.tobytes())
                process.stdin.close();process.wait()
                if process.returncode:raise RuntimeError('Watch export failed')
            finally:
                if process.poll() is None:
                    try:process.stdin.close()
                    except (ValueError,BrokenPipeError):pass
                    process.terminate();process.wait()
            data=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(temporary)]))
            video=[s for s in data['streams'] if s['codec_type']=='video'];audio=[s for s in data['streams'] if s['codec_type']=='audio']
            if len(video)!=1 or len(audio)!=1 or video[0]['nb_frames']!='600' or video[0]['r_frame_rate']!='30/1' or abs(float(video[0]['duration'])-20)>.01:raise RuntimeError('Watch duration/cadence changed')
            if any(abs(float(audio[0][field])-float(pair_audio[0][field]))>1e-5 for field in ('start_time','duration')):raise RuntimeError('Audio timestamps changed')
            def audio_hash(path):return subprocess.check_output(['ffmpeg','-v','error','-threads','1','-i',str(path),'-map','0:a:0','-c','copy','-f','hash','-hash','sha256','-']).decode().strip()
            if audio_hash(temporary)!=audio_hash(soundtrack):raise RuntimeError('Soundtrack changed')
            subprocess.run(['ffmpeg','-v','error','-threads','1','-i',str(temporary),'-f','null','-'],check=True)
            temporary.replace(target);outputs[target.name]=sha(target);outputs[name+'-watch-poster.jpg']=sha(staging/(name+'-watch-poster.jpg'));print('Built',target.name,flush=True)
        page='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer"><title>LiveDub · Mask history</title>
    <style>body{margin:18px auto;padding:0 18px;max-width:1300px;background:#101620;color:#eef3fa;font:16px system-ui;line-height:1.4}h1{font-size:24px;margin:10px 0 16px}h2{font-size:19px;margin-top:0}a{color:#a9d1ff}button,select{font:inherit;max-width:100%;padding:7px}video{display:block;max-height:86vh;width:100%;object-fit:contain;background:#000}.layout{display:grid;grid-template-columns:minmax(0,1fr) 330px;gap:20px;align-items:start}.history{max-height:86vh;overflow:auto;background:#182230;padding:12px;position:sticky;top:12px}.keyframe{border:2px solid #37495f;padding:8px;margin-bottom:12px}.keyframe.applied{border-color:#56cb8b}.images{display:grid;grid-template-columns:1fr 1fr;gap:5px}.images img{width:100%;aspect-ratio:1;object-fit:contain}figure{margin:0}figcaption,.note{font-size:12px;color:#b9c8da}.swatches{display:flex;gap:6px}.swatch{width:22px;height:22px;display:inline-block;border:1px solid #738298}details{margin:16px 0}summary{cursor:pointer}#keyframe-inspect img{width:48%}#keyframe-applied,#keyframe-lighting{font-size:13px}@media(max-width:700px){.layout{grid-template-columns:minmax(0,1fr) 230px;gap:10px}body{padding:0 8px}.history{padding:8px}.images{grid-template-columns:1fr}.history p{overflow-wrap:anywhere}h1{font-size:20px}}@media(max-width:500px){.layout{grid-template-columns:1fr}.history{position:static;max-height:70vh}.images{grid-template-columns:1fr 1fr}}</style>
    <h1>LiveDub · Mask history</h1><section data-keyframe-review data-keyframe-single><div class="layout"><main><video id="keyframe-main" controls playsinline preload="metadata" poster="natural_adaptive-watch-poster.jpg" src="natural_adaptive-watch.mp4"></video><p id="keyframe-time" class="note">Source 20.00s · review 0.00s</p><details><summary>Recording and details</summary><label>Recording <select data-keyframe-mode autocomplete="off"><option value="natural_adaptive">Natural lighting · updating skin</option><option value="light_adaptive">Controlled lighting test · updating skin</option><option value="natural_collect">Collection control · fixed appearance</option></select></label><p id="keyframe-case" class="note">Existing verified keyframe replay. New dynamic matching is planned separately.</p><p>Source samples appear after their capture time. Green outlines show actual applied material. Each card shows the source observation and a canonical material preview with neutral mouth. This study updates exterior skin; interior and mesh placement remain fixed. Natural colour changes are subtle; a quality improvement is not established. The controlled lighting test exposes remaining mismatch and is not full relighting.</p><p>Software-rendered offline R&amp;D recording; not a new live performance measurement.</p><p><a id="keyframe-download" download href="natural_adaptive-watch.mp4">Download video</a> · <a href="./">Paired comparisons</a> · <a href="watch-report.json">Export checks</a></p></details><details><summary>Inspect selected mask</summary><div id="keyframe-inspect">Select Inspect on a history card.</div></details></main><aside class="history"><h2>Mask history</h2><p id="keyframe-count">Loading history…</p><p id="keyframe-applied"></p><p id="keyframe-lighting"></p><details><summary>Lighting evidence</summary><div id="keyframe-swatches" class="swatches"></div><p id="keyframe-events" class="note"></p></details><div id="keyframe-samples"></div></aside></div></section>
    <p class="note">Wikitongues, Inc. · <a href="https://wikitongues.org/videos/daniel_20250704_eng/">Daniel speaking English (2025)</a> · <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>. Edited: trimming, resizing, French dub and generated lower face; selected test includes labelled synthetic lighting. No endorsement implied.</p><script src="../../review-player.js" defer></script></html>'''
        evidence=dict(verified=True,**input_hashes,frames=600,duration_seconds=20,fps=30,source_start_seconds=start/30,identical_audio=True,raw_frame_hashes_checked=True,decoded_movies=True,new_rendering=False,reencoded=True,meaning='Single-video export of existing verified keyframe rendering; dynamic matching plan not implemented',media_files=outputs)
        card_hashes={}
        for item in timeline['variants'].values():
            for sample in item['captures']:
                if not re.fullmatch(r'[a-z0-9_-]+',sample['prefix']):raise RuntimeError('Unsafe card name')
                for suffix in ('source','material'):
                    name=sample['prefix']+'-'+suffix+'.jpg';card_hashes[name]=sha(root/name)
        evidence.update(soundtrack_files=soundtracks,recorded_card_sha256=card_hashes)
        if sha(source)!=input_hashes['source_report_sha256'] or sha(root/'timeline.json')!=input_hashes['timeline_sha256']:raise RuntimeError('Source evidence changed during export')
        publish_watch(root,staging,page,evidence);print('Watch page ready',flush=True)


if __name__=='__main__':main()
