"""Cancellation and clock contracts, without native RTC or GPU inference."""
import asyncio
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
import threading
import time
import unittest
from unittest.mock import patch
import numpy as np
import soxr
from live_dub.a2c52 import MelStream
from live_dub.live_session import (CONTINUATION_MS,MARK_MS,MARK_READY_MS,MODEL_QUANTUM,POSE_LEAD_MS,RATE,
    PALABRA_CONTINUATION_MS,LiveSession,model_horizon,next_render_index,phrase_start)
from live_dub.live_translate import LANGUAGES
from live_dub.palabra_translate import SWITCH_TARGETS, TargetRefused

# Arrival offsets in milliseconds of the 20ms chunks of one French phrase, recorded from Palabra.
# Delivery is real-time on average but arrives in bursts that fall up to 88ms behind.
RECORDED_PHRASE=[0,18,41,59,82,103,119,139,248,248,248,248,248,262,293,302,321,339,443,443,443,443,443,463,479,501,519,
    543,561,578,599,618,639,659,681,771,771,772,772,781,801,822,841,861,879,968,968,969,969,980,999,1021,1042,1059,1080,
    1101,1122,1140,1162,1180,1201,1295,1295,1295,1296,1299,1319,1342,1359,1381,1400,1493,1493,1494,1494,1499,1520,1539,
    1559,1582,1601,1618,1640,1658,1679,1698,1719,1820,1820]


