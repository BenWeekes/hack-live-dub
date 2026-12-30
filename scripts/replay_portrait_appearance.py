"""Controlled server mesh/photo variants on a close-up portrait and one cached dub.

Learn earlier source photographs, freeze, and compare later frames at identical
source/PCM/pose positions. These are offline renderer trials, not live RTC tests.
"""
import argparse,copy,ctypes,gc,hashlib,json,subprocess,time
from collections import Counter
from pathlib import Path
import cv2,numpy as np
from live_dub.passive_mouth import PassiveCompositor
from live_dub.appearance_settings import AppearanceOptions,options_for,parse_options
ROOT=Path(__file__).resolve().parents[1]
W,H,FPS=540,960,30
TRAIN_START,TRAIN_END,CONTEXT_START,START,END=30,540,540,600,990
VARIANTS={
 'baseline':('Baseline mesh',{}),
 'collect_only':('Collection only · baseline check',{'collect':True}),
 'colour':('Colour-matched mesh',{'collect':True,'colour':True}),
 'average':('Averaged interior colours',{'collect':True,'colour':True,'palette':'average'}),
 'contrast':('Softer interior contrast',{'collect':True,'colour':True,'contrast':.85}),
 'skin':('Progressive exterior skin',{'collect':True,'skin':True}),
 'native_skin':('Native-resolution skin capture',{'collect':True}),
 'nearest':('Real mouth photos',{'mode':'nearest','collect':True,'colour':True}),
 'blend':('Blended lips · one interior',{'mode':'blend','collect':True,'colour':True}),
 'personal':('Fitted lips + lighting',{'mode':'personal','collect':True,'colour':True,'lighting':True}),
 'auto':('Auto · compatible photos',{'mode':'auto','collect':True,'colour':True,'lighting':True}),
 'opening_fit':('Learned opening range',{'collect':True,'opening_fit':True}),
 'opening_trim':('Opening trim · 85%',{'opening_gain':.85}),
 'combined':('Native skin + fitted photos',{'mode':'personal','collect':True,'colour':True,'skin':False,'lighting':True,'opening_fit':True}),
}

