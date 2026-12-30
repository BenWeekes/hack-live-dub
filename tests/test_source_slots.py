"""Source timing invariants independent of RTC and paid provider calls."""
import asyncio
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock
import numpy as np
from live_dub.source_slots import SourceSlots,MediaClock,RATE,DELAY
from live_dub.pcm_ledger import PcmLedger
from live_dub.slotted_translation import SlottedTranslation
from live_dub.live_session import LiveSession


def pcm(count,value=1000):return np.full(count,value,'<i2').tobytes()


class SlotChecks(unittest.TestCase):
    def test_fixed_start_tail_cut_and_next_utterance_never_moves(self):
        s=SourceSlots();s.open('a',0);s.progress('a',RATE,True)
        s.audio('a',pcm(3*RATE,1000))
        s.open('b',RATE);s.progress('b',2*RATE,True)
        s.audio('b',pcm(RATE,-2000))
        out=np.frombuffer(s.commit(0,DELAY+2*RATE),'<i2')
        self.assertFalse(np.any(out[:DELAY]))
        self.assertTrue(np.all(out[DELAY+480:DELAY+RATE-480]==1000))
        self.assertTrue(np.all(out[DELAY+RATE+480:DELAY+2*RATE-480]==-2000))
        self.assertEqual(s.evidence()['starts'][1]['playout_start_ms'],(DELAY+RATE)*1000/RATE)

    def test_missing_start_drops_whole_utterance_even_when_audio_arrives_later(self):
        s=SourceSlots();s.open('late',0);s.progress('late',RATE,True)
        self.assertFalse(any(s.commit(0,DELAY+480)))
        s.audio('late',pcm(RATE))
        self.assertFalse(any(s.commit(DELAY+480,DELAY+RATE)))
        self.assertEqual(s.counts['missed_start_utterances'],1)

    def test_stall_commits_silence_and_resumes_only_inside_its_own_slot(self):
        s=SourceSlots();s.open(1,0);s.progress(1,RATE,True)
        s.audio(1,pcm(960))
        first=s.commit(0,DELAY+1920)
        s.audio(1,pcm(2*RATE))
        second=s.commit(DELAY+1920,DELAY+RATE)
        tail=s.commit(DELAY+RATE,DELAY+RATE+480)
        self.assertFalse(any(first[-960*2:]))
        self.assertTrue(any(second));self.assertFalse(any(tail))
        self.assertEqual(s.counts['in_slot_silence_samples'],960)
        self.assertGreater(s.counts['tail_samples_dropped'],0)

    def test_model_and_publisher_read_identical_cut_pcm(self):
        s=SourceSlots();s.open(1,0);s.progress(1,RATE,True);s.audio(1,pcm(2*RATE))
        ledger=PcmLedger()
        for start in range(0,DELAY+RATE,480):
            ledger.append(s.commit(start,start+480))
            ledger.read('publisher',480)
            if ledger.readers['publisher'].sample%1920==0:ledger.read('model',1920)
        remainder=ledger.tail-ledger.readers['model'].sample
        ledger.read('model',remainder)
        self.assertTrue(ledger.evidence()['identical_pcm'])

    def test_next_source_start_clamps_previous_tail(self):
        s=SourceSlots();s.open(1,0);s.progress(1,2*RATE,True);s.audio(1,pcm(2*RATE))
        s.open(2,RATE);s.progress(2,2*RATE,True);s.audio(2,pcm(RATE,-3000))
        out=np.frombuffer(s.commit(0,DELAY+2*RATE),'<i2')
        self.assertLess(out[DELAY+RATE+1000],0)

    def test_source_timestamp_restart_recovers_instead_of_freezing_forever(self):
        clock=MediaClock();clock.sample(10000,0)
        for i in range(3):stamp=clock.sample(70000+i*20,4800+i*960)
        self.assertEqual(clock.resets,1)
        self.assertEqual(stamp,6720)

    def test_capture_clock_preserves_cadence_through_arrival_bursts(self):
        clock=MediaClock()
        self.assertEqual(clock.sample(10000,0),0)
        self.assertEqual(clock.sample(10033,48*200),33*48)
        self.assertEqual(clock.sample(10067,48*201),67*48)
        self.assertEqual(clock.sample(0,999),999)
        self.assertEqual(clock.fallbacks,1)


