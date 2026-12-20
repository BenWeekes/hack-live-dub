"""One opt-in, bounded file → native Agora → live controller → native recording trial.

Run inside the existing mouth-live.slice. Private settings/media stay in ignored .run.
Each invocation creates one session, publishes a three-second silent calibration lead-in,
the selected clip, and a bounded silent tail. No automatic session restart is permitted.
"""
import argparse
import asyncio
from contextlib import suppress
import html
import json
import mmap
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
from aiohttp import ClientSession, ClientTimeout
from dotenv import dotenv_values
from live_dub.agora_transport import AgoraTransport, read_packet
from live_dub.channel import rtc_token
from live_dub.live_guard import snapshot, busy_reason

WIDTH, HEIGHT, FPS, RATE = 640, 360, 30, 48000
FRAME_BYTES = WIDTH * HEIGHT * 3 // 2
ROOT = Path(__file__).resolve().parents[1]


def slice_cpu():
    try:
        group=Path('/proc/self/cgroup').read_text().split('::',1)[1].strip()
        group=group.split('mouth-live.slice',1)[0]+'mouth-live.slice'
        path=Path('/sys/fs/cgroup')/group.lstrip('/')/'cpu.stat'
        return {key:int(value) for key,value in (line.split() for line in path.read_text().splitlines())
            if key in ('usage_usec','nr_periods','nr_throttled','throttled_usec')}
    except (OSError,ValueError,IndexError):return {}


def energetic_onset(pcm, threshold=160, minimum_ms=20):
    """First sustained 10ms-block energy onset; this is not a speech recognizer."""
    samples=np.frombuffer(pcm,'<i2').astype(np.float32)
    blocks=len(samples)//480
    if not blocks:return None
    rms=np.sqrt(np.mean(samples[:blocks*480].reshape(blocks,480)**2,axis=1))
    run=0
    for index,level in enumerate(rms):
        run=run+1 if level>=threshold else 0
        if run*10>=minimum_ms:return (index-run+1)*10
    return None


def energetic_end(pcm, threshold=160, minimum_ms=20):
    """End of the last sustained energetic run; excludes isolated final clicks."""
    samples=np.frombuffer(pcm,'<i2').astype(np.float32)
    blocks=len(samples)//480
    if not blocks:return None
    rms=np.sqrt(np.mean(samples[:blocks*480].reshape(blocks,480)**2,axis=1))
    run=0;end=None
    for index,level in enumerate(rms):
        run=run+1 if level>=threshold else 0
        if run*10>=minimum_ms:end=(index+1)*10
    return end


