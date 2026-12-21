"""Render the narrated walkthrough from private speech, slide images and trial clips.

Run inside mouth-live.slice. This performs no provider calls; the plan points to
cached, approved narration. All generated media stays under ignored runtime paths.
"""
import argparse
import json
from pathlib import Path
import subprocess
import html
import hashlib

ROOT=Path(__file__).resolve().parents[1]


def run(args):
    target=Path(args[-1])
    if target.name.startswith('part-') and target.is_file():
        try:
            wanted=float(args[args.index('-t')+1])
            inputs=[Path(args[i+1]) for i,value in enumerate(args[:-1]) if value=='-i']
            if abs(seconds(target)-wanted)<.6 and all(p.stat().st_mtime<=target.stat().st_mtime for p in inputs):return
        except (ValueError,subprocess.CalledProcessError):pass
    subprocess.run(args,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)


def seconds(path):
    return float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',str(path)],text=True))


def build(plan_path,out,version='v1',slides_dir=None,target_seconds=600):
    if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():
        raise SystemExit('Run inside the existing mouth-live.slice')
    out=out.resolve()
    if not 120<=target_seconds<=600:raise SystemExit('Presentation duration must be between two and ten minutes')
    if ROOT/'.run/reviews' not in out.parents:raise SystemExit('Keep generated presentation media under .run/reviews')
    out.mkdir(parents=True,exist_ok=True,mode=0o700)
    parts=out if version=='v1' else out/('parts-'+version)
    parts.mkdir(exist_ok=True,mode=0o700)
    plan=json.loads(plan_path.read_text())
    manifest=json.loads((ROOT/'submission/media-manifest.json').read_text())
    if hashlib.sha256((ROOT/'submission/yi-demo.mp4').read_bytes()).hexdigest()!=manifest['submission/yi-demo.mp4']['sha256']:
        raise SystemExit('Reviewed Yi recording hash mismatch')
    # Use whole video frames; steal only spare slide time if a narration needs
    # slightly more than its planned slot. Never truncate speech or speed a clip.
    for row in plan:
        row['clip_path']=str(ROOT/'submission/yi-demo.mp4') if row.get('clip')=='yi-demo' else str(ROOT/'.run/reviews/ben2-20261219'/(row['clip']+'.mp4')) if row.get('clip') else None
        row['clip_start']=8.0 if row.get('clip')=='yi-demo' else 0
        row['clip_frames']=round((seconds(row['clip_path'])-row['clip_start'])*30) if row['clip_path'] else 0
        row['narration_speed']=float(row.get('narration_speed',.9))
        if not .85<=row['narration_speed']<=1.1:raise SystemExit('Narration pacing must remain natural')
        row['minimum_frames']=(0 if row.get('clip_only') else round((row['audio_seconds']/row['narration_speed']+.6)*30))+row['clip_frames']
        row['frames']=row['clip_frames'] if row.get('clip_only') else max(round(row['planned_seconds']*30),row['minimum_frames'])
    # Static VFR cards and AAC can add fractional muxing overhang. Reserve one
    # second in later edits, then pad the ending rather than cut the last demo.
    layout_frames=round(target_seconds*30)-(0 if version=='v1' else 30)
    debt=sum(x['frames'] for x in plan)-layout_frames
    for row in sorted(plan,key=lambda x:x['frames']-x['minimum_frames'],reverse=True):
        take=min(debt,max(0,row['frames']-row['minimum_frames']))
        row['frames']-=take;debt-=take
        if debt<=0:break
    if debt:raise SystemExit('Narration and footage exceed the duration budget; revise the script instead of truncating speech.')
    pieces=[];clock=0;chapters=[];sequence=[]
    common=['-c:v','libx264','-threads','1','-preset','ultrafast','-crf','18','-pix_fmt','yuv420p','-r','30','-video_track_timescale','90000','-c:a','aac','-b:a','160k','-ar','48000','-ac','2','-movflags','+faststart']
    for row in plan:
        i=row['index'];clip_frames=row['clip_frames'];card_frames=row['frames']-clip_frames
        duration=card_frames/30;card=parts/f'part-{i:02}-intro.mp4'
        slide=(slides_dir or ROOT/'.run/voiceover/slides')/f"{row['slide']:02}.png"
        if row['audio_seconds']/row['narration_speed']>duration:raise SystemExit('Narration does not fit its slide')
        # Static slides need no motion frames. Variable frame rate keeps actual
        # demonstration footage at 30fps while avoiding redundant PNG decoding.
        chapters.append(dict(start_seconds=clock/30,title=row['title'],slide=row['slide'],narration_seconds=row['audio_seconds']))
        if card_frames:
            run(['ffmpeg','-hide_banner','-loglevel','error','-y','-filter_threads','1','-threads','1','-loop','1','-framerate','2','-i',str(slide),'-i',row['audio'],
                 '-vf','scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1',
                 '-af',f'atempo={row["narration_speed"]},loudnorm=I=-16:TP=-1.5:LRA=11,apad,atrim=duration={duration:.9f}',
                 '-t',f'{duration:.9f}',*common,'-r','2',str(card)])
            sequence.append(dict(kind='narration',title=row['title'],start_seconds=clock/30,duration_seconds=duration))
            pieces.append(card);clock+=card_frames
        if clip_frames:
            clip=parts/f'part-{i:02}-demo.mp4'
            title=row['title'].replace(':',' ').replace("'",'')
            filters=f"fps=30,scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1,tpad=stop_mode=clone:stop_duration=0.1,drawtext=text='{title}':x=20:y=18:fontsize=24:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=8"
            run(['ffmpeg','-hide_banner','-loglevel','error','-y','-filter_threads','1','-threads','1','-ss',str(row['clip_start']),'-i',row['clip_path'],'-vf',filters,
                 '-af',f'loudnorm=I=-16:TP=-1.5:LRA=11,apad,atrim=duration={clip_frames/30:.9f}',
                 '-t',f'{clip_frames/30:.9f}',*common,str(clip)])
            sequence.append(dict(kind='clip',title=row['title'],recording=row['clip'],start_seconds=clock/30,duration_seconds=clip_frames/30,source_start_seconds=row['clip_start']))
            pieces.append(clip);clock+=clip_frames
        print('Rendered',i,row['title'],flush=True)
    actual_clock=0
    for item,piece in zip(sequence,pieces):
        item['start_seconds']=actual_clock;item['duration_seconds']=seconds(piece)
        actual_clock+=item['duration_seconds']
    if version!='v1' and actual_clock>target_seconds:
        raise SystemExit('Encoded parts exceed the duration budget; refusing to truncate the final demo.')
    for chapter in chapters:
        chapter['start_seconds']=next(item['start_seconds'] for item in sequence if item['title']==chapter['title'])
    listing=out/('concat-'+version+'.txt');listing.write_text(''.join("file '"+str(p.relative_to(out))+"'\n" for p in pieces))
    target=out/f'live-dub-demo-{version}.mp4'
    temporary=out/f'live-dub-demo-{version}-building.mp4'
    # Separately encoded AAC parts carry priming/padding timestamp gaps.
    # Materialize those gaps before the final encode so audio follows video PTS.
    run(['ffmpeg','-hide_banner','-loglevel','error','-y','-f','concat','-safe','0','-i',str(listing),'-c:v','copy',
         '-af',f'aresample=async=1:min_hard_comp=0.001:first_pts=0,apad,atrim=duration={target_seconds}','-c:a','aac','-b:a','160k','-t',str(target_seconds),'-movflags','+faststart',str(temporary)])
    measured=seconds(temporary)
    if abs(measured-target_seconds)>.6:raise SystemExit('Final duration is outside final static-frame tolerance')
    temporary.replace(target)
    run(['ffmpeg','-hide_banner','-loglevel','error','-y','-i',str(target),'-frames:v','1',str(out/'poster.jpg')])
    summary=dict(duration_seconds=measured,target_seconds=target_seconds,assembly_duration_seconds=actual_clock,trailing_padding_seconds=max(0,target_seconds-actual_clock),voice='Slick',voice_id=plan[0]['voice'],model=plan[0]['model'],chapters=chapters,sequence=sequence,
                 clips=[dict(title=x['title'],recording=x['clip'],start_seconds=x['clip_start']) for x in plan if x.get('clip')],
                 format='Edited narrated walkthrough; demonstration clips play at original speed without narration over their audio. Yi recording predates current changes.')
    (out/f'presentation-{version}.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n')
    (out/'presentation.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n')
    (out/'index.html').write_text('''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Live Dub · narrated walkthrough</title><style>body{margin:24px auto;padding:0 20px;max-width:1400px;background:#0b1119;color:#eef4ff;font:18px/1.5 system-ui}a{color:#c8fa64}video{display:block;width:100%;background:#000}h1{font-size:32px}p{color:#aebed2}</style><h1>Live Dub · The audience expander</h1><video controls playsinline preload="none" poster="poster.jpg" src="live-dub-demo-v1.mp4"></video><p>10-minute narrated walkthrough · Slick / ElevenLabs v4. Includes original English, German / Gemini, Spanish / Palabra Delta2, French / Gemini and Yi’s earlier language-switching demonstration. Edited presentation; recordings retain their original playback speed.</p><p><a href="../../pitch.html">HTML pitch</a> · <a href="../ben2-selected-20261219/">Compare recordings</a> · <a href="live-dub-demo-v1.mp4" download>Download MP4</a></p></html>''')
    if version!='v1':
        page=(out/'index.html').read_text().replace('live-dub-demo-v1.mp4',target.name)
        page=page.replace('HTML pitch</a>', 'HTML pitch</a> · <a href="live-dub-demo-v1.mp4">First edit</a>')
        page=page.replace('Includes original English, German / Gemini, Spanish / Palabra Delta2, French / Gemini and Yi’s earlier language-switching demonstration.','Opens with German / Palabra Delta2, followed by the narrated deck, original English, French, Spanish, and Yi’s earlier language-switching demonstration last.')
        if target_seconds!=600:page=page.replace('10-minute narrated walkthrough',f'{target_seconds//60}:{target_seconds%60:02} narrated walkthrough')
        if version=='v3':page=page.replace('First edit</a>','First edit</a> · <a href="live-dub-demo-v2.mp4">Previous 10-minute cut</a>')
        if version=='v4':page=page.replace('First edit</a>','First edit</a> · <a href="live-dub-demo-v3.mp4">Previous concise cut</a> · <a href="live-dub-demo-v2.mp4">10-minute cut</a>')
        (out/'index.html').write_text(page)
    print('Presentation ready:',target,'duration',measured,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,default=ROOT/'.run/voiceover/plan.json')
    parser.add_argument('--out',type=Path,default=ROOT/'.run/reviews/ben2-presentation-20261220')
    parser.add_argument('--version',choices=['v1','v2','v3','v4'],default='v1')
    parser.add_argument('--slides',type=Path,help='Prepared slide image directory; defaults to the first edit assets')
    parser.add_argument('--duration',type=int,default=600,help='Target seconds; narration and complete demonstrations must fit')
    args=parser.parse_args();build(args.plan,args.out,args.version,args.slides,args.duration)
