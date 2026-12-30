"""Bounded, server-owned replay of the operator's prepared reference via Agora."""
import asyncio
import re
import multiprocessing
import math
import os
import signal
import sys
import time
from pathlib import Path

from .agora_transport import AgoraTransport
from .channel import rtc_token

LEAD_SECONDS=3
TAIL_SECONDS=8
FPS=30
RATE=48000


class ReferenceClip:
    def __init__(self, directory):
        self.directory=Path(directory)
        self.video=self.directory/'padded.h264'
        self.lead_seconds=LEAD_SECONDS
        self.audio=self.directory/'audio.pcm'
        self.preview=self.directory/'preview.mp4'
        if not self.video.is_file() or not self.audio.is_file():
            raise ValueError('Prepared reference clip is unavailable')
        size=self.audio.stat().st_size
        if size%2 or not 0<size<=RATE*2*40:
            raise ValueError('Invalid reference audio duration')
        self.duration=size/(RATE*2)

    def video_frames(self):
        if self.video.stat().st_size>16*1024*1024:raise ValueError('Reference video exceeds limit')
        data=self.video.read_bytes()
        offsets=[m.start() for m in re.finditer(rb'\x00\x00(?:\x00)?\x01\x09',data)]
        if not offsets:raise ValueError('Reference video needs access-unit delimiters')
        offsets[0]=0;offsets.append(len(data))
        frames=[data[a:b] for a,b in zip(offsets,offsets[1:])]
        if abs(len(frames)/FPS-(LEAD_SECONDS+self.duration+5))>.15:
            raise ValueError('Reference audio/video duration mismatch')
        return frames