def dashboard(directory):
    trials=[]
    for path in sorted(directory.glob('*.json'),key=lambda p:p.stat().st_mtime):
        data=json.loads(path.read_text())
        if data.get('trial'):trials.append(data)
    def card(data):
        if data is None:return '<article><p>Pending: this provider/language has not completed yet.</p></article>'
        label=html.escape(data['trial']);counts=data.get('counts',{})
        details=html.escape(json.dumps(data,ensure_ascii=False,indent=2))
        media=data.get('video');pct=data.get('post_activation_replacement_pct')
        coverage='—' if pct is None else f'{pct:.1f}%'
        poster=' poster="'+html.escape(data['poster'])+'"' if data.get('poster') else ''
        video=(f'<video controls playsinline preload="none"{poster} src="{html.escape(media)}"></video>' if media
               else '<p>No recording: see the failure below.</p>')
        chapters=''
        sequence=data.get('language_sequence',[])
        if len(sequence)>1 and data.get('source_epoch_ms'):
            names=dict(en='English',zh='Chinese',fr='French',es='Spanish',ja='Japanese',de='German',tr='Turkish')
            for index,code in enumerate(sequence):
                absolute=data['source_epoch_ms']+(data['lead_seconds']+index*data.get('source_phase_seconds',data['clip_seconds']+data['tail_seconds']))*1000+data['source_video_delay_ms']
                seconds=max(0,(absolute-data['first_packet_clocks']['video']['present'])/1000-data.get('view_start_seconds',0))
                chapters+=f'<button type="button" data-seek="{seconds:.3f}">Play {names.get(code,code)} segment</button> '
        revision=html.escape(data.get('revision','unknown'))
        latency=data.get('latency',{})
        onset='not measured (provider pre-roll)' if latency.get('onset_status')=='provider_preroll_before_source_speech' else str(latency.get('first_playout_after_source_ms','—'))+' ms'
        if data.get('received_audio_onset',{}).get('after_source_ms') is not None:
            onset=str(data['received_audio_onset']['after_source_ms'])+' ms (received energetic onset)'
        median=data.get('render_median_ms')
        median='—' if median is None else f'{median:.1f}'
        translated=''.join(item.get('text','') if item.get('text','').startswith(' ') else ' '+item.get('text','') for item in data.get('captions',[]) if item.get('kind')=='translated').strip()
        transcript=('<details><summary>Provider translation transcript</summary><p>'+html.escape(translated)+'</p></details>') if translated else ''
        return f'''<article id="{label}"><h3>{label}</h3><p>{html.escape(data.get('status','unknown'))} ·
        model {html.escape(str(data.get('translation_model') or 'previous default'))} · generated {coverage} after calibration · first audio playout {onset} after source speech · protected holds {counts.get('neutral_hold_frames',0)} frames</p>
        {video}<p>{chapters}</p><p>Render median {median} ms · framing {html.escape(data.get('source_framing','room'))} ·
        <a href="https://github.com/BenWeekes/hack-live-dub/commit/{revision}">code {revision}</a></p>
        {transcript}<details><summary>Measurements and provider captions</summary><pre>{details}</pre></details></article>'''
    languages=[('fr','French'),('es','Spanish'),('de','German'),('en','English'),('zh','Chinese'),('ja','Japanese'),('tr','Turkish')]
    trials.sort(key=lambda data:(data.get('started_utc',''),data['trial']))
    latest={}
    for data in trials:
        if data['trial'].startswith(('v2-','v3-','v4-')) and data.get('selected',True):latest[(data['provider'],data['language'])]=data
    sections=[]
    for code,name in languages:
        sections.append(f'<section id="lang-{code}"><h2>{name}</h2><div class="pair"><div><h3>Palabra</h3>'+(card(latest.get(('palabra',code))) if code in ('fr','es','de') else '<article><p>Delta2 does not support this English-source pair. Gemini is tested alongside.</p></article>')+
                        '</div><div><h3>Gemini</h3>'+card(latest.get(('gemini',code)))+'</div></div></section>')
    history=''.join(card(data) for data in trials if data not in latest.values() and not data['trial'].startswith('switch-'))
    page='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Ben2 · Live Dub language review</title><style>body{font:16px system-ui;background:#10151d;color:#e8edf5;
