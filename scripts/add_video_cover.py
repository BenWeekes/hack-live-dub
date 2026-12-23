"""Prepend a silent image cover to a reviewed MP4 without re-encoding its demo.

Run inside mouth-live.slice. Write a separate candidate and verify it before
replacing a shared recording. Existing video and AAC packets are stream-copied.
"""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile


def run(*args):
    subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y',*args],check=True)


def add_cover(source,cover,output,hold=2.0):
    if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():
        raise SystemExit('Run inside the existing mouth-live.slice')
    source=source.resolve(strict=True);cover=cover.resolve(strict=True);output=output.resolve()
    if output in (source,cover):raise SystemExit('Write a separate candidate, not over an input')
    if not .5<=hold<=5:raise SystemExit('Cover duration must be between 0.5 and 5 seconds')
    info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(source)]))
    video=next(s for s in info['streams'] if s['codec_type']=='video')
    audio=next(s for s in info['streams'] if s['codec_type']=='audio')
    if video['codec_name']!='h264' or audio['codec_name']!='aac':
        raise SystemExit('This lossless cover workflow requires H264 video and AAC audio')
    width,height=video['width'],video['height']
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='video-cover-',dir=output.parent) as directory:
        work=Path(directory)
        run('-threads','1','-filter_threads','1','-loop','1','-framerate','30','-i',str(cover),
            '-vf',f'scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1',
            '-t',str(hold),'-an','-c:v','libx264','-threads','1','-preset','ultrafast','-crf','18','-bf','0',
            '-pix_fmt','yuv420p','-video_track_timescale','90000',str(work/'cover.mp4'))
        run('-copyts','-i',str(source),'-map','0:v:0','-c:v','copy','-an',str(work/'body.mp4'))
        (work/'concat.txt').write_text("file 'cover.mp4'\nfile 'body.mp4'\ninpoint 0\n")
        run('-f','concat','-safe','0','-i',str(work/'concat.txt'),'-map','0:v:0','-c:v','copy','-an',str(work/'video.mp4'))
        run('-i',str(work/'video.mp4'),'-itsoffset',str(hold),'-i',str(source),'-map','0:v:0','-map','1:a:0',
            '-c','copy','-movie_timescale','90000','-movflags','+faststart',str(work/'candidate.mp4'))
        (work/'candidate.mp4').replace(output)
    print('Cover candidate ready:',output)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--cover',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--seconds',type=float,default=2.0)
    args=parser.parse_args();add_cover(args.input,args.cover,args.output,args.seconds)
