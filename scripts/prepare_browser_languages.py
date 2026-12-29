"""Prepare bounded prerecorded language tracks, never distribute the licensed model."""
import hashlib
import json
from pathlib import Path
import subprocess

from dotenv import dotenv_values
import numpy as np
from live_dub.live_audio import LiveAudio
from live_dub.passive_mouth import animation_pipeline

ROOT=Path(__file__).resolve().parents[1]


def prepare():
    if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():raise SystemExit('Use mouth-live.slice')
    out=ROOT/'.run/browser-mouth';reference=json.loads((out/'reference.json').read_text());n=len(reference['frames']);duration=n/30
    source=ROOT/'.run/reviews/ben2-20261219'
    inputs={'fr':out/'reference.mp4','es':source/'stable-v1-palabra-es.mp4',
            'de':source/'freeze-v1-palabra-de-6s.mp4','en':source/'source.mp4'}
    labels={'fr':'French','es':'Spanish','de':'German','en':'English · source audio'}
    cfg=json.loads((ROOT/'live_dub/render_config.json').read_text())
    model=Path(dotenv_values(ROOT/'.env')['A2C_MODEL_PATH']).expanduser()
    engine=LiveAudio(model,48000);catalog={}
    for language,path in inputs.items():
        audio=out/f'audio-{language}.m4a'
        subprocess.run(['ffmpeg','-v','error','-y','-threads','1','-i',str(path),'-vn','-af','apad',
            '-t',str(duration),'-ar','48000','-ac','1','-c:a','aac','-b:a','160k',str(audio)],check=True)
        raw=subprocess.check_output(['ffmpeg','-v','error','-threads','1','-i',str(audio),'-vn','-ac','1','-ar','48000','-f','f32le','-'])
        pcm=np.frombuffer(raw,'<f4')[:n*1600];pcm=np.pad(pcm,(0,max(0,n*1600-len(pcm))))
        engine.reset();marks=engine.push(np.r_[np.zeros(19200,np.float32),pcm,np.zeros(24000,np.float32)],final=True)
        process,mixer=animation_pipeline(cfg,30,steady=True);frames=[];cursor=0
        for frame in range(n+12):
            stamp=frame*1000/30
            while cursor<len(marks) and marks[cursor]['t_ms']<=stamp+160:
                mark=marks[cursor];mixer.push(mark['t_ms'],process.step(mark['weights']));cursor+=1
            values=mixer.tick(stamp)
            if frame>=12:
                offset=(frame-12)*1600
                # No model motion under truly quiet reference audio.
                rms=float(np.sqrt(np.mean(pcm[offset:offset+1600]**2)))
                frames.append(np.asarray(values).tolist() if rms>80/32768 else np.zeros(15).tolist())
            mixer.discard_before(stamp-1000)
        name=f'language-{language}.json'
        (out/name).write_text(json.dumps(dict(schema=1,language=language,fps=30,frames=frames,
            pcm_sha256=hashlib.sha256(pcm.tobytes()).hexdigest(),audio_sha256=hashlib.sha256(audio.read_bytes()).hexdigest(),
            articulation='Prerecorded speech coefficients, prepared offline; no browser model inference'),separators=(',',':')))
        catalog[language]=dict(label=labels[language],motion=name,audio=audio.name)
    (out/'languages.json').write_text(json.dumps(dict(schema=1,default='fr',languages=catalog),indent=2))
    manifest=json.loads((out/'manifest.json').read_text())
    for name in ['languages.json']+[v[k] for v in catalog.values() for k in ['motion','audio']]:
        manifest[name]=dict(bytes=(out/name).stat().st_size,sha256=hashlib.sha256((out/name).read_bytes()).hexdigest())
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2))
    print('Prepared reference languages:',', '.join(catalog))


if __name__=='__main__':prepare()