class LifecycleChecks(unittest.IsolatedAsyncioTestCase):
    def make_session(self,provider='gemini',language='fr',**args):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        fixture=Path(self.temp.name)/'external-model';fixture.touch()
        return LiveSession(SimpleNamespace(work=Path(self.temp.name),model=fixture,landmarks=fixture,**args),provider,language)

    async def test_live_appearance_flags_commit_on_owner_before_next_render(self):
        from live_dub.appearance_settings import AppearanceOptions
        session=self.make_session();seen=[]
        worker=SimpleNamespace(appearance_applied_revision=0)
        worker.configure_appearance=lambda options:setattr(worker,'options',options)
        def report():
            seen.append((session.appearance_options.skin,session.args.progressive_appearance,threading.get_ident()))
            return {}
        worker.mouth_lab=SimpleNamespace(report=report)
        session.visual=SimpleNamespace(worker=worker,close=lambda:None)
        try:
            main_thread=threading.get_ident()
            await session.set_appearance({'skin':True,'collect':True})
            self.assertEqual(seen[0][:2],(True,True))
            self.assertNotEqual(seen[0][2],main_thread)
            self.assertTrue(session.appearance_options.skin)
        finally:await session.close()

    async def test_bounded_wide_dimensions(self):
        session=self.make_session(video_width=960,render_fps=20,processing_region=(.2,.1,.6,.6))
        self.assertEqual((session.width,session.height),(960,540))
        self.assertEqual(session.fps,30)
        self.assertEqual(session.render_fps,20)
        await session.close()
        with self.assertRaises(ValueError):self.make_session(video_width=1920)
        with self.assertRaises(ValueError):self.make_session(render_fps=60)

    async def test_provider_preroll_is_not_reported_as_negative_fast_latency(self):
        session=self.make_session();session.epoch=time.monotonic()
        session.first_source_speech_ms=1000;session.first_translated_audio_ms=500;session.first_translated_playout_ms=1100
        latency=session.report()['latency']
        self.assertIsNone(latency['first_playout_within_video_delay'])
        self.assertEqual(latency['onset_status'],'provider_preroll_before_source_speech')
        await session.close()

    async def test_received_audio_before_first_slot_commit_has_a_valid_report(self):
        session=self.make_session();session.epoch=time.monotonic()
        session.first_source_speech_ms=1000;session.first_translated_audio_ms=2000
        self.assertIsNone(session.report()['latency']['first_playout_after_source_ms'])
        await session.close()

    async def test_first_audio_latency_is_measured_against_fixed_video_budget(self):
        for now,within in [(1.5,True),(5.,False)]:
            session=self.make_session(render_headroom_ms=240);session.epoch=time.monotonic()
            session.first_source_speech_ms=1000
            session.now_sample=lambda:int(now*RATE)
            session.output_resampler=SimpleNamespace(resample_chunk=lambda x,**kw:x)
            await session.on_audio(np.full(240,.1,np.float32))
            latency=session.report()['latency']
            self.assertEqual(latency['first_provider_audio_after_source_ms'],(now-1)*1000)
            self.assertEqual(latency['first_playout_after_source_ms'],round((now-.4)*1000,1))
            self.assertEqual(latency['first_playout_within_video_delay'],within)
            await session.close()

    async def test_fixed_video_delay_and_delta2_switch_targets(self):
        from live_dub.limits import SOURCE_VIDEO_DELAY_MS
        session=self.make_session('palabra','fr',palabra_model='delta2')
        self.assertEqual(SOURCE_VIDEO_DELAY_MS,4500)
        self.assertEqual(session.report()['source_video_delay_ms'],4500)
        self.assertEqual(tuple(session.switch_languages),('fr','es','de'))
        await session.close()

    async def test_gemini_buffer_is_provider_scoped_and_shared_by_video_and_slots(self):
        for provider,expected in [('gemini',5500),('palabra',4500)]:
            session=self.make_session(provider,'fr',gemini_source_delay_ms=5500)
            try:
                self.assertEqual(session.source_video_delay_ms,expected)
                self.assertEqual(session.slots.delay,expected*48)
                session.video.append((0,0,b'first'))
                self.assertIsNone(session.source_video_at(expected-1))
                self.assertEqual(session.source_video_at(expected)[2],b'first')
                self.assertEqual(session.report()['source_video_delay_ms'],expected)
            finally:await session.close()

    async def test_switch_rechecks_phrase_after_command_spacing_wait(self):
        from unittest.mock import AsyncMock
        session=self.make_session('palabra','fr');session.epoch=time.monotonic()
        entered=asyncio.Event();release=asyncio.Event();open_phrase=[False]
        async def slot():entered.set();await release.wait()
        provider=SimpleNamespace(wait_command_slot=slot,phrase_open=lambda:open_phrase[0],set_target=AsyncMock(),close=AsyncMock())
        session.translator=provider
        session.request_language('es')
        task=asyncio.create_task(session.language_pump())
        try:
            await asyncio.wait_for(entered.wait(),1)
            open_phrase[0]=True;release.set()
            await asyncio.sleep(.05)
            provider.set_target.assert_not_awaited()
        finally:
            task.cancel();await asyncio.gather(task,return_exceptions=True)
            await session.close()

    async def test_cancelled_builder_is_closed_on_owner_thread(self):
        session=self.make_session();entered=threading.Event();release=threading.Event();owners=[]
        class Visual:
            def close(self):owners.append(('close',threading.get_ident()))
        def build():
            owners.append(('build',threading.get_ident()));entered.set();release.wait(2)
            session.visual=Visual()
        session.build_visual=build
        start=asyncio.create_task(session.start())
        while not entered.is_set():await asyncio.sleep(.001)
        close=asyncio.create_task(session.close())
        await asyncio.sleep(.01);release.set();await asyncio.wait_for(close,3)
        self.assertTrue(start.cancelled());self.assertTrue(session.finished)
        self.assertEqual([x[0] for x in owners],['build','close'])
        self.assertEqual(owners[0][1],owners[1][1]);self.assertIsNone(session.visual)
        # Concurrent/repeated close shares the completed cleanup task.
        await asyncio.gather(session.close(),session.close())
        self.assertEqual(len(owners),2)

    async def test_zero_audio_is_not_removed_from_final_pcm(self):
        session=self.make_session();session.epoch=time.monotonic()
        session.output_resampler=SimpleNamespace(resample_chunk=lambda x,**kw:x)
        await session.on_audio(np.zeros(240,np.float32))
        self.assertEqual(session.counts['translated_samples'],240)
        self.assertGreaterEqual(session.ledger.tail,48000*.4+240)
        pcm=session.ledger.read('publisher',session.ledger.tail)
        self.assertEqual(pcm,bytes(len(pcm)))
        await session.close()

    async def test_continuation_jitter_does_not_insert_midword_silence(self):
        session=self.make_session();session.epoch=time.monotonic()
        session.output_resampler=SimpleNamespace(resample_chunk=lambda x,**kw:x)
        session.now_sample=lambda:0
        await session.on_audio(np.ones(240,np.float32)*.1)
        tail=session.ledger.tail
        session.now_sample=lambda:1200  # 25ms arrival jitter, still buffered safely.
        await session.on_audio(np.ones(240,np.float32)*.1)
        self.assertEqual(session.ledger.tail,tail+240)
        self.assertEqual(session.counts['audio_underruns'],0)
        await session.close()

    async def test_published_coverage_includes_failures_after_first_activation(self):
        session=self.make_session()
        session.record_frame({'state':'warming','samples':0},0)
        session.record_frame({'state':'warming','samples':4},33)
        session.record_frame({'state':'engineering_preview','samples':8,'mouth_replaced':True},66)
        session.record_frame({'state':'degraded','reason':'frontal_registration_required','samples':8},100)
        session.record_frame({'state':'engineering_preview','samples':8,'mouth_replaced':True,'observation_held':True},133)
        report=session.report()
        self.assertEqual(report['first_replacement_ms'],66)
        self.assertEqual(report['replacement_window_pct'],40)
        self.assertAlmostEqual(report['post_activation_replacement_pct'],200/3)
        self.assertEqual(report['published_reasons']['frontal_registration_required'],1)
        self.assertEqual(report['counts']['source_return_runs'],1)
        self.assertEqual(report['counts']['longest_source_return_frames'],1)
        self.assertEqual(report['last_source_return']['time_ms'],100)
        self.assertEqual(report['last_source_return']['reason'],'frontal_registration_required')
        for i in range(300):session.record_frame({'state':'warming' if i%2 else 'degraded'},200+i)
        self.assertEqual(len(session.report()['events']),128)
        await session.close()

    async def test_mute_drops_audio_and_flushes_unsent_provider_buffer(self):
        from unittest.mock import AsyncMock
        from live_dub.palabra_translate import PalabraTranslation
        session=self.make_session();session.epoch=time.monotonic()
        translator=PalabraTranslation({},'fr',None,None)
        translator.ws=SimpleNamespace(send_json=AsyncMock())
        session.translator=translator
        # Partial provider chunk and resampler samples must not survive mute/unmute.
        await session.forward_input(np.full(4800,1000,dtype='<i2').tobytes())
        self.assertGreater(len(translator.pending),0)
        before=session.counts['provider_input_samples']
        session.set_input_state(True,True)
        self.assertEqual(len(translator.pending),0)
        self.assertEqual(len(session.input_pending),0)
        await session.forward_input(np.full(48000,2000,dtype='<i2').tobytes())
        self.assertEqual(session.counts['provider_input_samples'],before)
        translator.ws.send_json.assert_not_awaited()
        self.assertTrue(session.report()['input_muted'])
        self.assertTrue(session.report()['capture_echo_cancellation'])
        session.set_input_state(False,True)
        await session.forward_input(np.full(48000,3000,dtype='<i2').tobytes())
        self.assertGreater(session.counts['provider_input_samples'],before)
        self.assertGreater(translator.ws.send_json.await_count,0)
        # Use a no-op cleanup: this provider was never connected.
        session.translator=None
        for i in range(100):session.set_input_state(bool(i%2),True)
        self.assertEqual(len(session.report()['input_events']),32)
        await session.close()

    async def test_muted_provider_keepalive_contains_only_synthetic_silence(self):
        from unittest.mock import AsyncMock
        session=self.make_session();session.provider='palabra';session.input_muted=True
        session.translator=SimpleNamespace(send=AsyncMock())
        task=asyncio.create_task(session.muted_keepalive())
        await asyncio.sleep(.045);task.cancel();await asyncio.gather(task,return_exceptions=True)
        self.assertGreater(session.translator.send.await_count,0)
        for call in session.translator.send.await_args_list:self.assertEqual(call.args[0],bytes(640))
        self.assertEqual(session.counts['provider_input_samples'],0)
        self.assertGreater(session.counts['provider_silence_samples'],0)
        session.translator=None;await session.close()

    async def test_slow_provider_does_not_block_source_video_ingest(self):
        from unittest.mock import AsyncMock
        session=self.make_session();session.epoch=time.monotonic()
        q=asyncio.Queue();entered=asyncio.Event();release=asyncio.Event()
        async def send(data):entered.set();await release.wait()
        session.translator=SimpleNamespace(send=send,close=AsyncMock())
        session.source=SimpleNamespace(receive=q.get)
        session.tasks=[asyncio.create_task(session.receive()),asyncio.create_task(session.provider_input_pump())]
        await q.put((1,0,0,48000,1,np.ones(4800,dtype='<i2').tobytes()))
        await q.put((2,0,0,640,360,b'video'))
        await asyncio.wait_for(entered.wait(),1)
        self.assertEqual(session.counts['source_frames'],1)
        session.translator=None;await session.close()

    async def test_string_observer_uid_never_controls_native_directory(self):
        from unittest.mock import patch,AsyncMock
        from live_dub.channel import Channel
        session=self.make_session()
        session.input_channel=Channel('a'*32,'channel','presenter','viewer','../../escape',True,'viewer-token','observer-token')
        session.args.binary=Path('/bin/true');session.args.sdk_lib=Path('/tmp')
        with patch('live_dub.live_session.AgoraTransport') as transport:
            transport.return_value.start=AsyncMock();transport.return_value.close=AsyncMock()
            await session.native('subscribe','../../escape','presenter')
            self.assertEqual(transport.call_args.args[1],session.work/'source')
        session.transports=[];await session.close()

    async def test_archived_report_excludes_transcripts(self):
        import json
        session=self.make_session();await session.caption('source','Private speech')
        await session.close()
        archived=json.loads((session.work/'report.json').read_text())
        self.assertNotIn('captions',archived)
        self.assertNotIn('Private speech',json.dumps(archived))

    async def test_media_failure_keeps_component_and_sanitized_provider_metadata(self):
        from live_dub.palabra_translate import PalabraStreamError
        session=self.make_session();session.epoch=time.monotonic()
        async def fail():raise PalabraStreamError('provider_error',{'code':'INTERNAL_ERROR','desc':'private-key-canary'})
        session.tasks=[asyncio.create_task(fail(),name='translation_receive')]
        await session.supervise()
        report=session.report()
        self.assertEqual(report['failed_component'],'translation_receive')
        self.assertEqual(report['error_details']['code'],'INTERNAL_ERROR')
        self.assertNotIn('private-key-canary',json.dumps(report))

    async def test_deadline_includes_startup_and_cleans_up_without_waiting_three_minutes(self):
        session=self.make_session();session.epoch=time.monotonic()
        session.started=time.monotonic()-180.1
        self.assertEqual(session.remaining_seconds(),0)
        session.tasks=[asyncio.create_task(asyncio.Event().wait(),name='test-pending')]
        await asyncio.wait_for(session.supervise(),2)
        self.assertEqual(session.end_reason,'session_limit')
        self.assertTrue(session.closed);self.assertTrue(session.finished)
        self.assertEqual(session.report()['remaining_seconds'],0)

    async def test_report_counts_down_from_session_start_not_media_ready(self):
        from unittest.mock import patch
        session=self.make_session();session.started=100.;session.epoch=110.
        with patch('live_dub.live_session.time.monotonic',return_value=130.):
            report=session.report()
        self.assertEqual(report['remaining_seconds'],150.)
        self.assertEqual(report['elapsed_s'],20.)
        await session.close()

    def test_three_minute_session_and_native_bounds(self):
        self.assertEqual(LiveSession.limit_seconds,180)
        self.assertEqual(LiveSession.native_seconds,180)
        self.assertGreaterEqual(LiveSession.token_ttl_seconds,LiveSession.native_seconds+60)

    def test_extra_render_headroom_keeps_same_presentation_clock(self):
        chosen=next_render_index(9,.4,30,lead=.240)
        self.assertGreater(chosen/30-.4,.240)
        self.assertLessEqual(chosen/30-.4,.240+1/30)
        self.assertEqual(next_render_index(9,.2,30,lead=.240),9)

    def test_scheduler_uses_slack_then_recovers_future_lead(self):
        # The intended render-start time passed, but 100ms remains before playout.
        self.assertEqual(next_render_index(9,.2,30),9)
        # After a long stall it must choose a future pose, not an expired one.
        chosen=next_render_index(9,.4,30)
        self.assertGreater(chosen/30-.4,.160)
        self.assertLessEqual(chosen/30-.4,.160+1/30)



