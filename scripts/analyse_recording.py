"""Opt-in frame/audio checks and independent Soniox STT of a final recording.

Run in mouth-live.slice on the shared host. Media, transcripts and credentials
stay private. STT is evidence of recognisable words, not a perceptual quality pass.
"""
import argparse
import asyncio
import json
import re
from pathlib import Path
import subprocess
import tempfile
import time
import traceback
import wave

import aiohttp
import cv2
from dotenv import dotenv_values
import numpy as np


def transcript_agreement(reference, recognised):
    """Word disagreement against provider captions, which are not ground truth."""
    expected=re.findall(r'\w+',reference.casefold())
    actual=re.findall(r'\w+',recognised.casefold())
    previous=list(range(len(actual)+1))
    for i,word in enumerate(expected,1):
        current=[i]
        for j,other in enumerate(actual,1):
            current.append(min(current[-1]+1,previous[j]+1,previous[j-1]+(word!=other)))
        previous=current
    return dict(provider_caption_text=reference,provider_words=len(expected),recognised_words=len(actual),
        word_disagreement=previous[-1]/max(1,len(expected)),
        caveat='Provider captions are not ground truth; disagreements need inspection and can include STT errors.')


def local_checks(path, wav):
    subprocess.run(['ffmpeg','-v','error','-threads','1','-i',str(path),
        '-vn','-ac','1','-ar','16000','-c:a','pcm_s16le','-threads','1','-y',str(wav)],check=True)
    with wave.open(str(wav)) as f:
        samples=np.frombuffer(f.readframes(f.getnframes()),'<i2').astype(np.float32)
    blocks=samples[:len(samples)//160*160].reshape(-1,160)
    rms=np.sqrt(np.mean(blocks**2,axis=1))
    silent=rms<160;changes=np.diff(np.r_[False,silent,False].astype(int))
    gaps=[dict(start_s=round(float(a)/100,3),end_s=round(float(b)/100,3),duration_ms=int(b-a)*10)
        for a,b in zip(np.flatnonzero(changes==1),np.flatnonzero(changes==-1)) if b-a>=20]
    cv2.setNumThreads(1)
    cap=cv2.VideoCapture(str(path));fps=cap.get(cv2.CAP_PROP_FPS)
    covers=[];black=[];frames=0;frozen=[];previous=None;run=None
    # A flat low-luma processing rectangle was the old runtime fallback.
    while True:
        ok,bgr=cap.read()
        if not ok:break
        h,w=bgr.shape[:2];crop=bgr[round(h*.1):round(h*.7),round(w*.2):round(w*.8)]
        if float(np.std(crop))<8 and float(np.mean(crop))<90:covers.append(round(frames/fps,3))
        if float(np.mean(bgr))<10:black.append(round(frames/fps,3))
        if previous is not None and np.array_equal(previous,bgr):
            if run is None:run=frames-1
        elif run is not None:
            if frames-run>=3:frozen.append(dict(start_s=round(run/fps,3),frames=frames-run))
            run=None
        previous=bgr;frames+=1
    if run is not None and frames-run>=3:frozen.append(dict(start_s=round(run/fps,3),frames=frames-run))
    cap.release()
    if not frames or not fps:raise RuntimeError('No decoded video')
    return dict(video_frames=frames,fps=fps,video_duration_s=frames/fps,
        audio_duration_s=len(samples)/16000,flat_cover_frame_count=len(covers),flat_cover_times_s=covers,
        black_frame_count=len(black),black_times_s=black,identical_frame_runs=frozen,
        audio_silence_runs=gaps,clipped_audio_sample_pct=float(np.mean(np.abs(samples)>=32760))*100,
        caveats=['Silence can be natural; compare token boundaries and source pauses.',
            'No identical decoded frames does not prove smooth motion or lip sync.',
            'Flat-region detection targets the previous grey cover, not every possible visual artifact.'])


async def transcribe(wav, key, language, model):
    file_id=job_id=None;cleanup=[]
    timeout=aiohttp.ClientTimeout(total=45)
    async with aiohttp.ClientSession(headers={'Authorization':'Bearer '+key},timeout=timeout) as client:
        async def call(method,path,**kwargs):
            async with client.request(method,'https://api.soniox.com/v1/'+path,**kwargs) as response:
                if response.status>=400:raise RuntimeError(f'Soniox HTTP {response.status} at {path.split("/")[0]}')
                return await response.json() if response.status!=204 else None
        try:
            form=aiohttp.FormData()
            with wav.open('rb') as audio:
                form.add_field('file',audio,filename='review.wav',content_type='audio/wav')
                file_id=(await call('POST','files',data=form))['id']
            job=await call('POST','transcriptions',json=dict(model=model,file_id=file_id,
                language_hints=[language],enable_language_identification=True))
            job_id=job['id'];deadline=time.monotonic()+180
            while job.get('status')!='completed':
                if job.get('status')=='error':raise RuntimeError('Soniox transcription failed')
                if time.monotonic()>deadline:raise TimeoutError('Soniox transcription timed out')
                await asyncio.sleep(1)
                job=await call('GET','transcriptions/'+job_id)
            transcript=await call('GET','transcriptions/'+job_id+'/transcript')
            return dict(model=model,text=transcript.get('text',''),tokens=transcript.get('tokens',[]),cleanup=cleanup)
        finally:
            for kind,identifier in [('transcriptions',job_id),('files',file_id)]:
                if identifier:
                    try:
                        await call('DELETE',kind+'/'+identifier);cleanup.append(kind+': deleted')
                    except Exception as error:
                        cleanup.append(kind+': cleanup failed ('+type(error).__name__+')')


async def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('recordings',nargs='+',type=Path)
    p.add_argument('--env-file',type=Path,required=True,help='Private file containing SONIOX_API_KEY; never copied or printed')
    p.add_argument('--language',required=True)
    p.add_argument('--model',default='stt-async-v5')
    args=p.parse_args();key=dotenv_values(args.env_file).get('SONIOX_API_KEY')
    if not key:raise SystemExit('SONIOX_API_KEY missing from supplied private file')
    for path in args.recordings:
        with tempfile.TemporaryDirectory(prefix='live-dub-analysis-') as directory:
            wav=Path(directory)/'audio.wav'
            result=dict(recording=path.name,language_hint=args.language,checks=local_checks(path,wav))
            if not 0<result['checks']['audio_duration_s']<=180:raise SystemExit('Analysis is bounded to 180 seconds')
            result['stt']=await transcribe(wav,key,args.language,args.model)
            trial=path.with_suffix('.json')
            if trial.is_file():
                captions=json.loads(trial.read_text()).get('captions',[])
                text=' '.join(c['text'].strip() for c in captions if c.get('kind')=='translated')
                if text:result['caption_agreement']=transcript_agreement(text,result['stt']['text'])
            tokens=result['stt']['tokens']
            confidence=[t['confidence'] for t in tokens if 'confidence' in t]
            result['stt']['mean_token_confidence']=float(np.mean(confidence)) if confidence else None
            target=path.with_suffix('.analysis.json')
            target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');target.chmod(0o600)
            print(json.dumps(dict(recording=path.name,covers=result['checks']['flat_cover_frame_count'],
                black=result['checks']['black_frame_count'],transcript=result['stt']['text'],analysis=target.name),ensure_ascii=False),flush=True)


if __name__=='__main__':
    try:asyncio.run(main())
    except Exception as error:
        # Do not emit raw remote errors or HTTP request objects with credentials.
        location=traceback.extract_tb(error.__traceback__)[-1]
        raise SystemExit(f'Recording analysis failed: {type(error).__name__} at {Path(location.filename).name}:{location.lineno}')