class ReferencePublisher:
    def __init__(self, session, clip):
        self.session,self.clip=session,clip
        self.transport=None;self.task=None;self.closed=False;self.started=False

    async def start(self,preview_position_ms=None):
        if self.closed or self.started:raise ValueError('Reference source already started or closed')
        self.started=True;requested=time.monotonic()
        s=self.session;incoming=s.input_channel
        settings=dict(mode='publish',encoded_video=True,app_id=incoming.app_id,channel=incoming.channel,
            uid=incoming.source_uid,remote_uid='0',string_uids=False,
            token=rtc_token(s.args.app_id,s.args.certificate,incoming.channel,incoming.source_uid,publisher=True),
            width=640,height=360,fps=FPS,seconds=180)
        self.tail_seconds=max(TAIL_SECONDS,s.source_video_delay_ms//1000+2)
        settings['_tail_seconds']=self.tail_seconds
        settings['_loop']=bool(getattr(s,'reference_loop',False))
        settings['_media_seconds']=max(1,int(s.remaining_seconds())-3)
        settings['_preview_position_ms']=preview_position_ms
        settings['_requested_mono']=requested
        context=multiprocessing.get_context('spawn')
        parent,child=context.Pipe(duplex=False);self.connection=parent
        self.process=context.Process(target=_worker,args=(str(self.clip.directory),str(s.args.binary),
            str(s.work/'reference-publisher'),str(s.args.sdk_lib),settings,child),daemon=True)
        try:self.process.start()
        finally:child.close()
        for _ in range(350):
            if self.closed or s.closed:raise RuntimeError('Reference startup cancelled')
            if parent.poll():
                message=parent.recv()
                if 'epoch_ms' not in message:raise RuntimeError('Reference publisher failed')
                if s.source_window is not None:s.bind_source_window(message['epoch_ms'])
                self.info=dict(message,loop=settings['_loop'],duration_seconds=self.clip.duration)
                self.task=asyncio.create_task(self.monitor(),name='reference-publisher')
                return dict(lead_seconds=LEAD_SECONDS,duration_seconds=self.clip.duration,
                            tail_seconds=self.tail_seconds,start_epoch_ms=message['epoch_ms'],server_now_ms=int(time.time()*1000),
                            loop=settings['_loop'],content_offset_seconds=message.get('content_offset_seconds',0))
            if not self.process.is_alive():raise RuntimeError('Reference publisher exited')
            await asyncio.sleep(.1)
        raise TimeoutError('Reference publisher startup timeout')

    async def monitor(self):
        while self.process.is_alive():await asyncio.sleep(.2)
        self.process.join(0)
        if not self.closed and not self.session.closed:
            if self.process.exitcode:self.session.error='ReferenceSourceFailed'
            self.session.end_reason='reference_complete' if not self.process.exitcode else 'media_error'
            asyncio.create_task(self.session.close())

    async def run(self,frames,pcm,epoch,epoch_ms):
        loop=getattr(self,'loop',False)
        total=getattr(self,'media_seconds',150) if loop else LEAD_SECONDS+self.clip.duration+getattr(self,'tail_seconds',TAIL_SECONDS)
        offset=getattr(self,'content_offset_seconds',0)
        lead_frames=LEAD_SECONDS*FPS
        content_count=max(1,len(frames)-lead_frames-5*FPS)
        # Enter an arbitrary preview phase on its preceding IDR, during warm-up.
        transition=math.ceil((LEAD_SECONDS-(offset-math.floor(offset)))*FPS-1e-7)
        async def video():
            for index in range(round(total*FPS)):
                await asyncio.sleep(max(0,epoch+index/FPS-time.monotonic()))
                stamp=epoch_ms+round(index*1000/FPS)
                position=index/FPS-LEAD_SECONDS
                if index<transition:frame_index=min(index,len(frames)-1)
                elif not loop and position>=self.clip.duration:frame_index=len(frames)-1
                else:
                    phase=(offset+position)%self.clip.duration
                    frame_index=lead_frames+min(content_count-1,int(phase*FPS+1e-7))
                await self.transport.send(2,frames[frame_index],stamp,stamp,640,360)
        async def audio():
            for index in range(round(total*100)):
                await asyncio.sleep(max(0,epoch+index*.01-time.monotonic()))
                sample=(index-LEAD_SECONDS*100)*480
                if sample<0 or (not loop and sample>=len(pcm)//2):data=b''
                else:
                    start=(sample+round(offset*RATE))%(len(pcm)//2)*2
                    data=pcm[start:start+960]
                    if loop and len(data)<960:data+=pcm[:960-len(data)]
                stamp=epoch_ms+index*10
                await self.transport.send(1,data.ljust(960,b'\0'),stamp,stamp,RATE,1)
        jobs=[asyncio.create_task(video()),asyncio.create_task(audio())]
        try:
            await asyncio.gather(*jobs)
        except asyncio.CancelledError:raise
        except Exception:
            self.session.error='ReferenceSourceFailed'
            raise
        finally:
            for job in jobs:job.cancel()
            await asyncio.gather(*jobs,return_exceptions=True)
            # A separate close task avoids awaiting/cancelling our own feeder.
            if not self.session.closed:asyncio.create_task(self.session.close())

    async def close(self):
        self.closed=True
        if self.task and self.task is not asyncio.current_task():
            self.task.cancel();await asyncio.gather(self.task,return_exceptions=True)
        process=getattr(self,'process',None)
        if process and process.pid is not None:
            if process.is_alive():process.terminate()
            await asyncio.to_thread(process.join,5)
            if process.is_alive():
                try:os.killpg(process.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                await asyncio.to_thread(process.join,2)
            process.close();self.process=None
        connection=getattr(self,'connection',None)
        if connection:connection.close();self.connection=None


def _worker(directory,binary,work,library,settings,connection):
    """Independent pacing owner, like the established native reference trials."""
    os.setsid()
    async def run():
        tail=settings.pop('_tail_seconds',TAIL_SECONDS)
        loop=settings.pop('_loop',False);media_seconds=settings.pop('_media_seconds',150)
        preview_position=settings.pop('_preview_position_ms',None);requested=settings.pop('_requested_mono',time.monotonic())
        transport=AgoraTransport(binary,work,settings,library)
        task=asyncio.current_task();event_loop=asyncio.get_running_loop()
        event_loop.add_signal_handler(signal.SIGTERM,task.cancel)
        clip=ReferenceClip(directory)
        try:
            frames=clip.video_frames();pcm=clip.audio.read_bytes()
            await transport.start()
            epoch=time.monotonic()+1;epoch_ms=int(time.time()*1000)+1000
            content_offset=0 if preview_position is None else (preview_position/1000+epoch+LEAD_SECONDS-requested)%clip.duration
            connection.send({'epoch_ms':epoch_ms,'content_offset_seconds':content_offset})
            # Feed media in this worker; the controller only owns lifetime and slots.
            class Owner:
                closed=True
            feeder=ReferencePublisher(Owner(),clip);feeder.transport=transport;feeder.tail_seconds=tail;feeder.loop=loop;feeder.media_seconds=media_seconds;feeder.content_offset_seconds=content_offset
            await feeder.run(frames,pcm,epoch,epoch_ms)
        except asyncio.CancelledError:pass
        except Exception as error:
            print('Reference publisher failed: '+type(error).__name__,file=sys.stderr)
            raise SystemExit(1) from None
        finally:
            await transport.close();connection.close()
    asyncio.run(run())
