"""One continuous Palabra capture, then explicit offline source-timestamp slots.

This visual-comparison preparation preserves phrases across short source pauses.
It does not change the deployed streaming controller or claim live deadline success.
"""
import argparse,asyncio,hashlib,json,os,time
from pathlib import Path
from collections import OrderedDict
import numpy as np,soxr
from live_dub.palabra_translate import PalabraTranslation,credentials
from live_dub.source_slots import SourceSlots,RATE
from live_dub.pcm_ledger import PcmLedger
ROOT=Path(__file__).resolve().parents[1]

async def capture(args):
 if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():raise SystemExit('Run inside mouth-live.slice')
 source=args.source_cache.resolve();cache=args.cache.resolve()
 if ROOT/'.run' not in cache.parents or ROOT/'.run/reviews' in cache.parents:raise SystemExit('Use unserved private runtime cache')
 if (cache/'translation.json').exists():raise SystemExit('Preserve completed capture; use another cache')
 cache.mkdir(parents=True,exist_ok=True,mode=0o700)
 source_binding=json.loads((source/'binding.json').read_text())
 if source_binding['language']!=args.language:raise SystemExit('Source cache language differs from requested translation')
 capture_binding=dict(original_source_sha256=source_binding['source_sha256'],source_pcm_sha256=hashlib.sha256((source/'source16.pcm').read_bytes()).hexdigest(),native_video_sha256=hashlib.sha256((source/'native.mp4').read_bytes()).hexdigest(),language=args.language,model='delta2',seconds=source_binding['seconds'])
 binding_file=cache/'capture-binding.json'
 if binding_file.exists() and json.loads(binding_file.read_text())!=capture_binding:raise SystemExit('Provider capture source/language binding mismatch')
 if not binding_file.exists() and ((cache/'provider-capture.json').exists() or (cache/'provider-capture.npz').exists()):raise SystemExit('Unbound provider capture: use a new cache')
 binding_file.write_text(json.dumps(capture_binding,indent=2))
 if (cache/'binding.json').exists() and json.loads((cache/'binding.json').read_text())!=source_binding:raise SystemExit('Native cache source binding mismatch')
 (cache/'binding.json').write_text(json.dumps(source_binding,indent=2))
 for name in ('native.mp4','source16.pcm','points.npy','calibration.json'):
  if not (cache/name).exists():os.link(source/name,cache/name)
 raw=(cache/'source16.pcm').read_bytes();seconds=json.loads((source/'binding.json').read_text())['seconds']
 if not 0<=len(raw)-round(seconds*32000)<=1600:raise SystemExit('Source PCM duration mismatch')
 raw=raw[:round(seconds*32000)]
 if not 1<=seconds<=60:raise SystemExit('Bound capture to 60s of source speech')
 groups=OrderedDict();translated_ranges={};source_ranges={};events=[];captions=[];current=[None];epoch=[None];samples_total=[0]
 def clock():return (time.monotonic()-epoch[0])*1000 if epoch[0] is not None else 0.
 async def audio(samples,last=False):
  key=current[0]
  if key is None:raise RuntimeError('Missing provider audio ownership')
  samples_total[0]+=len(samples)
  if samples_total[0]>180*24000:raise RuntimeError('Provider output bound exceeded')
  item=groups.setdefault(key,dict(chunks=[],first_arrival_ms=clock(),last=False));item['chunks'].append(samples.copy());item['last']|=bool(last)
 async def caption(kind,text):captions.append(dict(kind=kind,text=text))
 adapter=PalabraTranslation(credentials(args.env),args.language,audio,caption,model='delta2',input_chunk_ms=320)
 original=adapter.body
 def body(message):
  data=original(message);kind=message.get('message_type');tr=data.get('transcription') or {}
  if kind=='output_audio_data':
   ident=data.get('transcription_id');part=data.get('translation_part_id',0)
   if not isinstance(ident,str) or not ident:raise RuntimeError('Missing provider transcription ID')
   current[0]=(ident,str(part))
  if isinstance(tr,dict) and kind in ('partial_transcription','validated_transcription','partial_translated_transcription','translated_transcription'):
   ident=tr.get('transcription_id');part=str(tr.get('translation_part_id',0));ranges=[]
   for segment in tr.get('segments',[]):
    if isinstance(segment,dict):
     a,b=segment.get('start'),segment.get('end')
     if type(a) in (float,int) and type(b) in (float,int) and 0<=a<=b<=seconds+15:ranges.append((float(a),float(b)))
   if isinstance(ident,str) and ranges:
    target=translated_ranges if 'translated' in kind else source_ranges;key=(ident,part) if 'translated' in kind else ident
    lo=min(a for a,b in ranges);hi=max(b for a,b in ranges)
    old=target.get(key,(lo,hi));target[key]=(min(old[0],lo),max(old[1],hi))
  return data
 adapter.body=body;receiver=None
 capture_meta=cache/'provider-capture.json';capture_pcm=cache/'provider-capture.npz'
 if capture_meta.exists() and capture_pcm.exists():
  saved=json.loads(capture_meta.read_text());arrays=np.load(capture_pcm,allow_pickle=False)
  for i,row in enumerate(saved['groups']):groups[tuple(row['key'])]=dict(chunks=[arrays[f'g{i}']],first_arrival_ms=row['first_arrival_ms'],last=row['last'])
  source_ranges={row['id']:tuple(row['range']) for row in saved['source_ranges']}
  translated_ranges={tuple(row['key']):tuple(row['range']) for row in saved['translated_ranges']};captions=saved['captions']
 else:
  try:
   await adapter.start();receiver=asyncio.create_task(adapter.receive());epoch[0]=time.monotonic()+.1
   blocks=round((seconds+12)*50)
   for i in range(blocks):
    await asyncio.sleep(max(0,epoch[0]+i*.02-time.monotonic()))
    if receiver.done():await receiver
    await adapter.send(raw[i*640:(i+1)*640].ljust(640,b'\0'))
   if receiver.done():await receiver
  finally:
   if receiver:receiver.cancel();await asyncio.gather(receiver,return_exceptions=True)
   await adapter.close()
  np.savez_compressed(capture_pcm,**{f'g{i}':np.concatenate(row['chunks']) if row['chunks'] else np.zeros(0,'f4') for i,row in enumerate(groups.values())})
  capture_meta.write_text(json.dumps(dict(groups=[dict(key=list(key),first_arrival_ms=row['first_arrival_ms'],last=row['last']) for key,row in groups.items()],
    source_ranges=[dict(id=key,range=value) for key,value in source_ranges.items()],translated_ranges=[dict(key=list(key),range=value) for key,value in translated_ranges.items()],captions=captions)))
 # Parts can repeat their utterance's source origin. Concatenate those parts under
 # the provider's exact utterance ID; never invent a start for each sub-part.
 utterances=OrderedDict()
 for (ident,part),data in groups.items():utterances.setdefault(ident,[]).append((part,data))
 ordered=[];unmapped=[]
 for ident,parts in utterances.items():
  ranges=[value for (base,part),value in translated_ranges.items() if base==ident]
  timeline=source_ranges.get(ident)
  if timeline is None and ranges:timeline=(min(a for a,b in ranges),max(b for a,b in ranges))
  if timeline is None:unmapped.append(ident);continue
  if timeline[0]>=seconds:continue
  parts.sort(key=lambda pair:(0,int(pair[0])) if pair[0].isdigit() else (1,pair[0]))
  if not parts[-1][1]['last']:raise RuntimeError('Provider utterance did not finish before capture ended')
  native=np.concatenate([chunk for part,data in parts for chunk in data['chunks']])
  output=soxr.resample(native,24000,RATE)
  ordered.append(dict(id=ident,part='all',start=round(timeline[0]*RATE),source_end=round(timeline[1]*RATE),pcm=np.rint(np.clip(output,-1,1)*32767).astype('<i2').tobytes(),arrival=min(data['first_arrival_ms'] for part,data in parts)))
 if unmapped or not ordered:raise RuntimeError('Unmapped translated source timestamps; cannot schedule honestly')
 ordered.sort(key=lambda row:row['start'])
 if len({row['start'] for row in ordered})!=len(ordered):raise RuntimeError('Overlapping provider utterance origins need explicit ownership')
 slots=SourceSlots(max_rate=1.3,delay_ms=8000);slots.limit_source(round(seconds*RATE))
 for index,row in enumerate(ordered):
  slots.open(index,row['start'])
 for index,row in enumerate(ordered):
  end=ordered[index+1]['start'] if index+1<len(ordered) else round(seconds*RATE)
  slots.progress(index,end,final=True);slots.audio(index,row['pcm'],last=True)
 ledger=PcmLedger();all_pcm=bytearray();end=round(seconds*RATE)+slots.delay
 while ledger.tail<end:
  until=min(end,ledger.tail+960);ledger.append(slots.commit(ledger.tail,until));n=ledger.tail-ledger.readers['publisher'].sample
  published=ledger.read('publisher',n);model=ledger.read('model',n)
  if published!=model:raise AssertionError('Model/publication PCM mismatch')
  all_pcm.extend(published)
 if slots.counts.get('admitted_utterances',0)!=len(ordered):raise RuntimeError('Incomplete offline source-slot admission')
 result=bytes(all_pcm)[slots.delay*2:]
 if np.sqrt(np.mean(np.frombuffer(result,'<i2').astype('f4')**2))<50:raise RuntimeError('No usable translated speech')
 (cache/'dub.pcm').write_bytes(result);(cache/'delayed.pcm').write_bytes(all_pcm)
 report=dict(provider='palabra',model='delta2',language=args.language,delay_ms=8000,pcm=ledger.evidence(),slots=slots.evidence(),errors=[],
  mode='continuous provider capture, then offline provider-timestamp source slots',
  note='Not a live commit/deadline trial. Same fixed onsets and bounded 1.3x fitting; clipped tails remain possible.',
  parts=[dict(id=r['id'],part=r['part'],source_start_ms=r['start']/48,source_end_ms=r['source_end']/48,received_pcm_ms=len(r['pcm'])/96,first_arrival_ms=r['arrival'],first_arrival_margin_at_live_headroom_ms=r['start']/48+8000-2240-r['arrival']) for r in ordered])
 (cache/'captions-private.json').write_text(json.dumps(captions,ensure_ascii=False));(cache/'translation.json').write_text(json.dumps(report,indent=2))
 print('Continuous capture ready',len(ordered),'parts; voiced ms',slots.counts.get('played_samples',0)/48,'unmapped',len(unmapped),flush=True)

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source-cache',type=Path,required=True);p.add_argument('--cache',type=Path,required=True);p.add_argument('--env',type=Path,default=ROOT/'.env');p.add_argument('--language',choices=['fr','es','de'],default='fr')
 asyncio.run(capture(p.parse_args()))
