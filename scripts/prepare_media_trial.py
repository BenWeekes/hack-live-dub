"""Prepare Ben's supplied clip for opt-in RTC trials; media remains ignored."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import shutil


def prepare_encoded(directory,lead=3):
    subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-threads','1',
        '-f','rawvideo','-pixel_format','yuv420p','-video_size','640x360','-framerate','30',
        '-i',str(directory/'video.i420'),'-an','-vf',f'tpad=start_duration={lead}:start_mode=clone:stop_duration=5:stop_mode=clone',
        '-c:v','libx264','-preset','veryfast','-b:v','1200k','-maxrate','1200k','-bufsize','2400k',
        '-threads','1','-bf','0','-x264-params','aud=1:repeat-headers=1:keyint=30:scenecut=0',
        '-f','h264','-y',str(directory/('padded.h264' if lead==3 else f'padded-lead{lead}.h264'))],check=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,required=True)
    p.add_argument('--batch',default='ben2-20261219')
    p.add_argument('--encoded-source',action='store_true',help='Also prepare a fixed 3s/5s padded Annex-B source without live source encoding CPU')
    p.add_argument('--lead',type=int,choices=range(3,11),default=3,help='Silent calibration lead for the encoded fixture')
    p.add_argument('--include-wide',action='store_true',help='Also prepare the large optional 720p diagnostic fixture')
    args=p.parse_args()
    if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():
        raise SystemExit('Run inside the existing mouth-live.slice')
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}',args.batch):raise SystemExit('Invalid batch')
    source=args.source.expanduser().resolve(strict=True)
    info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries',
        'format=duration:stream=width,height','-of','json',str(source)],text=True))
    if not 0<float(info['format']['duration'])<=40:raise SystemExit('Use a clip no longer than 40 seconds')
    if not any((s.get('width'),s.get('height'))==(1920,1080) for s in info['streams']):
        raise SystemExit('The documented fixed face crop requires a 1920×1080 source')
    root=Path(__file__).resolve().parents[1]
    review=root/'.run'/'reviews'/args.batch
    review.mkdir(parents=True,exist_ok=True,mode=0o700)
    fixtures=[('ben2-fixture','scale=640:360,fps=30','source.mp4'),
        ('ben2-framed','crop=1120:630:400:120,scale=640:360,fps=30','source-face.mp4')]
    if args.include_wide:fixtures.append(('ben2-wide','scale=1280:720,fps=30','source-wide.mp4'))
    for name,filter,name_mp4 in fixtures:
        directory=root/'.run'/name;directory.mkdir(parents=True,exist_ok=True,mode=0o700)
        base=['ffmpeg','-hide_banner','-loglevel','error','-threads','1','-i',str(source)]
        subprocess.run(base+['-vf',filter,'-pix_fmt','yuv420p','-threads','1','-filter_threads','1',
            '-f','rawvideo','-y',str(directory/'video.i420')],check=True)
        subprocess.run(base+['-vn','-ac','1','-ar','48000','-f','s16le','-y',str(directory/'audio.pcm')],check=True)
        subprocess.run(base+['-vf',filter,'-c:v','libx264','-preset','veryfast','-crf','22','-threads','1',
            '-filter_threads','1','-c:a','aac','-movflags','+faststart','-y',str(review/name_mp4)],check=True)
    shutil.copyfile(review/'source.mp4',root/'.run'/'ben2-fixture'/'preview.mp4')
    if args.encoded_source:
        prepare_encoded(root/'.run'/'ben2-fixture',args.lead)
    print('Prepared bounded room/face source fixtures under ignored .run')


if __name__=='__main__':main()
