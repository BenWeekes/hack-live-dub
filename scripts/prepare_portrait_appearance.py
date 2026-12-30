"""Explicit local portrait observations plus one paced Palabra dub and A2C trace.

No RTC publication; private source, PCM, landmarks and marks stay outside Git.
"""
import argparse,asyncio,hashlib,json,subprocess,time
from pathlib import Path
import cv2,numpy as np
from dotenv import dotenv_values
from live_dub.passive_mouth import Landmarks,animation_pipeline
from live_dub.continuity import SpeechActivity,SilencePose
from live_dub.live_audio import LiveAudio
from live_dub.palabra_translate import PalabraTranslation,credentials
from live_dub.slotted_translation import SlottedTranslation
from live_dub.source_slots import SourceSlots,RATE
from live_dub.pcm_ledger import PcmLedger
ROOT=Path(__file__).resolve().parents[1]
FPS=30;SIZE=(540,960);SECONDS=40

def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def run(command):subprocess.run(command,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)

def observe(cache,model):
    cv2.setNumThreads(1);cap=cv2.VideoCapture(str(cache/'native.mp4'));cap.set(cv2.CAP_PROP_N_THREADS,1)
    detector=Landmarks(model,delegate='cpu');points=[];calibration=[]
    try:
        while len(points)<SECONDS*FPS:
            ok,frame=cap.read()
            if not ok:break
            small=cv2.resize(frame,SIZE,interpolation=cv2.INTER_AREA)
            p=detector.detect(small,round(len(points)*1000/FPS));i=len(points)
            points.append(p if p is not None else np.full((468,2),np.nan))
            if p is not None and i<5*FPS:
                w=np.linalg.norm(p[61]-p[291]);eye=p[263]-p[33]
                yaw=float((p[1]-p[33])@eye/max(eye@eye,1))
                if w>=30 and np.linalg.norm(p[13]-p[14])/w<.075 and .3<yaw<.7:calibration.append(i)
            if i%300==0:print('Source observations',i,flush=True)
    finally:cap.release();detector.close()
    if len(points)!=SECONDS*FPS or len(calibration)<8:raise RuntimeError('Incomplete source or neutral calibration evidence')
    np.save(cache/'points.npy',np.asarray(points,'f4'))
    (cache/'calibration.json').write_text(json.dumps(calibration[:8]))
    print('Source evidence ready',len(points),'frames; calibration',calibration[:8],flush=True)