class Provider:
    """Stands in for the Palabra adapter: records target updates and answers when allowed."""
    def __init__(self,session,language):
        self.session,self.language=session,language
        self.busy=False;self.requests=[];self.refuse=None;self.dropped={}
        self.answer=asyncio.Event();self.answer.set()
    def phrase_open(self):return self.busy
    async def set_target(self,language):
        self.requests.append(language);await self.answer.wait()
        if self.refuse:
            reason,self.refuse=self.refuse,None
            raise TargetRefused(reason)
        self.language=language;self.session.on_target(language)
        return 'updated'
    async def close(self):pass


class LanguageSwitchChecks(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        fixture=Path(self.temp.name)/'external-model';fixture.touch()
        self.args=SimpleNamespace(work=Path(self.temp.name),model=fixture,landmarks=fixture)
        self.session=s=LiveSession(self.args,'palabra','it')
        s.epoch=time.monotonic();self.now=0;s.now_sample=lambda:self.now
        # A target change installs a fresh resampler; keep sample counts exact here as well.
        s.new_output_resampler=lambda:SimpleNamespace(resample_chunk=lambda x,last=False:x)
        s.output_resampler=s.new_output_resampler()
        s.translator=self.provider=Provider(s,'it')
        s.tasks=[asyncio.create_task(s.language_pump(),name='language_switch')]
        self.addAsyncCleanup(s.close)

    async def turn(self,seconds=.06):
        await asyncio.sleep(seconds)
        return self.session.language_state()

    def play_out(self):
        """Advance the clock past the queued phrase: the model commits the pause, the publisher sends it."""
        s=self.session;self.now=s.audio_tail+RATE//10
        s.model_read_until()
        s.ledger.read('publisher',self.now-s.ledger.readers['publisher'].sample)

    async def test_switch_waits_for_the_phrase_to_leave_the_local_queue_in_both_directions(self):
        s=self.session
        await s.on_audio(np.full(960,.1,np.float32))
        self.provider.busy=True                      # Palabra is still delivering this phrase
        state=s.request_language('fr')
        self.assertEqual((state['active'],state['pending'],state['phase']),('it','fr','draining'))
        self.provider.busy=False                     # last chunk received, but nobody has heard it yet
        state=await self.turn()
        self.assertEqual(self.provider.requests,[]);self.assertEqual(state['phase'],'draining')
        self.assertEqual(s.report()['language'],'it')
        self.play_out()
        state=await self.turn()
        self.assertEqual(self.provider.requests,['fr'])
        self.assertEqual((state['active'],state['pending'],state['phase'],state['error']),('fr',None,None,None))
        self.assertEqual(s.report()['language'],'fr');self.assertEqual(state['switches'],1)
        # French audio joins the same ledger after the Italian phrase; then back to Italian.
        italian_end=s.audio_tail
        await s.on_audio(np.full(960,.1,np.float32))
        self.assertGreaterEqual(s.audio_tail-960,phrase_start(self.now,160));self.assertGreater(s.audio_tail-960,italian_end)
        s.request_language('it')
        self.assertEqual((await self.turn())['pending'],'it');self.assertEqual(self.provider.requests,['fr'])
        self.play_out()
        state=await self.turn()
        self.assertEqual(self.provider.requests,['fr','it'])
        self.assertEqual((state['active'],state['pending'],state['switches']),('it',None,2))
        self.assertEqual([e['event'] for e in state['events']],['requested','applying','ready','requested','applying','ready'])
        self.assertFalse(s.tasks[0].done())

    async def test_switch_during_silence_is_ready_for_the_next_line(self):
        state=self.session.request_language('fr')
        self.assertEqual((state['pending'],state['phase']),('fr','applying'))
        state=await self.turn()
        self.assertEqual((state['active'],state['pending']),('fr',None))

    async def test_repeat_selection_is_idempotent_and_the_active_target_cancels_a_queued_switch(self):
        s=self.session;self.provider.busy=True
        first=s.request_language('fr');again=s.request_language('fr')
        self.assertEqual(first['revision'],again['revision'])
        cancelled=s.request_language('it')
        self.assertEqual((cancelled['active'],cancelled['pending']),('it',None))
        self.provider.busy=False
        state=await self.turn()
        self.assertEqual(self.provider.requests,[]);self.assertEqual(state['active'],'it')
        self.assertEqual(s.request_language('it')['revision'],state['revision'])

    async def test_selection_made_while_an_update_is_in_flight_is_applied_after_it(self):
        s=self.session;self.provider.answer.clear()
        s.request_language('fr')
        self.assertEqual((await self.turn())['phase'],'applying')
        # Italian is still the ready target, so choosing it again asks for nothing yet.
        self.assertEqual(s.request_language('it')['pending'],None)
        self.provider.answer.set()
        state=await self.turn()
        self.assertEqual(self.provider.requests,['fr','it'])
        self.assertEqual((state['active'],state['pending'],state['switches']),('it',None,2))

    async def test_refused_update_leaves_the_session_usable_and_a_retry_succeeds(self):
        s=self.session
        for reason in ('rejected','no_acknowledgement'):
            self.provider.refuse=reason
            s.request_language('fr')
            state=await self.turn()
            self.assertEqual((state['active'],state['pending'],state['phase']),('it',None,None))
            self.assertEqual(state['error'],{'language':'fr','reason':reason});self.assertIsNone(s.applying)
            self.assertFalse(s.closed);self.assertFalse(s.tasks[0].done())
        self.assertEqual(s.counts['language_switch_failures'],2)
        # Italian keeps playing through the same path while the viewer decides to retry.
        await s.on_audio(np.full(960,.1,np.float32));self.play_out()
        self.assertEqual(s.request_language('fr')['error'],None)
        state=await self.turn()
        self.assertEqual((state['active'],state['error']),('fr',None))
        self.assertEqual(self.provider.requests,['fr','fr','fr'])

    async def test_acknowledgement_after_an_abandoned_wait_still_moves_the_selection(self):
        s=self.session;self.provider.refuse='no_acknowledgement'
        s.request_language('fr');await self.turn()
        s.on_target('fr')
        state=s.language_state()
        self.assertEqual((state['active'],state['pending'],state['error']),('fr',None,None))

    async def test_every_validated_target_is_reachable_in_one_session(self):
        s=self.session
        self.assertLessEqual(set(SWITCH_TARGETS),set(LANGUAGES))
        self.assertEqual(s.language_state()['switchable'],list(SWITCH_TARGETS))
        order=[code for code in SWITCH_TARGETS if code!='it']+['it']
        for target in order:
            s.request_language(target)
            state=await self.turn()
            self.assertEqual((state['active'],state['pending'],state['error']),(target,None,None))
        self.assertEqual(self.provider.requests,order);self.assertEqual(state['switches'],len(order))
        # A session started in any validated target offers the whole set.
        for language in SWITCH_TARGETS:
            other=LiveSession(self.args,'palabra',language)
            self.assertEqual(other.language_state()['switchable'],list(SWITCH_TARGETS))
            await other.close()

    async def test_targets_outside_the_validated_set_and_gemini_stay_fixed(self):
        s=self.session
        with self.assertRaisesRegex(ValueError,'cannot switch'):s.request_language('ko')
        other=LiveSession(self.args,'gemini','it')
        self.assertEqual(other.language_state()['switchable'],[])
        with self.assertRaisesRegex(ValueError,'cannot switch'):other.request_language('fr')
        await other.close()
        # A listed target that has not been validated neither switches nor is offered.
        with patch('live_dub.live_session.SWITCH_TARGETS',('it','fr')):
            self.assertEqual(s.language_state()['switchable'],['it','fr'])
            with self.assertRaisesRegex(ValueError,'cannot switch'):s.request_language('es')
            fixed=LiveSession(self.args,'palabra','es')
            self.assertEqual(fixed.language_state()['switchable'],[])
            with self.assertRaisesRegex(ValueError,'cannot switch'):fixed.request_language('fr')
            await fixed.close()
        await s.close()
        with self.assertRaisesRegex(ValueError,'closed'):s.request_language('fr')


class PresentationTimingChecks(unittest.IsolatedAsyncioTestCase):
    def make_session(self,headroom=240):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        fixture=Path(self.temp.name)/'external-model';fixture.touch()
        session=LiveSession(SimpleNamespace(work=Path(self.temp.name),model=fixture,landmarks=fixture,render_headroom_ms=headroom),'palabra','it')
        session.epoch=0;self.ms=0;session.now_sample=lambda:self.ms*RATE//1000
        return session

    def reads_before_mark(self):
        """Whole model reads consumed before each mark exists, through the real front end."""
        resampler=soxr.ResampleStream(RATE,16000,1,dtype='float32',quality='HQ');mel=MelStream();needed={}
        for reads in range(1,400):
            before=mel.idx
            mel.push(resampler.resample_chunk(np.zeros(MODEL_QUANTUM,np.float32)))
            for mark in range(before,mel.idx):needed[mark]=reads
        return needed

    def test_buffers_follow_from_the_model_constants(self):
        self.assertEqual((MARK_MS,MARK_READY_MS,POSE_LEAD_MS,CONTINUATION_MS),(40,200,240,120))
        self.assertEqual(PALABRA_CONTINUATION_MS,1200)
        # Listener delay from a phrase's first chunk arriving to its publication.
        self.assertEqual(phrase_start(0,240)*1000//RATE,600)
        self.assertEqual(phrase_start(0,160)*1000//RATE,520)
        self.assertEqual(phrase_start(0,240)-model_horizon(0,240),CONTINUATION_MS*RATE//1000)

    def test_both_interpolation_poses_exist_when_each_frame_starts_rendering(self):
        needed=self.reads_before_mark()
        marks=[mark for mark in needed if mark>10]
        # A mark never needs more than MARK_READY_MS of audio past its time, and does need it.
        self.assertEqual(max(needed[m]*MODEL_QUANTUM*1000//RATE-m*MARK_MS for m in marks),MARK_READY_MS)
        for headroom in (160,240):
            for index in range(30,330):
                presented=index*1000/30;now=round((presented-headroom)*RATE/1000)
                following=int(presented//MARK_MS)+1          # the mixer blends the previous mark toward this one
                self.assertGreaterEqual(model_horizon(now,headroom)//MODEL_QUANTUM,needed[following])
        # The retired fixed 360ms read with the default 240ms headroom never had that mark.
        for index in range(30,330):
            presented=index*1000/30;now=round((presented-240)*RATE/1000)
            self.assertLess((now+RATE*360//1000)//MODEL_QUANTUM,needed[int(presented//MARK_MS)+1])

    async def replay(self,session,arrivals):
        """Deliver 20ms provider chunks at their arrival times with the model read running."""
        pending=list(arrivals)
        while pending or self.ms<arrivals[-1]+900:
            while pending and pending[0]<=self.ms:
                pending.pop(0);await session.on_audio(np.full(480,.1,np.float32))
            until=session.model_read_until()
            while session.ledger.readers['model'].sample+MODEL_QUANTUM<=until:session.ledger.read('model',MODEL_QUANTUM)
            self.ms+=1

    async def test_continuation_25ms_late_appends_without_silence_through_the_real_resampler(self):
        for headroom in (160,240):
            session=self.make_session(headroom)
            await self.replay(session,[500+20*i+(25 if i>=30 else 0) for i in range(60)])
            self.assertEqual(session.counts['audio_underruns'],0)
            spoken=[(start,start+len(pcm)//2) for start,pcm in session.ledger.parts if any(pcm)]
            self.assertGreater(len(spoken),20)
            # Every piece starts where the previous one ended: no silence inside the phrase.
            self.assertTrue(all(a[1]==b[0] for a,b in zip(spoken,spoken[1:])))
            await session.close()

    async def test_second_long_midphrase_delivery_stall_does_not_insert_silence(self):
        session=self.make_session(160)
        # A 1070ms hole between chunks, followed by the provider catching up in a burst.
        arrivals=[500+20*i for i in range(150)]
        arrivals=[max(t,500+20*30+1050) if i>=30 else t for i,t in enumerate(arrivals)]
        await self.replay(session,arrivals)
        self.assertEqual(session.counts['audio_underruns'],0)
        self.assertTrue(all(event['gap_ms']==0 for event in session.audio_delivery))
        await session.close()

    async def test_longer_stall_is_reported_as_midphrase_and_keeps_received_samples(self):
        session=self.make_session(160)
        session.output_resampler=SimpleNamespace(resample_chunk=lambda x,**kw:x)
        self.ms=500
        await session.on_audio(np.full(960,.1,np.float32))
        self.ms=2500;session.model_read_until()
        await session.on_audio(np.full(960,-.1,np.float32),last=True)
        self.assertEqual(session.counts['midphrase_audio_underruns'],1)
        self.assertTrue(session.audio_delivery[-1]['continuation'])
        self.assertGreater(session.audio_delivery[-1]['gap_ms'],0)
        self.assertEqual(len(self.spoken(session)),1920)
        self.ms=4000;session.model_read_until()
        await session.on_audio(np.full(960,.1,np.float32),last=True)
        self.assertEqual(session.counts['midphrase_audio_underruns'],1)
        self.assertFalse(session.audio_delivery[-1]['continuation'])
        await session.close()

    async def test_resampler_buffering_does_not_turn_a_new_phrase_into_an_underrun(self):
        session=self.make_session(160)
        self.ms=500
        await session.on_audio(np.full(480,.1,np.float32),last=True)
        self.ms=4000;session.model_read_until()
        # First 20ms of the next phrase is withheld by the real streaming resampler.
        await session.on_audio(np.full(480,.1,np.float32))
        self.assertTrue(session.audio_phrase_ended)
        await session.on_audio(np.full(480,.1,np.float32))
        self.assertEqual(session.counts['midphrase_audio_underruns'],0)
        self.assertFalse(session.audio_delivery[-1]['continuation'])
        self.assertGreater(session.audio_delivery[-1]['gap_ms'],0)
        await session.close()

    async def test_recorded_palabra_pacing_stays_contiguous_with_extra_lateness(self):
        for late_from in (None,8,35,61):
            session=self.make_session()
            arrivals=[500+offset+(25 if late_from is not None and i>=late_from else 0) for i,offset in enumerate(RECORDED_PHRASE)]
            await self.replay(session,arrivals)
            self.assertEqual(session.counts['audio_underruns'],0)
            await session.close()

    def spoken(self,session):
        return np.concatenate([np.frombuffer(pcm,'<i2') for _,pcm in session.ledger.parts if any(pcm)])

    async def test_phrase_ending_is_flushed_at_the_last_chunk_not_into_the_next_phrase(self):
        session=self.make_session();self.ms=1000
        for index in range(50):await session.on_audio(np.full(480,.5,np.float32),last=index==49)
        # Every sample of the phrase is in the ledger; the stream resampler alone would withhold 32ms.
        self.assertEqual(len(self.spoken(session)),50*960)
        first_end=session.audio_tail;self.ms=4000;session.model_read_until()
        for index in range(50):await session.on_audio(np.full(480,-.5,np.float32),last=index==49)
        second=self.spoken(session)[50*960:]
        self.assertEqual(len(second),50*960)
        self.assertLess(int(second.max()),3000)      # nothing of the first phrase leads the second
        self.assertGreater(session.audio_tail-50*960,first_end)
        await session.close()

    async def test_target_change_discards_audio_the_resampler_still_holds(self):
        session=self.make_session();self.ms=1000
        for _ in range(50):await session.on_audio(np.full(480,.5,np.float32))   # Italian, cut off without a last chunk
        italian=len(self.spoken(session));self.assertLess(italian,50*960)
        self.ms=4000;session.model_read_until()
        session.on_target('fr')
        for index in range(50):await session.on_audio(np.full(480,-.5,np.float32),last=index==49)
        french=self.spoken(session)[italian:]
        self.assertEqual(len(french),50*960);self.assertLess(int(french.max()),3000)
        await session.close()

    async def test_frames_rendered_before_their_following_mark_are_counted(self):
        for behind,expected in ((40,0),(-40,None)):
            session=self.make_session();session.now_sample=lambda:0
            session.epoch=time.monotonic()-4.4    # source frame is due 100ms from now
            for i in range(4):session.video.append((i*1000/30,i,bytes([16])*(640*360)+bytes([128])*(640*360//2)))
            for i in range(4):session.observations[i]=(np.zeros((360,640,3),np.uint8),None)
            def render(bgr,frame_id,ms,source_time_ms=None,behind=behind,speech_active=True):
                return bgr,{'state':'engineering_preview','mouth_replaced':True,'newest_mark_ms':ms+behind}
            session.visual=SimpleNamespace(push_marks=lambda batch:None,render=render,close=lambda:None,composite_alpha=np.ones((360,640),np.float32),identity_revision=0,worker=SimpleNamespace())
            task=asyncio.create_task(session.video_render())
            await asyncio.sleep(.2);task.cancel();await asyncio.gather(task,return_exceptions=True)
            self.assertGreaterEqual(session.counts['rendered_frames'],2)
            self.assertEqual(session.counts['pose_late_frames'],session.counts['rendered_frames'] if expected is None else expected)
            await session.close()

    async def test_first_chunk_is_published_one_listener_delay_after_it_arrives(self):
        session=self.make_session();session.output_resampler=SimpleNamespace(resample_chunk=lambda x,**kw:x)
        self.ms=1000
        await session.on_audio(np.full(960,.1,np.float32))
        self.assertEqual(session.audio_tail-960,phrase_start(RATE,240,PALABRA_CONTINUATION_MS))
        self.assertEqual((session.audio_tail-960-RATE)*1000//RATE,1680)
        await session.close()

    async def test_published_audio_timestamps_stay_monotonic_across_phrases(self):
        session=self.make_session();session.now_sample=lambda:int((time.monotonic()-session.epoch)*RATE)
        session.epoch=time.monotonic();session.epoch_ms=1_000_000;sent=[]
        async def send(kind,pcm,capture,present,rate,channels):sent.append((present,len(pcm)))
        session.output=SimpleNamespace(send=send)
        session.output_resampler=SimpleNamespace(resample_chunk=lambda x,**kw:x)
        publisher=asyncio.create_task(session.audio_publish())
        starts=[]
        for _ in range(3):                           # three phrases, as before and after a switch
            await session.on_audio(np.full(480,.1,np.float32));starts.append(session.audio_tail-480)
            session.ledger.silence_until(session.audio_tail+RATE//100)
            await asyncio.sleep(.03)
        publisher.cancel();await asyncio.gather(publisher,return_exceptions=True)
        self.assertEqual(starts,sorted(set(starts)))
        stamps=[stamp for stamp,_ in sent]
        self.assertGreaterEqual(len(stamps),5)
        self.assertEqual(stamps,[1_000_000+10*i for i in range(len(stamps))])
        self.assertEqual({size for _,size in sent},{960})
        await session.close()


if __name__=='__main__':unittest.main()
