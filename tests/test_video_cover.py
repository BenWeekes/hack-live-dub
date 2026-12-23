"""Opt-in real mux regression; run inside mouth-live.slice with media tools."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


@unittest.skipUnless(os.environ.get('LIVE_DUB_MEDIA_TESTS')=='1','opt-in ffmpeg mux test')
class VideoCoverChecks(unittest.TestCase):
    def test_cover_preserves_body_timestamps_and_audio_packets(self):
        spec=importlib.util.spec_from_file_location('add_video_cover',Path(__file__).resolve().parents[1]/'scripts/add_video_cover.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        def ff(*args):subprocess.run(['ffmpeg','-v','error','-y','-threads','1','-filter_threads','1',*args],check=True)
        def packets(p,kind):
            return json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams',kind,'-show_packets','-show_data_hash','sha256','-show_entries','packet=pts_time,data_hash','-of','json',str(p)]))['packets']
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);base=d/'base.mp4';source=d/'source.mp4';cover=d/'cover.png';output=d/'output.mp4'
            ff('-f','lavfi','-i','testsrc2=size=160x90:rate=10:duration=1','-f','lavfi','-i','sine=frequency=440:sample_rate=48000:duration=1','-c:v','libx264','-threads','1','-preset','ultrafast','-bf','0','-video_track_timescale','90000','-c:a','aac',str(base))
            ff('-itsoffset','0.021','-i',str(base),'-i',str(base),'-map','0:v:0','-map','1:a:0','-c','copy',str(source))
            ff('-f','lavfi','-i','color=c=green:s=160x90','-frames:v','1','-threads','1',str(cover))
            module.add_cover(source,cover,output,.5)
            a=packets(source,'v');b=packets(output,'v');self.assertAlmostEqual(float(b[0]['pts_time']),0)
            self.assertEqual(len(b),len(a)+15)
            for x,y in zip(a,b[15:]):self.assertAlmostEqual(float(y['pts_time'])-float(x['pts_time']),.5,places=5)
            a=packets(source,'a');b=packets(output,'a');self.assertEqual(len(a),len(b))
            for x,y in zip(a,b):
                self.assertEqual(x['data_hash'],y['data_hash'])
                self.assertAlmostEqual(float(y['pts_time'])-float(x['pts_time']),.5,places=5)