max-width:1400px;margin:24px auto;padding:16px}video{width:100%;max-height:450px;background:#000}
article{border:1px solid #465166;border-radius:8px;padding:14px;margin:12px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere}
a{color:#a9d4ff}button{padding:8px;margin:3px;background:#203049;color:#eef;border:1px solid #789;border-radius:5px;cursor:pointer}summary{cursor:pointer}.pair{display:grid;grid-template-columns:1fr 1fr;gap:18px}section{margin:32px 0}
@media(max-width:800px){.pair{display:block}}h3{font-size:17px}p{line-height:1.5}</style>
<h1>Ben2 · Live Dub language review</h1><p><a href="../ben2-selected-20261219/">Selected German, Spanish and French clips with original English</a></p><p>Same source, two translation providers, seven target languages.
Each recording uses real-time native Agora publication, the deployed translation/A2C renderer, and a separate native Agora receiver.
These are measured engineering trials; generated-frame coverage and provider captions do not prove perceptual lip sync or translation accuracy.</p>
<p><b>Timing varies by recording.</b> Each report records the fixed source-video delay and first-audio timing. Historical takes can contain covers, speech cuts or freezes; they remain available for comparison.</p><nav><a href="#lang-fr">French</a> · <a href="#lang-es">Spanish</a> · <a href="#lang-de">German</a> · <a href="#lang-en">English</a> · <a href="#lang-zh">Chinese</a> · <a href="#lang-ja">Japanese</a> · <a href="#lang-tr">Turkish</a></nav><details><summary>Test setup and measurement limits</summary><p><b>Source preparation:</b> the 20.9-second clip uses a bounded silent calibration lead and drain; each report records their durations. Current pre-warmed tests use a ten-second lead excluded from viewing copies.
Face framing uses a fixed 1120×630 crop at (400,120) from the original 1920×1080 video, then scales to 640×360.
It gives the face enough pixels to calibrate. Room framing keeps the full image. The crop is in the source publisher.</p>
<p><b>Viewing:</b> current live output uses the exact original frame when a valid matching overlay is unavailable. Original mouth motion can therefore be visible. Earlier recordings used grey covers or closed-frame freezes and retain their original behavior.
Clips trim initial calibration only when its exact timestamp is available; view_start_seconds records that trim.
Current defaults are 4.5 seconds, with a separately configured Gemini buffer; historical delays differ. Provider latency varies. Source/counter timing includes lead-in and tail.
The first-audio measurement is a sustained energy onset (PCM16 RMS ≥160 for 20ms), not independent speech recognition or a per-word latency guarantee. No media autoplays; playing one clip pauses the others. Reload to see completed trials.</p></details>
<details><summary>Original source and face-framed input</summary><div class="pair"><video controls playsinline preload="none" src="source.mp4"></video>
<video controls playsinline preload="none" src="source-face.mp4"></video></div></details>
<details><summary>Changes under comparison</summary><ul><li>Explicit English output; Gemini echo is enabled for English.</li>
<li>Gemini phrase ends flush the buffered audio once.</li><li>Palabra rechecks the phrase boundary after command spacing.</li>
<li>A validated closed snapshot refreshes during long speech.</li><li>Native video uses 1200kbps; lower-face mask work is bounded to the patch rectangle.</li></ul>
<p>The requested Fable 5.2 review was read-only. Recordings, captions and measurements validate selected findings; broader lighting/occlusion work remains open.</p></details>'''
    switching=''.join(card(data) for data in trials if data['trial'].startswith('switch-'))
    (directory/'index.html').write_text(page+''.join(sections)+'<section><h2>Palabra live language switching</h2>'+switching+'</section><details><summary>Earlier iterations and baseline failures</summary>'+history+'</details><script src="../../review-player.js" defer></script></html>')


def annexb_access_units(data):
    offsets=[match.start() for match in re.finditer(rb'\x00\x00(?:\x00)?\x01\x09',data)]
    if not offsets:raise ValueError('Encoded fixture requires access-unit delimiters')
    offsets[0]=0;offsets.append(len(data))
    return [data[a:b] for a,b in zip(offsets,offsets[1:])]


async def encode_recording(video_path, audio_path, target, offset, trim=0):
    command = ['ffmpeg','-hide_banner','-loglevel','error','-threads','1',
               '-f','rawvideo','-pixel_format','yuv420p','-video_size','640x360','-framerate','30',
               '-i',str(video_path),'-itsoffset',str(round(offset,6)),
               '-f','s16le','-ar','48000','-ac','1','-i',str(audio_path),
               '-ss',str(round(trim,6)),'-c:v','libx264','-preset','veryfast','-crf','19','-threads','1',
               '-c:a','aac','-b:a','128k','-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-color_range','tv','-movflags','+faststart','-y',str(target)]
    process = await asyncio.create_subprocess_exec(*command,stderr=asyncio.subprocess.PIPE)
    _, error = await process.communicate()
    if process.returncode: raise RuntimeError('Recording encode failed: '+error.decode()[-300:])


async def trial(args):
    if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():
        raise SystemExit('Run this opt-in trial inside the existing mouth-live.slice')
    reason = busy_reason(snapshot(),admission=True)
    if reason: raise SystemExit(reason)
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}',args.label):raise SystemExit('Invalid trial label')
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}',args.batch):raise SystemExit('Invalid batch')
    private = ROOT/'.run'/'trials'/args.label
    private.mkdir(parents=True,exist_ok=True,mode=0o700)
    os.chmod(private,0o700)
    directory = ROOT/'.run'/'reviews'/args.batch
    directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    os.chmod(directory,0o700)
    settings = dotenv_values(ROOT/'.env')
    app_id, certificate = settings['AGORA_APP_ID'], settings.get('AGORA_APP_CERTIFICATE','')
    channel = 'ben2-trial-'+args.label+'-'+str(int(time.time()))
    config = dict(app_id=app_id,channel=channel,seconds=120,width=WIDTH,height=HEIGHT,fps=FPS,string_uids=False)
    native = ROOT/'.build'/'agora-bridge'
    sdk = ROOT/'.deps'/'agora-sdk'/'agora_sdk'
    source = AgoraTransport(native,private/'source',dict(config,mode='publish',encoded_video=args.encoded_source,uid='1101',remote_uid='0',
        token=rtc_token(app_id,certificate,channel,'1101',publisher=True,ttl=240)),sdk)
    receiver = None
    session_id = None
    tasks = []
    report = {}
    previous_captions=[];caption_events=[];switches=[]
    result = dict(trial=args.label,provider=args.provider,language=args.language,started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
                  revision=subprocess.check_output(['git','rev-parse','--short','HEAD'],cwd=ROOT,text=True).strip(),
                  source_tree_dirty=bool(subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=ROOT,text=True).strip()),
                  lead_seconds=args.lead,clip_seconds=0,tail_seconds=args.tail,source_framing=args.framing,
                  width=WIDTH,height=HEIGHT,
                  recording_clock='received audio sample clock and received video metadata',
                  bitrate_kbps=1200,
                  status='failed')
    body = dict(provider=args.provider,language=args.language,source='channel',video_recovery=args.video_recovery,
                input=dict(channel=channel,source_uid='1101',browser_uid='1104',observer_uid='1103'))
    if args.source_window:
        fixture=ROOT/'.run'/('ben2-wide' if args.framing=='wide' else 'ben2-framed' if args.framing=='face' else 'ben2-fixture')
        duration=min((fixture/'video.i420').stat().st_size/FRAME_BYTES/FPS,(fixture/'audio.pcm').stat().st_size/(RATE*2))
        body['source_window']=dict(lead_ms=args.lead*1000,duration_ms=round(duration*1000))
    headers = {'Origin':'https://sa-dev.agora.io','X-Live-Dub-User':'local-media-trial'}
    base = 'http://127.0.0.1:8878'
    async with ClientSession(headers=headers,timeout=ClientTimeout(total=75)) as http:
        async def api(path,payload=None):
            async with http.request('GET' if payload is None else 'POST',base+path,json=payload) as response:
                if response.status!=200:
                    # Server errors are already sanitized; tokens are never printed.
                    raise RuntimeError(f'Controller {response.status}: '+(await response.text())[:150])
                return await response.json()
        try:
            await source.start()
            started = await api('/api/start',body)
            session_id = started['id']
            if (started['width'],started['height'])!=(WIDTH,HEIGHT):raise ValueError('Controller and trial resolutions differ')
            result['media_epoch_ms']=started.get('epoch_ms')
            result['source_video_delay_ms']=started.get('source_video_delay_ms',2000)
            result['translation_model']=started.get('translation_model')
            result['render_headroom_ms']=started.get('render_headroom_ms')
            result['render_fps']=started.get('render_fps')
            result['video_fps']=started.get('fps')
            result['audio_continuation_ms']=started.get('audio_continuation_ms')
            result['provider_input_chunk_ms']=started.get('provider_input_chunk_ms')
            result['processing_region']=started.get('processing_region')
            out = started['output']
            receiver = AgoraTransport(native,private/'receiver',dict(config,mode='subscribe',
                app_id=out['app_id'],channel=out['channel'],uid='1105',remote_uid=str(out['publisher_uid']),
                token=rtc_token(app_id,certificate,out['channel'],'1105',publisher=False,ttl=240)),sdk)
            await receiver.start()
            raw_video, raw_audio = private/'received.i420', private/'received.pcm'
            clocks = {}
            received = dict(video_frames=0,audio_samples=0)
            black_stamps=[]

            async def record():
                with raw_video.open('wb') as vf,raw_audio.open('wb') as af:
                    last=None;index=0
                    while True:
                        kind,capture,present,a,b,data=await read_packet(receiver.media)
                        arrival=time.monotonic()
                        key='audio' if kind==1 else 'video'
                        clocks.setdefault(key,dict(arrival=arrival,capture=capture,present=present))
                        if kind==1:
                            af.write(data);received['audio_samples']+=len(data)//2
                        else:
                            if (a,b)!=(WIDTH,HEIGHT):raise ValueError('Recording video dimensions changed')
                            if float(np.frombuffer(data,np.uint8,count=WIDTH*HEIGHT).mean())<18:
                                black_stamps.append(present if present>0 else capture)
                            anchor=clocks['video']['present']
                            wanted=max(index,round((present-anchor)*FPS/1000)) if present>=anchor>0 else index
                            if wanted-index>FPS*3:raise ValueError('Recording timestamp discontinuity')
                            while index<wanted and last is not None:vf.write(last);index+=1
                            vf.write(data);last=data;index+=1;received['video_frames']+=1

            async def poll():
                nonlocal report,previous_captions
                while True:
                    report=await api('/api/session/'+session_id)
                    current=report.get('captions',[])
                    overlap=0
                    for count in range(1,min(len(previous_captions),len(current))+1):
                        if previous_captions[-count:]==current[:count]:overlap=count
                    caption_events.extend(dict(item,observed_s=report.get('elapsed_s'),language=report.get('language')) for item in current[overlap:])
                    previous_captions=current
                    if report['closed']:raise RuntimeError('Media session ended: '+str(report.get('error_details') or report.get('end_reason')))
                    await asyncio.sleep(.5)

            tasks=[asyncio.create_task(record()),asyncio.create_task(poll())]
            fixture=ROOT/'.run'/('ben2-wide' if args.framing=='wide' else 'ben2-framed' if args.framing=='face' else 'ben2-fixture')
            with (fixture/'video.i420').open('rb') as file:
                video=mmap.mmap(file.fileno(),0,access=mmap.ACCESS_READ)
                pcm=(fixture/'audio.pcm').read_bytes()
                frames=len(video)//FRAME_BYTES
                duration=min(frames/FPS,len(pcm)/(RATE*2))
                if not 0<duration<=40:raise ValueError('Use a source clip no longer than 40 seconds')
                encoded=None
                if args.encoded_source:
                    if args.repeat>1 or args.switch_to or args.framing!='room' or args.tail!=5:raise ValueError('Encoded fixture requires room framing, one replay and five-second tail')
                    encoded=annexb_access_units((fixture/('padded.h264' if args.lead==3 else f'padded-lead{args.lead}.h264')).read_bytes())
                result['encoded_source']=bool(encoded)
                result['clip_seconds']=round(duration,3)
                lead=args.lead
                if args.repeat>1 and args.switch_to:raise ValueError('Repeat and language switching are separate trials')
                sequence=[args.language]*args.repeat if args.repeat>1 else [args.language]+args.switch_to
                phase=duration if args.repeat>1 else duration+args.tail
                total=lead+len(sequence)*phase+(args.tail if args.repeat>1 else 0)
                if total>100:raise ValueError('Keep an explicit switching trial below 100 media seconds')
                result['language_sequence']=sequence
                result['repeat_count']=args.repeat
                result['source_phase_seconds']=round(phase,3)
                result['source_content_seconds']=round(duration*len(sequence),3)
                epoch=time.monotonic()+.1
                cpu_started=slice_cpu();cpu_wall=time.monotonic()
                epoch_ms=int(time.time()*1000)+100
                result['source_epoch_ms']=epoch_ms
                if args.source_window:
                    await api('/api/session/'+session_id+'/source-window',dict(start_epoch_ms=epoch_ms))

                async def video_send():
                    for index in range(round(total*FPS)):
                        await asyncio.sleep(max(0,epoch+index/FPS-time.monotonic()))
                        elapsed=index/FPS-lead
                        position=0 if elapsed<0 else elapsed%phase
                        if args.repeat>1 and elapsed>=len(sequence)*duration:position=duration
                        source_index=max(0,min(frames-1,int(position*FPS)))
                        data=encoded[index] if encoded else video[source_index*FRAME_BYTES:(source_index+1)*FRAME_BYTES]
                        stamp=epoch_ms+round(index*1000/FPS)
                        await source.send(2,data,stamp,stamp,WIDTH,HEIGHT)

                async def audio_send():
                    for index in range(round(total*100)):
                        await asyncio.sleep(max(0,epoch+index*.01-time.monotonic()))
                        elapsed=index*.01-lead
                        position=-1 if elapsed<0 else elapsed%phase
                        if args.repeat>1 and elapsed>=len(sequence)*duration:position=-1
                        offset=round(position*RATE)*2
                        data=pcm[offset:offset+960] if 0<=offset<len(pcm) else b''
                        data=data.ljust(960,b'\0')
                        stamp=epoch_ms+index*10
                        await source.send(1,data,stamp,stamp,RATE,1)

                async def switch_control():
                    if args.repeat>1:return
                    for index,target in enumerate(sequence[1:],1):
                        request_at=lead+(index-1)*phase+min(5,duration*.5)
                        await asyncio.sleep(max(0,epoch+request_at-time.monotonic()))
                        await api('/api/session/'+session_id+'/language',dict(language=target))
                        deadline=epoch+lead+index*phase-.2
                        while time.monotonic()<deadline:
                            state=await api('/api/session/'+session_id)
                            if state['language']==target and not state['language_switch']['pending']:
                                switches.append(dict(target=target,requested_s=round(request_at,3),ready_s=round(time.monotonic()-epoch,3),events=state['language_switch']['events']))
                                break
                            await asyncio.sleep(.25)
                        else:raise RuntimeError('Language switch did not settle before the next source replay')
                send_tasks=[asyncio.create_task(video_send()),asyncio.create_task(audio_send()),asyncio.create_task(switch_control())]
                tasks.extend(send_tasks)
                done,_=await asyncio.wait(tasks,return_when=asyncio.FIRST_EXCEPTION,timeout=total+3)
                for task in done:
                    if task.exception():raise task.exception()
                await asyncio.gather(*send_tasks)
                cpu_finished=slice_cpu()
                result['shared_slice_cpu']=dict(wall_seconds=round(time.monotonic()-cpu_wall,3),
                    deltas={key:cpu_finished[key]-value for key,value in cpu_started.items() if key in cpu_finished},
                    scope='Combined two-core slice: service, provider work and native sender/receiver; not renderer CPU alone')
                video.close()
            report=await api('/api/session/'+session_id)
            for task in tasks:task.cancel()
            await asyncio.gather(*tasks,return_exceptions=True)
            await api('/api/session/'+session_id+'/stop',{})
            session_id=None
            result.update({k:report.get(k) for k in ['counts','render_median_ms','render_p95_ms',
                'post_activation_replacement_pct','latency','render_reasons','published_reasons','reset_counts','ledger','audio_delivery','source_timing','source_clock_fallbacks','source_publish_offset_ms','source_clock','video_fps','render_fps','video_recovery','render_finish_lateness_p95_ms']})
            result['captions']=caption_events or report.get('captions',[])
            result['switch_checks']=switches
            result['language_switch']=report.get('language_switch')
            result['received']=received
            first=report.get('first_replacement_ms')
            if first is not None and started.get('epoch_ms'):
                result['black_frames_after_activation']=sum(stamp>=started['epoch_ms']+first for stamp in black_stamps)
            result['first_packet_clocks']={k:{x:v[x] for x in ['capture','present']} for k,v in clocks.items()}
            a,v=clocks['audio'],clocks['video']
            # Use preserved media timestamps if both streams carry the publication epoch.
            if abs(a['present']-v['present'])<60000 and a['present']>1_000_000_000_000:
                offset=(a['present']-v['present'])/1000
            else:
                offset=a['arrival']-v['arrival']
                result['recording_clock']='audio sample clock; first-stream alignment by receipt time'
            onset=energetic_onset(raw_audio.read_bytes())
            ending=energetic_end(raw_audio.read_bytes())
            published_onset=report.get('source_timing',{}).get('first_published_energy_ms')
            if onset is not None and published_onset is not None and report.get('epoch_ms'):
                # Audio observer PTS is not the video's preserved LDT1 clock.
                # Anchor the received sample clock once to the same published
                # energetic onset, without stretching, dropping or reordering samples.
                offset=(report['epoch_ms']+published_onset-onset-v['present'])/1000
                result['recording_clock']='received video PTS; received audio sample clock anchored to published PCM onset'
                result['recording_audio_offset_ms']=round(offset*1000,1)
            if ending is not None:
                source_end=epoch_ms+(lead+(len(sequence)-1)*phase+duration)*1000+(report.get('source_publish_offset_ms') or 0)
                end_delay=a['capture']+ending-source_end
                result['received_audio_end']=dict(after_source_end_ms=round(end_delay,1),
                    past_delayed_source_window_ms=round(max(0,end_delay-result['source_video_delay_ms']),1),
                    alignment='subscriber sample clock; sustained energy, not independent words')
            if onset is not None and report.get('latency',{}).get('first_source_speech_ms') is not None and started.get('epoch_ms'):
                delta=a['capture']+onset-started['epoch_ms']-report['latency']['first_source_speech_ms']
                result['received_audio_onset']=dict(after_source_ms=round(delta,1),within_source_delay=0<=delta<=result['source_video_delay_ms'],budget_ms=result['source_video_delay_ms'],threshold_pcm16_rms=160,minimum_run_ms=20,alignment='subscriber render clock versus server source receipt; first energetic onset, not independent STT')
            target=directory/(args.label+'.mp4')
            trim=max(0,((started.get('epoch_ms') or v['present'])+(report.get('first_replacement_ms') or 0)-v['present'])/1000) if report.get('first_replacement_ms') is not None else 0
            result['view_start_seconds']=round(trim,3)
            await encode_recording(raw_video,raw_audio,target,offset,trim)
            if args.source_window:
                # Remove test preparation, preserving every energetic translated ending.
                # Any real overrun stays visible instead of being cut to fake a timing pass.
                decoded=await asyncio.create_subprocess_exec('ffmpeg','-v','error','-threads','1','-i',str(target),
                    '-vn','-ac','1','-ar','48000','-f','s16le','-',stdout=asyncio.subprocess.PIPE)
                encoded_pcm,_=await decoded.communicate()
                if decoded.returncode:raise RuntimeError('Cannot measure viewing window')
                window=max(0,(epoch_ms+(lead+result['source_video_delay_ms']/1000)*1000+(report.get('source_publish_offset_ms') or 0)-v['present'])/1000-trim)
                last=energetic_end(encoded_pcm)
                overrun=max(0,(last/1000 if last is not None else 0)-window-duration)
                strict=started.get('timing_policy')=='source_slots'
                result['received_audio_overrun_ms']=round(overrun*1000,1)
                if strict and not report.get('source_timing',{}).get('finite_window_enforced'):raise RuntimeError('Published PCM crossed or lacked its source deadline')
                if strict and overrun>.04:raise RuntimeError('Received speech exceeded the calibrated source window')
                length=duration if strict else duration+overrun+(.15 if overrun else 0)
                full=target.with_name(args.label+'-full.mp4');target.rename(full)
                process=await asyncio.create_subprocess_exec('ffmpeg','-v','error','-threads','1','-ss',str(window),
                    '-i',str(full),'-t',str(length),'-c:v','libx264','-preset','veryfast','-crf','19','-threads','1',
                    '-c:a','aac','-b:a','128k','-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-color_range','tv','-movflags','+faststart','-y',str(target))
                if await process.wait():raise RuntimeError('Cannot encode viewing window')
                result.update(full_video=full.name,view_start_seconds=round(trim+window,3),
                    viewing_duration_seconds=round(length,3),speech_overrun_ms=round(overrun*1000,1),
                    viewing_policy='fixed delayed source window; live deadline cuts, no offline speed change' if strict else 'delayed source window plus complete translated ending; no speed change')
            result['video']=target.name
            poster=target.with_suffix('.jpg')
            process=await asyncio.create_subprocess_exec('ffmpeg','-hide_banner','-loglevel','error','-threads','1','-ss','0','-i',str(target),'-frames:v','1','-threads','1','-y',str(poster))
            if await process.wait()==0:result['poster']=poster.name
            if not args.keep_raw:
                raw_video.unlink(missing_ok=True);raw_audio.unlink(missing_ok=True)
            counts=report.get('counts',{})
            result['status']=('completed' if counts.get('replacement_frames',0)>0 else 'audio_only_no_replacement') if counts.get('translated_samples',0)>0 else 'no_translated_audio'
        except Exception as error:
            result['error']=str(error)[:250]
        finally:
            for task in tasks:task.cancel()
            await asyncio.gather(*tasks,return_exceptions=True)
            if session_id:
                with suppress(Exception):await api('/api/session/'+session_id+'/stop',{})
            await source.close()
            if receiver:await receiver.close()
            (private/'report.json').write_text(json.dumps(report,indent=2))
            (directory/(args.label+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2))
            dashboard(directory)
            print(json.dumps({k:result.get(k) for k in ['trial','status','error','video','received','post_activation_replacement_pct','render_median_ms']}),flush=True)
    return result['status']=='completed'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--provider',choices=['palabra','gemini'],required=True)
    p.add_argument('--language',required=True)
    p.add_argument('--video-recovery',choices=['original','hold_overlay','freeze_frame'],default='original')
    p.add_argument('--label',required=True)
    p.add_argument('--batch',default='ben2-20261219')
    p.add_argument('--switch-to',nargs='*',default=[],help='Explicit ordered targets, replaying the source after each acknowledged switch')
    p.add_argument('--repeat',type=int,choices=[1,2,3],default=1,help='Replay continuously with no inserted silence between source copies')
    p.add_argument('--encoded-source',action='store_true',help='Use prepared no-B-frame Annex-B fixture to avoid live source encoding CPU')
    p.add_argument('--keep-raw',action='store_true',help='Retain large private raw receiver media after encoding')
    p.add_argument('--source-window',action='store_true',help='Remove test padding, retaining and measuring genuine translated speech overrun')
    p.add_argument('--framing',choices=['room','face','wide'],default='room')
    p.add_argument('--tail',type=int,choices=range(5,16),default=10)
    p.add_argument('--lead',type=int,choices=range(3,11),default=3,help='Silent pre-warm period excluded from the final content window')
    args=p.parse_args()
    if args.source_window and (args.repeat>1 or args.switch_to):p.error('--source-window requires one source replay')
    if args.framing=='wide':
        global WIDTH,HEIGHT,FRAME_BYTES
        WIDTH,HEIGHT=1280,720
        FRAME_BYTES=WIDTH*HEIGHT*3//2
    raise SystemExit(0 if asyncio.run(trial(args)) else 1)


if __name__=='__main__':main()