async def translate(cache,env,language):
    raw=(cache/'source16.pcm').read_bytes();total=SECONDS*RATE
    slots=SourceSlots(delay_ms=8000);slots.limit_source(total);slots.lookahead_samples=2240*48
    ledger=PcmLedger();captions=[];clock=[None]
    now=lambda:0 if clock[0] is None else int((time.monotonic()-clock[0])*RATE)
    slots.clock=now
    async def caption(kind,text):captions.append(dict(kind=kind,text=text))
    config=credentials(env)
    def factory(target,audio,on_caption):return PalabraTranslation(config,target,audio,on_caption,model='delta2')
    translator=SlottedTranslation(factory,slots,language,now,caption)
    task=None
    try:
        await translator.start();clock[0]=time.monotonic();task=asyncio.create_task(translator.receive())
        async def send():
            for i in range(SECONDS*50):
                await asyncio.sleep(max(0,clock[0]+i*.02-time.monotonic()))
                await translator.send_at(raw[i*640:(i+1)*640],i*960)
            translator.finish()
        sender=asyncio.create_task(send());end=total+slots.delay
        with (cache/'delayed.pcm').open('wb') as output:
            while ledger.tail<end:
                until=min(end,((now()+slots.lookahead_samples)//960)*960)
                while ledger.tail<until:
                    limit=min(until,ledger.tail+960);ledger.append(slots.commit(ledger.tail,limit))
                    n=ledger.tail-ledger.readers['publisher'].sample
                    published=ledger.read('publisher',n);model=ledger.read('model',n)
                    if published!=model:raise AssertionError('Committed PCM reader mismatch')
                    output.write(published)
                if task.done():await task
                await asyncio.sleep(.01)
        await sender
        evidence=dict(provider='palabra',model='delta2',language=language,delay_ms=8000,render_headroom_ms=2000,
            pcm=ledger.evidence(),slots=slots.evidence(),provider_counts=dict(translator.counts),errors=list(translator.errors),
            note='Paced source slots and committed audio, without Agora; no claim of RTC capacity')
        if not evidence['pcm']['identical_pcm']:raise AssertionError('PCM reader proof failed')
        data=(cache/'delayed.pcm').read_bytes()[slots.delay*2:(slots.delay+total)*2]
        (cache/'dub.pcm').write_bytes(data)
        if np.sqrt(np.mean(np.frombuffer(data,'<i2').astype('f4')**2))<50:raise RuntimeError('Translation produced no usable speech')
        (cache/'translation.json').write_text(json.dumps(evidence,indent=2));(cache/'captions-private.json').write_text(json.dumps(captions,ensure_ascii=False))
        print('Translation cached',language,'slots',slots.counts.get('admitted_utterances',0),'provider errors',len(translator.errors),flush=True)
    finally:
        if task:task.cancel();await asyncio.gather(task,return_exceptions=True)
        if 'sender' in locals() and not sender.done():sender.cancel();await asyncio.gather(sender,return_exceptions=True)
        await translator.close()

async def prepare(args):
    if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():raise SystemExit('Run inside mouth-live.slice')
    cache=args.cache.resolve()
    if ROOT/'.run' not in cache.parents or ROOT/'.run/reviews' in cache.parents:raise SystemExit('Use private .run cache outside served reviews')
    cache.mkdir(parents=True,exist_ok=True,mode=0o700)
    config=dotenv_values(args.env);landmarks=args.landmarks.resolve();source=args.source.resolve()
    binding=dict(source_sha256=digest(source),landmarks_sha256=digest(landmarks),language=args.language,seconds=SECONDS,fps=FPS,size=list(SIZE),delay_ms=8000)
    old=cache/'binding.json'
    if old.exists() and json.loads(old.read_text())!=binding:raise SystemExit('Cache belongs to another source/configuration')
    old.write_text(json.dumps(binding,indent=2))
    if not (cache/'native.mp4').exists():
        run(['ffmpeg','-v','error','-y','-threads','1','-i',str(source),'-t',str(SECONDS),'-an','-vf','fps=30','-c:v','libx264','-threads','1','-preset','ultrafast','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart',str(cache/'native.mp4')])
    if not (cache/'source16.pcm').exists():run(['ffmpeg','-v','error','-y','-threads','1','-i',str(source),'-t',str(SECONDS),'-vn','-ac','1','-af','aresample=16000,atrim=end_sample=640000,asetpts=PTS-STARTPTS','-ar','16000','-f','s16le',str(cache/'source16.pcm')])
    jobs=[]
    if not (cache/'points.npy').exists():jobs.append(asyncio.to_thread(observe,cache,landmarks))
    if not args.observations_only and not (cache/'translation.json').exists():jobs.append(translate(cache,args.env,args.language))
    await asyncio.gather(*jobs)
    if args.observations_only:
        print('Source observations ready; no provider or model called',flush=True);return
    body=np.frombuffer((cache/'dub.pcm').read_bytes(),'<i2').astype('f4')/32768
    padded=np.r_[np.zeros(19200,'f4'),body,np.zeros(24000,'f4')]
    model=Path(config['A2C_MODEL_PATH']).expanduser()
    mark_binding=dict(pcm_sha256=digest(cache/'dub.pcm'),model_sha256=digest(model),frontend_sha256=hashlib.sha256((ROOT/'live_dub/a2c52.py').read_bytes()+(ROOT/'live_dub/live_audio.py').read_bytes()).hexdigest())
    marks_file=cache/'marks.json'
    if marks_file.exists():
        saved=json.loads(marks_file.read_text())
        if saved['binding']!=mark_binding:raise SystemExit('Model/audio mark cache mismatch')
        marks=saved['marks']
    else:
        live=LiveAudio(model,RATE);marks=live.push(padded,final=True)
        marks_file.write_text(json.dumps(dict(binding=mark_binding,marks=marks)));del live
    cfg=json.loads((ROOT/'live_dub/render_config.json').read_text());process,mixer=animation_pipeline(cfg,FPS,True)
    activity=SpeechActivity();activity.append((cache/'dub.pcm').read_bytes(),0);silence=SilencePose();mi=0;poses=[]
    for i in range(SECONDS*FPS):
        ms=400+i*1000/FPS
        while mi<len(marks) and marks[mi]['t_ms']<=ms+160:
            mixer.push(marks[mi]['t_ms'],process.step(marks[mi]['weights']));mi+=1
        poses.append(silence.apply(mixer.tick(ms),ms,activity.active(round(i*RATE/FPS))).copy());mixer.discard_before(ms-1000)
    np.save(cache/'poses.npy',np.asarray(poses,'f4'))
    translation=json.loads((cache/'translation.json').read_text())
    pose_pipeline=hashlib.sha256(b''.join((ROOT/name).read_bytes() for name in ('live_dub/render_config.json','live_dub/mixer.py','live_dub/continuity.py'))).hexdigest()
    manifest=dict(**binding,pose_pipeline_sha256=pose_pipeline,translation_mode=translation.get('mode','paced live source slots'),translation_max_rate=translation['slots']['speech_rate']['maximum'],model_input=mark_binding,model_warmup_ms=400,files={name:digest(cache/name) for name in ('native.mp4','source16.pcm','dub.pcm','points.npy','poses.npy','calibration.json')})
    (cache/'manifest.json').write_text(json.dumps(manifest,indent=2));print('Portrait preparation complete',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--env',type=Path,default=ROOT/'.env');p.add_argument('--landmarks',type=Path,default=ROOT/'.models/face_landmarker.task');p.add_argument('--language',choices=['fr','es','de'],default='fr');p.add_argument('--observations-only',action='store_true')
    asyncio.run(prepare(p.parse_args()))