class ConnectionChecks(unittest.IsolatedAsyncioTestCase):
    async def test_provider_delay_and_fitting_settings_are_independent(self):
        with tempfile.TemporaryDirectory() as directory:
            args=SimpleNamespace(work=Path(directory),palabra_source_delay_ms=6000,palabra_max_speech_rate=1.5,
                gemini_source_delay_ms=5500,gemini_max_speech_rate=2.5)
            for provider,delay,speed in [('palabra',6000,1.5),('gemini',5500,2.5)]:
                session=LiveSession(args,provider,'fr')
                try:
                    self.assertEqual(session.source_video_delay_ms,delay)
                    session.slots.open(1,0)
                    self.assertEqual(session.slots.slots[1].start,delay*48)
                    self.assertEqual(session.slots.max_rate,speed)
                finally:await session.close()

    async def test_provider_audio_is_owned_by_source_utterance_not_arrival_order(self):
        adapters=[]
        class Adapter:
            def __init__(self,audio):self.audio=audio
            async def start(self):pass
            async def send(self,pcm):pass
            async def receive(self):await asyncio.Event().wait()
            async def close(self):pass
        def factory(language,audio,caption):
            adapter=Adapter(audio);adapters.append(adapter);return adapter
        slots=SourceSlots();t=SlottedTranslation(factory,slots,'fr',lambda:0,AsyncMock())
        await t.start()
        try:
            await t.send_at(pcm(320),0)
            await t.send_at(pcm(320),960)
            for i in range(2,18):await t.send_at(pcm(320,0),i*960)
            # Allow the next connection to warm.
            for _ in range(5):await asyncio.sleep(0)
            await t.send_at(pcm(320),RATE)
            await t.send_at(pcm(320),RATE+960)
            await adapters[1].audio(np.full(2400,-.2,'f4'),last=True)
            await adapters[0].audio(np.full(2400,.2,'f4'),last=True)
            self.assertTrue(np.frombuffer(slots.slots[1].pcm,'<i2').max()>0)
            self.assertTrue(np.frombuffer(slots.slots[2].pcm,'<i2').min()<0)
        finally:await t.close()
        self.assertFalse(t.connections)

    async def test_render_target_does_not_reduce_original_video_rate(self):
        with tempfile.TemporaryDirectory() as directory:
            session=LiveSession(SimpleNamespace(work=Path(directory),render_fps=20),'palabra','es')
            try:
                self.assertEqual(session.fps,30)
                self.assertEqual(session.render_fps,20)
            finally:
                session.visual=None
                await session.close()


