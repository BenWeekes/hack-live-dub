"""Functional artifact checks for the opt-in local replay tools."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import cv2
import numpy as np

EXTERIOR_REGIONS={'left_cheek':[50,101,205],'right_cheek':[280,330,425],
                  'chin':[17,149,152,378],'forehead_control':[10,67,109,151,337,338,297]}


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def local_bundle_directory(path,root):
    path=Path(path).resolve();runtime=Path(root).resolve()/'.run';reviews=runtime/'reviews'
    if runtime not in path.parents or path==reviews or reviews in path.parents:
        raise ValueError('Client bundle must stay in local runtime storage outside review storage')
    return path


def verify_source(report,source):
    if digest(source)!=report['source_video_sha256']:raise ValueError('Source video does not match replay evidence')


def verify_cached_audio(report,audio):
    """Bind AAC payloads to the verified raw PCM through deterministic re-encoding."""
    audio=Path(audio);pcm=audio.with_suffix('.pcm')
    if audio.suffix!='.m4a' or not pcm.is_file():raise ValueError('Use replay M4A with its PCM sidecar')
    if pcm.stat().st_size>40*3*48000*2 or digest(pcm)!=report['body_pcm_sha256']:
        raise ValueError('PCM does not match replay evidence')
    def packets(path):
        probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','a:0','-show_packets',
            '-show_entries','packet=data_hash','-show_data_hash','sha256','-of','json',str(path)]))
        return [p['data_hash'] for p in probe['packets']]
    runtime=Path(__file__).resolve().parents[1]/'.run'
    runtime.mkdir(exist_ok=True,mode=0o700)
    with tempfile.TemporaryDirectory(prefix='audio-binding-',dir=runtime) as folder:
        expected=Path(folder)/'expected.m4a'
        subprocess.run(['ffmpeg','-v','error','-y','-threads','1','-f','s16le','-ar','48000','-ac','1','-i',str(pcm),
                        '-c:a','aac','-b:a','160k',str(expected)],check=True)
        if packets(audio)!=packets(expected):raise ValueError('AAC payload does not match encoded replay PCM')
    return dict(pcm_sha256=digest(pcm),aac_sha256=digest(audio),aac_reencode_packet_match=True)


def region_masks(points,shape):
    result={}
    for name,ids in EXTERIOR_REGIONS.items():
        mask=np.zeros(shape[:2],np.uint8)
        cv2.fillConvexPoly(mask,cv2.convexHull(np.rint(points[ids]).astype('i4')),1)
        result[name]=mask>0
    return result