def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def trim_allocator():gc.collect();ctypes.CDLL(None).malloc_trim(0)

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--cache',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
 p.add_argument('--variants',nargs='+',choices=list(VARIANTS),default=list(VARIANTS));p.add_argument('--photo-budget-ms',type=int,choices=[12,30],default=12);args=p.parse_args()
 if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():raise SystemExit('Run inside mouth-live.slice')
 cache=args.cache.resolve();out=args.out.resolve()
 if ROOT/'.run/reviews' not in out.parents:raise SystemExit('Use private authenticated review storage')
 if out.exists() and (out/'report.json').exists():raise SystemExit('Preserve completed trials: choose a new output directory')
 out.mkdir(parents=True,exist_ok=True,mode=0o700);cv2.setNumThreads(1)
 manifest=json.loads((cache/'manifest.json').read_text())
 if manifest['language']!='fr':raise SystemExit('This labelled portrait review currently requires a French cache')
 if digest(ROOT/'.models/face_landmarker.task')!=manifest['landmarks_sha256']:raise SystemExit('Landmark task changed')
 pipeline=hashlib.sha256(b''.join((ROOT/name).read_bytes() for name in ('live_dub/render_config.json','live_dub/mixer.py','live_dub/continuity.py'))).hexdigest()
 if manifest.get('pose_pipeline_sha256')!=pipeline:raise SystemExit('Animation pipeline cache mismatch')
 for name,value in manifest['files'].items():
  if name not in ('native.mp4','source16.pcm','dub.pcm','points.npy','poses.npy','calibration.json') or digest(cache/name)!=value:raise SystemExit('Portrait cache integrity mismatch')
 points=np.load(cache/'points.npy');poses=np.load(cache/'poses.npy');calibration=json.loads((cache/'calibration.json').read_text())
 source=np.frombuffer((cache/'source16.pcm').read_bytes(),'<i2');pcm=(cache/'dub.pcm').read_bytes()
 if points.shape!=(1200,468,2) or poses.shape[0]!=1200 or not 40*48000*2<=len(pcm)<=40*48000*2+4800:raise SystemExit('Invalid portrait cache dimensions')
 audio_padding_ms=(len(pcm)-40*48000*2)/96;pcm=pcm[:40*48000*2]
 if max(calibration)>=TRAIN_START:raise SystemExit('Calibration must precede learning and evaluation')
 canonical=out/'.raw-baseline';canonical.mkdir(exist_ok=True)
 def create(lab):
  cv2.setRNGSeed(0)
  inner=PassiveCompositor(ROOT/'.models/face_landmarker.task',W,H,FPS,jaw_correction=True,steady=True,
    local_mouth_skin=True,direct_mouth_sampling=True,analytic_jaw=True,deferred_calibration=True,adaptive_mouth_mask=True,appearance_lab=lab)
  inner.moving_video=True;inner.worker.pose_period_ms=50;inner.worker.evidence_native_scale=.5
  return inner
 def open_source():
  c=cv2.VideoCapture(str(cache/'native.mp4'));c.set(cv2.CAP_PROP_N_THREADS,1);return c
 def frame(cap,i):
  cap.set(cv2.CAP_PROP_POS_FRAMES,i);ok,native=cap.read()
  if not ok:raise RuntimeError('Source frame unavailable')
  return native
 def draw(inner,native,i,values,learning=False):
  if native.shape!=(1920,1080,3):raise RuntimeError('Native portrait dimensions changed')
  worker=inner.worker;ms=i*1000/FPS
  worker.prepared_observation=(round(ms),points[i] if np.isfinite(points[i]).all() else None)
  worker.lab_seq=i;worker.lab_source_ms=ms;worker.lab_learn=learning;worker.lab_future_values=poses[i+1:i+7]
  worker.evidence_frame=native
  image=cv2.resize(native,(W,H),interpolation=cv2.INTER_AREA)
  begin=time.perf_counter()
  try:result,state=worker.render(image,values,round(ms),output_ms=400+ms,allow_hold=False)
  finally:worker.evidence_frame=None
  if learning and worker.progressive_appearance:
   lo=max(0,round((ms-250)*16));hi=round(ms*16);part=source[lo:hi].astype('f4')
   quiet=bool(len(part)>=4000 and np.sqrt(np.mean(part*part))<160)
   previous=worker.appearance_applied_revision
   worker.refine_appearance(image,ms,quiet,state)
   if worker.mouth_lab and previous!=worker.appearance_applied_revision:worker.mouth_lab.skin_changed=True
  alpha=worker.composite_support if state.get('mouth_replaced') else np.zeros((H,W),'f4')
  return result,state,np.asarray(alpha),(time.perf_counter()-begin)*1000
 def warm(inner,cap):
  for i in calibration:draw(inner,frame(cap,i),i,np.zeros(poses.shape[1],'f4'))
  if inner.worker.samples!=8:raise RuntimeError('Eight-sample neutral calibration failed')
 def close(inner,cap):cap.release();inner.close();trim_allocator()
 # One earlier bank/material snapshot is shared by every variant in this run.
 inner=create(True);cap=open_source();worker=lab=None;inner.worker.configure_appearance(parse_options({'collect':True,'colour':True,'skin':True,'opening_fit':True}))
 try:
  warm(inner,cap);inner.worker.mouth_lab.photo_budget_ms=args.photo_budget_ms;cap.set(cv2.CAP_PROP_POS_FRAMES,TRAIN_START)
  for i in range(TRAIN_START,TRAIN_END):
   ok,native=cap.read()
   if not ok:raise RuntimeError('Learning source ended early')
   draw(inner,native,i,poses[i],True)
   if i%150==0:print('Learning earlier source',round(i/FPS,1),'s',flush=True)
  worker=inner.worker;lab=worker.mouth_lab
  if lab.future:lab.future.result(timeout=5);lab.poll(TRAIN_END)
  if worker.appearance_jobs and worker.appearance_jobs.future:
   worker.appearance_jobs.future.result(timeout=5)
   worker.refine_appearance(cv2.resize(native,(W,H),interpolation=cv2.INTER_AREA),TRAIN_END*1000/FPS,None,{'mouth_replaced':False})
  snapshot=copy.deepcopy(lab.bank.entries);ranges=(list(lab.source_range),list(lab.driver_range))
  palette={mode:copy.deepcopy(lab.bank.palette(TRAIN_END,lab.current_light,mode)) for mode in ('best','average')}
  skin=worker.texture.copy();skin_updates=worker.appearance_applied_revision
  source_light=None if lab.current_light is None else lab.current_light.copy()
  profile=dict(scale=lab.scale,source_samples=len(ranges[0]),driver_samples=len(ranges[1]))
  metadata=dict(kind='Controlled offline server portrait comparison; not a live capacity test',subject='Daniel',provider='Palabra Delta2',language='French',translation_mode=manifest.get('translation_mode','paced live source slots'),translation_max_rate=manifest.get('translation_max_rate',1.),
   original_source='https://wikitongues.org/videos/daniel_20250704_eng/',credit='Wikitongues, Inc. / Daniel speaking English (2025)',
   licence='CC BY-SA 4.0',licence_url='https://creativecommons.org/licenses/by-sa/4.0/',
   changes='Extracted portrait, fixed 30fps, 540x960 output, French translation and generated lower-face variants',
   source_sha256=manifest['source_sha256'],normalized_source_sha256=manifest['files']['native.mp4'],source_dimensions=[1080,1920],output_dimensions=[W,H],photo_budget_ms=args.photo_budget_ms,
   learning_seconds=[0,TRAIN_END/FPS],explicit_learning_seconds=[TRAIN_START/FPS,TRAIN_END/FPS],neutral_seed_frames=calibration,context_seconds=[CONTEXT_START/FPS,START/FPS],evaluation_seconds=[START/FPS,END/FPS],fps=FPS,
   model_body_offset_ms=400,unused_audio_tail_padding_ms=audio_padding_ms,delay_removed_from_both_media_ms=8000,
   input_pose_sha256=hashlib.sha256(poses[START:END].tobytes()).hexdigest(),
   body_pcm_sha256=hashlib.sha256(pcm[START*1600*2:END*1600*2]).hexdigest(),
   bank=lab.bank.report(),skin_training_updates=skin_updates,opening_training=profile,variants={})
  metadata['bank']['training_note']='Earlier source only, no loop or held-out-frame learning'
  for e in snapshot:cv2.imwrite(str(out/f"capture-{e['id']}.jpg"),e['observation'].image)
  print('Frozen bank',len(snapshot),'states; skin updates',skin_updates,'opening samples',profile['source_samples'],flush=True)
 finally:close(inner,cap);inner=worker=lab=None;trim_allocator()
 frames=END-START;expected=[];identity=None
 names=list(dict.fromkeys(['baseline','collect_only',*args.variants]))
 for name in names:
  title,settings=VARIANTS[name];inner=create(name!='baseline');cap=open_source();costs=[];hashes=[];counts=Counter();reasons=Counter();usage=[];latch=None
  encoder=None
  try:
   inner.worker.native_calibration_sampling=name in ('native_skin','combined')
   warm(inner,cap)
   current=hashlib.sha256(inner.worker.shape.tobytes()).hexdigest()
   if identity is None:identity=current
   if current!=identity:raise RuntimeError('Neutral identity geometry changed between variants')
   if name!='baseline':
    options=parse_options(dict(settings,frozen=True));inner.worker.configure_appearance(options);lab=inner.worker.mouth_lab
    lab.photo_budget_ms=args.photo_budget_ms
    lab.bank.entries=copy.deepcopy(snapshot);lab.bank.serial=max([e['id'] for e in snapshot],default=0);lab.bank.accepted=len(snapshot);lab.bank.freeze_id=1;lab.bank.frozen=True
    lab.source_range.clear();lab.driver_range.clear();lab.source_range.extend(ranges[0]);lab.driver_range.extend(ranges[1]);lab.scale=profile['scale'] if options.opening_fit else 1.
    lab.palette=copy.deepcopy(palette[options.palette]) if options.colour else {};lab.frozen_palette=copy.deepcopy(lab.palette)
    lab.palette_weights={key:1. for key in lab.palette};lab.material_mix=1. if lab.palette else 0.
    lab.base_light=None if source_light is None else source_light.copy()
    if options.skin and skin_updates:
     inner.worker.texture[:]=skin
     payload=np.ascontiguousarray(np.uint8(np.clip(skin,0,255))[::-1]).tobytes()
     for primitive in inner.worker.renderer.face_prims:primitive['tex'].write(payload,alignment=1)
     inner.worker.pose_cache=None
   # Actual preceding frames provide target-closure context, with evidence frozen.
   cap.set(cv2.CAP_PROP_POS_FRAMES,CONTEXT_START)
   for i in range(CONTEXT_START,START):
    ok,native=cap.read()
    if not ok:raise RuntimeError('Context ended early')
    draw(inner,native,i,poses[i],False)
   silent=out/(name+'-silent.mp4')
   encoder=subprocess.Popen(['ffmpeg','-v','error','-y','-threads','1','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r',str(FPS),'-i','pipe:0','-an',
      '-c:v','libx264','-threads','1','-preset','veryfast','-crf','16','-bf','0','-pix_fmt','yuv420p','-movflags','+faststart',str(silent)],stdin=subprocess.PIPE)
   for i in range(START,END):
    ok,native=cap.read()
    if not ok:raise RuntimeError('Evaluation ended early')
    lab=inner.worker.mouth_lab;before=(lab.counts['photo_frames'],lab.counts['photographed_interior_frames']) if lab else (0,0)
    image,state,alpha,cost=draw(inner,native,i,poses[i],False);costs.append(cost);hashes.append(hashlib.sha256(image.tobytes()).hexdigest())
    counts['frames']+=1;counts['replacement' if state.get('mouth_replaced') else 'original_only']+=1;reasons[state.get('reason') or state['state']]+=1
    j=i-START
    if name=='baseline':
     cv2.imwrite(str(canonical/f'{j:04}.png'),image,[cv2.IMWRITE_PNG_COMPRESSION,1]);cv2.imwrite(str(canonical/f'{j:04}-mask.png'),np.uint8(alpha>0)*255)
    else:
     base=cv2.imread(str(canonical/f'{j:04}.png'));support=cv2.imread(str(canonical/f'{j:04}-mask.png'),0)>0
     change=np.any(image!=base,axis=2);counts['changed_pixels']+=int(change.sum());counts['changed_frames']+=int(change.any())
     exterior=int((change&~(support|(alpha>0))).sum());counts['protected_exterior_changes']+=exterior
     if exterior:raise RuntimeError('Variant changed protected exterior pixels')
    if lab:
     photo=lab.counts['photo_frames']>before[0];oral=lab.counts['photographed_interior_frames']>before[1]
     counts['photo_frames']+=int(photo);counts['photo_interior_frames']+=int(oral)
     if lab.cost_disabled and latch is None:latch=lab.cost_latch_seq
     if oral and counts['photo_interior_frames'] in (1,10):cv2.imwrite(str(out/f'{name}-interior-{j}.png'),image)
     usage.append(dict(frame=i,time=i/FPS,photos=photo,interior=oral,donors=list(lab.last_usage),opening_scale=lab.scale))
    if j==120:cv2.imwrite(str(out/f'{name}-raw-still.png'),image)
    if j in (30,120,240):cv2.imwrite(str(out/f'{name}-frame-{j}.jpg'),image)
    encoder.stdin.write(image.tobytes())
   encoder.stdin.close();encoder.wait()
   if encoder.returncode:raise RuntimeError('Variant encode failed')
   if name=='baseline':expected=hashes
   if name=='collect_only' and hashes!=expected:raise RuntimeError('All-off evidence collection changed baseline pixels')
   if inner.worker.mouth_lab is not None:
    frozen=inner.worker.mouth_lab
    if [(e['id'],e['observation'].seq,e['observation'].content) for e in frozen.bank.entries]!=[(e['id'],e['observation'].seq,e['observation'].content) for e in snapshot]:raise RuntimeError('Frozen bank changed during evaluation')
    if list(frozen.source_range)!=ranges[0] or list(frozen.driver_range)!=ranges[1]:raise RuntimeError('Held-out frames taught the opening profile')
    if frozen.options.opening_fit and frozen.scale!=profile['scale']:raise RuntimeError('Frozen opening profile changed')
    if any(not np.array_equal(value,frozen.palette.get(key)) for key,value in frozen.frozen_palette.items()):raise RuntimeError('Frozen material palette changed')
    if any(e['observation'].seq>=CONTEXT_START for e in frozen.bank.entries):raise RuntimeError('Future source evidence entered the bank')
   row=dict(title=title,settings=settings,counts=dict(counts),reasons=dict(reasons),raw_hashes=hashes,identity_sha256=identity,
     render_median_ms=float(np.median(costs)),render_p95_ms=float(np.percentile(costs,95)),cost_guard_latch_source_frame=latch,
     applied_skin_updates=skin_updates if settings.get('skin') else 0,native_skin_capture=name in ('native_skin','combined'),usage=usage,
     lab=inner.worker.mouth_lab.report() if inner.worker.mouth_lab else None)
   metadata['variants'][name]=row
   (out/(name+'.json')).write_text(json.dumps(row,indent=2));(out/'progress.json').write_text(json.dumps({k:v['counts'] for k,v in metadata['variants'].items()},indent=2))
   print(name,dict(counts), 'p95',round(row['render_p95_ms'],1),flush=True)
  finally:
   if encoder and encoder.poll() is None:
    try:encoder.stdin.close()
    except (BrokenPipeError,ValueError):pass
    encoder.terminate();encoder.wait()
   close(inner,cap);del inner;trim_allocator()
 # Encode one shared French track, copied without re-encoding to every pair.
 audio=out/'common.pcm';audio.write_bytes(pcm[START*1600*2:END*1600*2])
 subprocess.run(['ffmpeg','-v','error','-y','-threads','1','-f','s16le','-ar','48000','-ac','1','-i',str(audio),'-c:a','aac','-b:a','160k',str(out/'common.m4a')],check=True)
 # Fixed mouth/chin detail rectangle across all frames and variants.
 pbody=points[START:END];lip_ids=[61,291,0,17,13,14,152]
 low=np.floor(np.nanmin(pbody[:,lip_ids],axis=(0,1))-[45,35]).astype(int);high=np.ceil(np.nanmax(pbody[:,lip_ids],axis=(0,1))+[45,25]).astype(int)
 low=np.maximum(low,0)//2*2;high=np.minimum(high,[W,H])//2*2
 metadata['detail_crop']=[int(low[0]),int(low[1]),int(high[0]-low[0]),int(high[1]-low[1])]
 (out/'report.json').write_text(json.dumps(metadata,indent=2));print('Portrait variants complete',out,flush=True)

if __name__=='__main__':main()