class RecoveryChecks(unittest.IsolatedAsyncioTestCase):
    def build(self):
        adapters=[]
        class Adapter:
            def __init__(self,audio):self.audio=audio;self.sent=[];self.fail=False
            async def start(self):await asyncio.sleep(.005)
            async def send(self,data):self.sent.append(data)
            async def receive(self):
                while not self.fail:await asyncio.sleep(.002)
                raise RuntimeError('synthetic failure')
            async def close(self):pass
        def factory(language,audio,caption):
            a=Adapter(audio);adapters.append(a);return a
        s=SourceSlots();t=SlottedTranslation(factory,s,'de',lambda:0,AsyncMock())
        return t,s,adapters

    async def test_concurrent_connection_disposal_has_one_close_owner(self):
        t,_,_=self.build();await t.start()
        c=t.warm[0];closed=[]
        async def close():
            closed.append(True);await asyncio.sleep(.01)
        c.adapter.close=close
        try:
            await asyncio.gather(t.dispose(c),t.dispose(c))
            self.assertEqual(len(closed),1)
            self.assertNotIn(c,t.connections)
        finally:await t.close()

    async def test_target_switch_keeps_receive_monitor_alive(self):
        t,_,_=self.build();await t.start()
        monitor=asyncio.create_task(t.receive())
        try:
            await t.set_target('es');await asyncio.sleep(.03)
            self.assertFalse(monitor.done())
            self.assertEqual(t.language,'es')
        finally:
            monitor.cancel();await asyncio.gather(monitor,return_exceptions=True);await t.close()

    async def test_language_change_drains_then_resumes_after_fresh_source_pause(self):
        t,s,_=self.build();await t.start()
        try:
            await t.send_at(pcm(320),0);await t.send_at(pcm(320),960)
            t.set_switch_pending(True)
            self.assertIsNotNone(t.current,'Keep the current utterance intact')
            for i in range(2,18):await t.send_at(pcm(320,0),i*960)
            self.assertIsNone(t.current)
            for i in range(18,25):await t.send_at(pcm(320),i*960)
            self.assertEqual(len(s.slots),1,'New old-language speech must not starve the switch')
            t.set_switch_pending(False)
            for i in range(25,30):await t.send_at(pcm(320),i*960)
            self.assertEqual(len(s.slots),1,'Do not resume in the middle of a word')
            for i in range(30,45):await t.send_at(pcm(320,0),i*960)
            await t.send_at(pcm(320),45*960);await t.send_at(pcm(320),46*960)
            self.assertEqual(len(s.slots),2)
            self.assertGreater(t.dropped['language_switch_input_samples'],0)
        finally:await t.close()

    async def test_input_gap_closes_old_slot_before_new_speech(self):
        t,s,_=self.build();await t.start()
        try:
            await t.send_at(pcm(320),0);await t.send_at(pcm(320),960)
            await t.send_at(pcm(320),RATE);await t.send_at(pcm(320),RATE+960)
            self.assertEqual(len(s.slots),2)
            self.assertTrue(s.slots[1].finished)
            self.assertEqual(s.slots[1].end,s.slots[2].start)
            self.assertEqual(s.slots[2].start,DELAY+RATE)
        finally:await t.close()

    async def test_short_source_spike_does_not_consume_warm_connection(self):
        t,s,_=self.build();await t.start()
        try:
            await t.send_at(pcm(320),0)
            for i in range(1,5):await t.send_at(pcm(320,0),i*960)
            self.assertIsNone(t.current);self.assertEqual(len(t.warm),2)
            self.assertFalse(s.slots)
        finally:await t.close()

    async def test_connection_failure_drops_its_slot_without_ending_other_streams(self):
        t,s,adapters=self.build();await t.start();receiver=asyncio.create_task(t.receive())
        try:
            await t.send_at(pcm(320),0);await t.send_at(pcm(320),960)
            adapters[0].fail=True
            await asyncio.sleep(.04)
            self.assertFalse(receiver.done());self.assertTrue(s.slots[1].dropped)
            await t.send_at(pcm(320),RATE);await t.send_at(pcm(320),RATE+960)
            self.assertIsNotNone(t.current);self.assertFalse(t.current.closed)
        finally:
            receiver.cancel();await asyncio.gather(receiver,return_exceptions=True);await t.close()

    async def test_target_warmup_and_source_input_share_one_warm_pool(self):
        t,_,_=self.build();await t.start()
        try:
            update=asyncio.create_task(t.set_target('fr'))
            await asyncio.sleep(.001)
            await t.send_at(pcm(320,0),0)
            await update
            self.assertEqual(t.language,'fr')
            self.assertTrue(t.warm,'Handover requires a ready target stream')
            if t.opening:await t.opening
            self.assertEqual(len(t.warm),2)
            self.assertEqual(sum(c.key is None and not c.closed for c in t.connections),2)
        finally:await t.close()

    async def test_new_target_uses_next_source_phrase_while_old_audio_drains(self):
        t,s,adapters=self.build();await t.start()
        try:
            await t.send_at(pcm(320),0);await t.send_at(pcm(320),960)
            old=t.current;t.set_switch_pending(True)
            update=asyncio.create_task(t.set_target('es'))
            await asyncio.sleep(.015)
            self.assertFalse(update.done(),'Current source phrase must finish')
            for i in range(2,17):await t.send_at(pcm(320,0),i*960)
            await asyncio.wait_for(update,1)
            self.assertEqual(t.language,'es')
            self.assertFalse(old.closed)
            self.assertFalse(s.slots[old.key].dropped)
            await adapters[0].audio(np.full(2400,.2,'f4'),last=True)
            self.assertGreater(len(s.slots[old.key].pcm),0,'Retain late old-target audio in its original slot')
            await t.send_at(pcm(320),17*960);await t.send_at(pcm(320),18*960)
            self.assertIsNotNone(t.current,'No second source pause after handover')
            self.assertIsNot(t.current,old)
            self.assertEqual(s.slots[t.current.key].start,17*960+s.delay)
            self.assertEqual([row['language'] for row in t.source_utterances],['de','es'])
        finally:await t.close()

    async def test_cancel_prepared_target_preserves_current_source_stream(self):
        t,s,_=self.build();await t.start();wanted=['es']
        try:
            await t.send_at(pcm(320),0);await t.send_at(pcm(320),960)
            old=t.current;t.set_switch_pending(True)
            update=asyncio.create_task(t.set_target('es',lambda:wanted[0]=='es'))
            await asyncio.sleep(.015);wanted[0]='de';t.set_switch_pending(False)
            self.assertFalse(await asyncio.wait_for(update,1))
            self.assertEqual(t.language,'de');self.assertIs(t.current,old)
            self.assertFalse(old.closed);self.assertFalse(s.slots[old.key].dropped)
        finally:await t.close()

    async def test_arrival_jitter_does_not_inject_silence_between_live_input_chunks(self):
        t,_,_=self.build();await t.start()
        try:
            epoch=time.monotonic()
            t.now_sample=lambda:int((time.monotonic()-epoch)*RATE)
            for i in range(24):
                await asyncio.sleep(max(0,epoch+i*.02+(.006 if i%2 else 0)-time.monotonic()))
                await t.send_at(pcm(320),i*960)
            await asyncio.sleep(.05)
            sent=t.current.adapter.sent
            voiced=[i for i,b in enumerate(sent) if any(b)]
            self.assertGreater(len(voiced),20)
            self.assertTrue(all(any(b) for b in sent[voiced[0]:voiced[-1]+1]))
            self.assertLessEqual(t.current.queue.qsize(),2)
        finally:await t.close()


class SourceMediaChecks(unittest.IsolatedAsyncioTestCase):
    def session(self,directory):
        return LiveSession(SimpleNamespace(work=Path(directory)),'palabra','es')

    async def test_audio_sample_clock_survives_sdk_callback_jitter(self):
        with tempfile.TemporaryDirectory() as directory:
            s=self.session(directory);s.epoch=time.monotonic();q=asyncio.Queue()
            s.source=SimpleNamespace(receive=q.get)
            task=asyncio.create_task(s.receive())
            try:
                for stamp in [1000,1018,1021]:await q.put((1,stamp,-1,RATE,1,pcm(480)))
                for _ in range(8):await asyncio.sleep(0)
                positions=[s.input_audio.get_nowait()[1] for _ in range(3)]
                self.assertEqual([positions[i+1]-positions[i] for i in range(2)],[480,480])
                self.assertEqual(s.counts['source_audio_clock_anchors'],1)
            finally:
                task.cancel();await asyncio.gather(task,return_exceptions=True);await s.close()

    async def test_preserved_video_pts_removes_network_callback_jitter(self):
        with tempfile.TemporaryDirectory() as directory:
            s=self.session(directory);s.epoch=time.monotonic();s.epoch_ms=1_800_000_000_000
            q=asyncio.Queue();s.source=SimpleNamespace(receive=q.get)
            task=asyncio.create_task(s.receive())
            try:
                for stamp,pts in [(1000,s.epoch_ms),(1099,s.epoch_ms+33)]:
                    await q.put((2,stamp,pts,640,360,b'current'))
                for _ in range(8):await asyncio.sleep(0)
                self.assertAlmostEqual(s.video[1][0]-s.video[0][0],33)
            finally:
                task.cancel();await asyncio.gather(task,return_exceptions=True);await s.close()

    async def test_publisher_preserves_every_current_body_frame_and_irregular_source_pts(self):
        with tempfile.TemporaryDirectory() as directory:
            s=self.session(directory);s.epoch=time.monotonic()+.01;s.epoch_ms=1000
            s.visual=SimpleNamespace(region=(128,36,384,216),identity_revision=0,close=lambda:None)
            for i,stamp in enumerate([-DELAY*1000/RATE,-DELAY*1000/RATE+17,-DELAY*1000/RATE+69]):
                raw=bytearray(bytes([80])*(640*360)+bytes([128])*(640*360//2));raw[0]=100+i
                s.video.append((stamp,i,bytes(raw)))
            sent=[];done=asyncio.Event()
            async def send(kind,data,capture,present,*args):
                sent.append((data[0],capture,present))
                if len(sent)==3:done.set()
            s.output=SimpleNamespace(send=send)
            task=asyncio.create_task(s.video_publish())
            try:
                await asyncio.wait_for(done.wait(),1)
                self.assertEqual(sent,[(100,1000,1000),(101,1017,1017),(102,1069,1069)])
                self.assertEqual(s.counts['neutral_hold_frames'],0)
            finally:
                task.cancel();await asyncio.gather(task,return_exceptions=True);await s.close()


class TrackingConfigurationChecks(unittest.TestCase):
    def test_cpu_tracking_explicitly_bounds_xnnpack_threads(self):
        from live_dub.passive_mouth import landmark_base_options
        options=landmark_base_options('/not-opened-by-this-test','cpu').to_pb2()
        self.assertEqual(options.acceleration.xnnpack.num_threads,1)


class CurrentObservationChecks(unittest.TestCase):
    def test_flow_tracks_current_rigid_motion_and_rejects_featureless_images(self):
        import cv2
        from live_dub.passive_mouth import track_observation
        rng=np.random.default_rng(746)
        previous=rng.integers(0,256,(96,128),dtype='u1')
        current=cv2.warpAffine(previous,np.array([[1,0,2],[0,1,1]],'f4'),(128,96))
        points=rng.uniform([20,20],[100,70],(468,2)).astype('f4')
        tracked=track_observation(previous,current,points)
        self.assertIsNotNone(tracked)
        self.assertLess(float(np.median(np.linalg.norm(tracked-points-[2,1],axis=1))),.25)
        self.assertIsNone(track_observation(np.zeros_like(previous),np.zeros_like(previous),points))

    def test_identical_source_image_can_reuse_its_observation_without_reusing_video(self):
        from live_dub.passive_mouth import Landmarks
        d=Landmarks.__new__(Landmarks)
        image=np.full((8,12,3),45,'u1');points=np.ones((468,2),'f4')
        d.cached_image=image.copy();d.cached_points=points;d.cached_frames=0
        self.assertIs(d.detect(image,100),points)
        self.assertEqual(d.cached_frames,1)


class PauseAndEndChecks(unittest.TestCase):
    def test_translation_uses_source_pause_without_delaying_next_start(self):
        s=SourceSlots();s.open(1,0);s.progress(1,RATE,True);s.audio(1,pcm(3*RATE))
        s.extend_latest(2*RATE)
        s.open(2,2*RATE);s.progress(2,3*RATE,True);s.audio(2,pcm(RATE,-2000))
        out=np.frombuffer(s.commit(0,DELAY+3*RATE),'<i2')
        self.assertGreater(out[DELAY+RATE+1000],0)
        self.assertLess(out[DELAY+2*RATE+1000],0)

    def test_known_file_end_cuts_live_audio_even_with_later_source_silence(self):
        s=SourceSlots();s.limit_source(RATE)
        s.open(1,0);s.progress(1,RATE,True);s.audio(1,pcm(3*RATE))
        s.extend_latest(4*RATE)
        out=np.frombuffer(s.commit(0,DELAY+3*RATE),'<i2')
        self.assertTrue(np.any(out[DELAY:DELAY+RATE]))
        self.assertFalse(np.any(out[DELAY+RATE:]))

    def test_window_validation_rejects_camera_and_unbounded_values(self):
        from live_dub.source_slots import validate_source_window
        self.assertEqual(validate_source_window({'lead_ms':3000,'duration_ms':20867},'channel'),(3000,20867))
        for value,kind in [({'lead_ms':0,'duration_ms':True},'channel'),({'lead_ms':0,'duration_ms':40001},'channel'),({'lead_ms':0,'duration_ms':1000},'camera')]:
            with self.assertRaises(ValueError):validate_source_window(value,kind)


class TrackingShutdownChecks(unittest.IsolatedAsyncioTestCase):
    async def test_hung_owned_worker_is_terminated_without_blocking_the_loop(self):
        from concurrent.futures import Future
        from live_dub.source_tracking import shutdown
        class Process:
            alive=True
            def is_alive(self):return self.alive
            def terminate(self):self.alive=False
            def join(self,timeout):pass
            def kill(self):self.alive=False
        process=Process()
        class Pool:
            _processes={1:process}
            def submit(self,*args):return Future()
            def shutdown(self,**kwargs):self.closed=kwargs
        pool=Pool()
        self.assertFalse(await shutdown(pool,True,timeout=.01))
        self.assertFalse(process.alive)
        self.assertFalse(pool.closed['wait'])
        self.assertTrue(pool.closed['cancel_futures'])


class SourceFlowRenderChecks(unittest.IsolatedAsyncioTestCase):
    async def test_nearby_future_observation_tracks_the_current_body_image(self):
        import cv2
        from live_dub.colour709 import encode_i420_fast,decode_i420_fast
        rng=np.random.default_rng(747)
        gray=rng.integers(0,256,(360,640),dtype='u1')
        before=np.repeat(gray[:,:,None],3,axis=2)
        current=cv2.warpAffine(before,np.array([[1,0,2],[0,1,1]],'f4'),(640,360))
        raw=encode_i420_fast(current);future_raw=encode_i420_fast(before)
        before=decode_i420_fast(future_raw,640,360)
        points=rng.uniform([40,40],[590,310],(468,2)).astype('f4')
        with tempfile.TemporaryDirectory() as directory:
            s=LiveSession(SimpleNamespace(work=Path(directory)),'palabra','es')
            s.epoch=time.monotonic()-(DELAY/RATE-.25);s.calibration_ready=True
            s.video.extend([(0,0,raw),(33,1,future_raw)])
            s.observations[1]=(before,points)
            worker=SimpleNamespace();captures=[]
            def render(image,source_id,ms,**kwargs):
                captures.append((source_id,image.copy(),worker.prepared_observation[1].copy()))
                return image,dict(state='engineering_preview',mouth_replaced=True,samples=8,newest_mark_ms=ms+40)
            s.visual=SimpleNamespace(worker=worker,push_marks=lambda marks:None,render=render,identity_revision=0,
                composite_alpha=np.ones((360,640),'f4'),close=lambda:None)
            task=asyncio.create_task(s.video_render())
            try:
                await asyncio.sleep(.17)
                self.assertTrue(captures)
                first=captures[0];self.assertEqual(first[0],0)
                np.testing.assert_array_equal(first[1],decode_i420_fast(raw,640,360))
                self.assertLess(float(np.median(np.linalg.norm(first[2]-points-[2,1],axis=1))),.5)
                self.assertGreater(s.counts['current_flow_render_frames'],0)
                # The derived current-frame estimate must never become another
                # frame's flow reference, even though rendering succeeded.
                self.assertNotIn(0,s.observations)
            finally:
                task.cancel();await asyncio.gather(task,return_exceptions=True);await s.close()


class FiniteOriginChecks(unittest.IsolatedAsyncioTestCase):
    async def test_missing_first_network_frames_does_not_extend_the_known_file(self):
        with tempfile.TemporaryDirectory() as directory:
            s=LiveSession(SimpleNamespace(work=Path(directory)),'palabra','es')
            try:
                origin=int(time.time()*1000)
                s.source_window=(3000,20867)
                # First decoded frame is 1s into the source. Its source clock
                # starts here at sample 48000; bind the ORIGINAL publisher epoch.
                s.video_source_anchor=(origin+1000,RATE)
                self.assertTrue(s.bind_source_window(origin)['bound'])
                self.assertEqual(s.slots.source_end,(3000+20867)*48)
                with self.assertRaises(ValueError):s.bind_source_window(origin)
            finally:await s.close()


class VideoMetadataOrderChecks(unittest.IsolatedAsyncioTestCase):
    async def test_slow_static_warmup_does_not_corrupt_return_to_full_video_cadence(self):
        with tempfile.TemporaryDirectory() as directory:
            s=LiveSession(SimpleNamespace(work=Path(directory)),'palabra','es')
            s.epoch=time.monotonic();s.epoch_ms=int(time.time()*1000);clock=[0]
            s.now_sample=lambda:clock[0]
            q=asyncio.Queue()
            async def receive():
                row=await q.get();clock[0]=(row[1]-1000)*48;return row
            s.source=SimpleNamespace(receive=receive)
            task=asyncio.create_task(s.receive())
            try:
                for delta in [0,333,667,1000,1033,1067,1100]:
                    await q.put((2,1000+delta,s.epoch_ms+delta,640,360,b'current'))
                for _ in range(8):await asyncio.sleep(0)
                self.assertEqual([round(row[0]-s.video[0][0]) for row in s.video],[0,333,667,1000,1033,1067,1100])
                self.assertLess(float(np.mean(s.video_periods))/48,40)
            finally:
                task.cancel();await asyncio.gather(task,return_exceptions=True);await s.close()

    async def test_small_metadata_reordering_does_not_rebase_original_video(self):
        with tempfile.TemporaryDirectory() as directory:
            s=LiveSession(SimpleNamespace(work=Path(directory)),'palabra','es')
            s.epoch=time.monotonic();s.epoch_ms=int(time.time()*1000)
            q=asyncio.Queue();s.source=SimpleNamespace(receive=q.get)
            task=asyncio.create_task(s.receive())
            try:
                for sdk,delta in [(1000,0),(1033,33),(1067,0)]:
                    await q.put((2,sdk,s.epoch_ms+delta,640,360,b'current'))
                for _ in range(8):await asyncio.sleep(0)
                self.assertEqual(s.counts['video_pts_reanchors'],0)
                self.assertEqual(s.counts['video_pts_minor_corrections'],0)
                self.assertTrue(all(s.video[i+1][0]>s.video[i][0] for i in range(2)))
            finally:
                task.cancel();await asyncio.gather(task,return_exceptions=True);await s.close()

    async def test_corrupted_original_pts_never_freezes_or_retimes_common_sdk_video(self):
        with tempfile.TemporaryDirectory() as directory:
            s=LiveSession(SimpleNamespace(work=Path(directory)),'palabra','es')
            s.epoch=time.monotonic();s.epoch_ms=int(time.time()*1000)
            q=asyncio.Queue();s.source=SimpleNamespace(receive=q.get)
            task=asyncio.create_task(s.receive())
            try:
                for sdk,delta in [(1000,0),(1033,30000),(1067,-20000),(1100,100)]:
                    await q.put((2,sdk,s.epoch_ms+delta,640,360,b'current'))
                for _ in range(8):await asyncio.sleep(0)
                self.assertEqual([round(row[0]-s.video[0][0]) for row in s.video],[0,33,67,100])
                self.assertEqual(s.counts['video_metadata_clock_disagreements'],2)
                self.assertEqual(s.counts['video_pts_reanchors'],0)
            finally:
                task.cancel();await asyncio.gather(task,return_exceptions=True);await s.close()

    async def test_one_out_of_order_sdk_frame_does_not_create_permanent_video_drift(self):
        with tempfile.TemporaryDirectory() as directory:
            s=LiveSession(SimpleNamespace(work=Path(directory)),'palabra','es')
            s.epoch=time.monotonic();s.epoch_ms=int(time.time()*1000)
            q=asyncio.Queue();s.source=SimpleNamespace(receive=q.get)
            task=asyncio.create_task(s.receive())
            try:
                for sdk,delta in [(1000,0),(1033,33),(1016,16),(1067,67)]:
                    await q.put((2,sdk,s.epoch_ms+delta,640,360,b'current'))
                for _ in range(8):await asyncio.sleep(0)
                self.assertEqual([round(row[0]-s.video[0][0]) for row in s.video],[0,33,34,67])
            finally:
                task.cancel();await asyncio.gather(task,return_exceptions=True);await s.close()

    async def test_plausible_but_wrong_forward_metadata_cannot_shift_later_frames(self):
        with tempfile.TemporaryDirectory() as directory:
            s=LiveSession(SimpleNamespace(work=Path(directory)),'palabra','es')
            s.epoch=time.monotonic();s.epoch_ms=int(time.time()*1000)
            q=asyncio.Queue();s.source=SimpleNamespace(receive=q.get)
            task=asyncio.create_task(s.receive())
            try:
                for sdk,delta in [(1000,0),(1033,150),(1067,67),(1100,100)]:
                    await q.put((2,sdk,s.epoch_ms+delta,640,360,b'current'))
                for _ in range(8):await asyncio.sleep(0)
                self.assertEqual([round(row[0]-s.video[0][0]) for row in s.video],[0,33,67,100])
                self.assertEqual(s.counts['video_metadata_clock_disagreements'],1)
            finally:
                task.cancel();await asyncio.gather(task,return_exceptions=True);await s.close()
