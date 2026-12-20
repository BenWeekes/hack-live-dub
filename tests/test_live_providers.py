"""Provider boundaries: paced chunks, target validation, PCM and caption parsing."""
import asyncio
import base64
import copy
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch
import numpy as np
from aiohttp import WSMsgType
from live_dub.palabra_translate import (PHRASE_IDLE_SECONDS,SET_TASK_SPACING,SWITCH_TARGETS,PalabraTranslation,
    PalabraStreamError,TargetRefused,task_settings,DELTA2_TARGETS)
from live_dub.translation import make_translation


class Messages:
    def __init__(self,messages):self.messages=iter(messages)
    def __aiter__(self):return self
    async def __anext__(self):
        try:return SimpleNamespace(type=WSMsgType.TEXT,data=json.dumps(next(self.messages)))
        except StopIteration:raise StopAsyncIteration


class ProviderChecks(unittest.IsolatedAsyncioTestCase):
    def adapter(self,language='fr'):
        self.audio=AsyncMock();self.caption=AsyncMock()
        return PalabraTranslation({},language,self.audio,self.caption)

    async def test_shorter_input_packets_preserve_sample_boundaries(self):
        t=PalabraTranslation({},'fr',self.audio if hasattr(self,'audio') else AsyncMock(),AsyncMock(),model='delta2',input_chunk_ms=160)
        t.ws=SimpleNamespace(send_json=AsyncMock())
        await t.send(bytes(5118));t.ws.send_json.assert_not_awaited()
        await t.send(b'\x01\x02\x03\x04')
        message=t.ws.send_json.await_args.args[0]
        self.assertEqual(len(base64.b64decode(message['data']['data'])),5120)
        self.assertEqual(t.pending,b'\x03\x04')

    async def test_40ms_packets_preserve_samples_at_25_packets_per_second(self):
        t=PalabraTranslation({},'es',AsyncMock(),AsyncMock(),model='delta2',input_chunk_ms=40)
        t.ws=SimpleNamespace(send_json=AsyncMock())
        samples=bytes(range(256))*125
        for index in range(0,len(samples),640):await t.send(samples[index:index+640])
        packets=[base64.b64decode(call.args[0]['data']['data']) for call in t.ws.send_json.await_args_list]
        self.assertEqual(len(packets),25)
        self.assertEqual(set(map(len,packets)),{1280})
        self.assertEqual(b''.join(packets),samples)
        self.assertFalse(t.pending)

    def test_delta2_settings_are_explicit_and_preserve_its_queue_defaults(self):
        for target in DELTA2_TARGETS:
            task=task_settings(target,model='delta2')
            translation=task['pipeline']['translations'][0]
            self.assertEqual(translation['translation_model'],'delta2')
            self.assertEqual(translation['target_language'],target)
            self.assertNotIn('translation_queue_configs',task['pipeline'])
            self.assertNotIn('sentence_splitter',task['pipeline']['transcription'])
        for target in ['en','zh','ja','tr']:
            with self.assertRaises(ValueError):task_settings(target,model='delta2')

    async def test_input_only_sends_complete_320ms_chunks(self):
        t=self.adapter();t.ws=SimpleNamespace(send_json=AsyncMock())
        await t.send(bytes(10238));t.ws.send_json.assert_not_awaited()
        await t.send(b'\x01\x02\x03\x04')
        message=t.ws.send_json.await_args.args[0]
        self.assertEqual(len(base64.b64decode(message['data']['data'])),10240)
        self.assertEqual(t.pending,b'\x03\x04')

    async def test_output_pcm_and_nested_caption(self):
        t=self.adapter();pcm=np.array([0,32767,-32768],dtype='<i2').tobytes()
        t.ws=Messages([{'message_type':'output_audio_data','data':{'language':'fr','data':base64.b64encode(pcm).decode()}},
                       {'message_type':'translated_transcription','data':{'transcription':{'text':'Bonjour'}}}])
        with self.assertRaisesRegex(RuntimeError,'ended'):await t.receive()
        np.testing.assert_allclose(self.audio.await_args.args[0],[0,32767/32768,-1])
        self.caption.assert_awaited_once_with('translated','Bonjour')

    async def test_wrong_language_never_drives_mouth(self):
        t=self.adapter();t.ws=Messages([{'message_type':'output_audio_data','data':{'language':'en','data':'AAAA'}}])
        with self.assertRaises(ValueError):await t.receive()
        self.audio.assert_not_awaited()

    async def test_invalid_pcm_refused(self):
        for payload in ['@@@',base64.b64encode(b'x').decode()]:
            t=self.adapter();t.ws=Messages([{'message_type':'output_audio_data','data':{'language':'fr','data':payload}}])
            with self.assertRaises(ValueError):await t.receive()
            self.audio.assert_not_awaited()

    async def test_provider_error_metadata_never_echoes_secrets(self):
        for code in ['private-key-canary','INTERNAL_ERROR',202103]:
            t=self.adapter();t.ws=Messages([{'message_type':'error','data':{'code':code,'desc':'private-key-canary','reason':'private-key-canary'}}])
            with self.assertRaises(PalabraStreamError) as error:await t.receive()
            self.assertNotIn('private-key-canary',str(error.exception))
            self.assertNotIn('private-key-canary',json.dumps(error.exception.safe_details))
            if code!='private-key-canary':self.assertEqual(error.exception.safe_details['code'],code)

    async def test_stream_close_carries_safe_close_code(self):
        t=self.adapter();t.ws=Messages([]);t.ws.close_code=1006
        with self.assertRaises(PalabraStreamError) as error:await t.receive()
        self.assertEqual(error.exception.safe_details,{'provider':'palabra','category':'stream_closed','close_code':1006})

    def test_explicit_selection(self):
        with self.assertRaises(ValueError):make_translation('fallback','fr',None,None)
        with self.assertRaises(ValueError):self.adapter('unknown')



class Socket:
    """Scripted Palabra stream: the test queues server messages and reads the commands sent."""
    def __init__(self):self.incoming=asyncio.Queue();self.sent=[];self.close_code=None
    async def send_json(self,message):self.sent.append(message)
    def push(self,kind,**data):self.incoming.put_nowait({'message_type':kind,'data':data})
    def __aiter__(self):return self
    async def __anext__(self):
        return SimpleNamespace(type=WSMsgType.TEXT,data=json.dumps(await self.incoming.get()))


async def settle():
    for _ in range(5):await asyncio.sleep(0)


class TargetSwitchChecks(unittest.IsolatedAsyncioTestCase):
    PCM=base64.b64encode(np.array([1000,-1000],dtype='<i2').tobytes()).decode()
    UPDATED=dict(command='set_task',event='updated',task_status='running')

    async def asyncSetUp(self):
        self.audio=AsyncMock();self.caption=AsyncMock();self.targets=[];self.now=[100.]
        self.t=PalabraTranslation({},'it',self.audio,self.caption,self.targets.append)
        self.t.clock=lambda:self.now[0];self.socket=self.t.ws=Socket()
        self.receiver=asyncio.create_task(self.t.receive())
        self.addAsyncCleanup(self.stop)

    async def stop(self):
        self.receiver.cancel();await asyncio.gather(self.receiver,return_exceptions=True)

    async def chunk(self,language,phrase,last=False):
        self.socket.push('output_audio_data',language=language,transcription_id=phrase,last_chunk=last,data=self.PCM)
        await settle()
        return self.audio.await_count

    async def switch(self,language,kind='task_status',**answer):
        self.now[0]+=SET_TASK_SPACING
        request=asyncio.create_task(self.t.set_target(language));await settle()
        self.socket.push(kind,**(answer or self.UPDATED))
        return await asyncio.wait_for(asyncio.gather(request,return_exceptions=True),2)

    async def test_update_is_the_complete_current_task_with_only_the_target_changed(self):
        request=asyncio.create_task(self.t.set_target('fr'));await settle()
        expected=copy.deepcopy(task_settings('it'));expected['pipeline']['translations'][0]['target_language']='fr'
        self.assertEqual(self.socket.sent,[{'message_type':'set_task','data':expected}])
        self.assertEqual(expected['pipeline']['transcription'],{'source_language':'en'})
        # Sending is not switching: Italian stays current until Palabra acknowledges.
        self.assertEqual(self.t.language,'it');self.assertEqual(self.targets,[])
        self.socket.push('task_status',**self.UPDATED)
        self.assertEqual(await asyncio.wait_for(request,2),'updated')
        self.assertEqual(self.t.language,'fr');self.assertEqual(self.targets,['fr'])
        self.assertEqual(self.t.task,expected)
        # The return update starts from that task, not from the settings used at Start.
        await self.switch('it')
        self.assertEqual(self.socket.sent[-1]['data'],task_settings('it'))
        self.assertEqual(self.targets,['fr','it'])

    async def test_acknowledgement_position_decides_which_target_a_chunk_belongs_to(self):
        request=asyncio.create_task(self.t.set_target('fr'));await settle()
        self.assertEqual(await self.chunk('it','a_part_0'),1)   # sent before the update applied
        self.assertEqual(await self.chunk('fr','b_part_0'),1)   # not confirmed yet: never played
        self.socket.push('task_status',**self.UPDATED);await asyncio.wait_for(request,2)
        self.assertEqual(await self.chunk('it','a_part_0'),1)   # late PCM from the previous target
        self.assertEqual(await self.chunk('fr','c_part_0'),2)
        self.assertEqual(self.t.dropped,{'inactive_target':2})
        self.assertFalse(self.receiver.done())

    async def test_italian_french_italian_drops_audio_from_the_first_italian_segment(self):
        self.socket.push('validated_transcription',transcription={'transcription_id':'a_part_0','text':'One'})
        self.assertEqual(await self.chunk('it','a_part_0'),1)
        await self.switch('fr')
        self.assertEqual(await self.chunk('fr','b_part_0',last=True),2)
        # Heard under French, spoken once Italian is current again: this is new Italian audio.
        self.socket.push('partial_transcription',transcription={'transcription_id':'d','text':'Four'})
        await self.switch('it')
        self.assertEqual(self.t.segments,['it','fr','it'])
        # The tag says Italian, but this phrase began in the first Italian segment.
        self.assertEqual(await self.chunk('it','a_part_0'),2)
        self.assertEqual(await self.chunk('fr','b_part_0'),2)
        self.assertEqual(await self.chunk('it','c_part_0'),3)
        self.assertEqual(await self.chunk('it','d'),4)
        self.assertEqual(self.t.dropped,{'earlier_segment':1,'inactive_target':1})
        self.assertFalse(self.t.open.get('a_part_0'))
        self.assertFalse(self.receiver.done())

    async def test_spanish_german_spanish_drops_audio_from_the_first_spanish_segment(self):
        # The same routing as Italian and French, for a pair that shares neither code.
        await self.switch('es')
        self.socket.push('validated_transcription',transcription={'transcription_id':'a_part_0','text':'One'})
        self.assertEqual(await self.chunk('es','a_part_0'),1)
        await self.switch('de')
        self.assertEqual(await self.chunk('es','a_part_0'),1)   # late Spanish while German is current
        self.assertEqual(await self.chunk('de','b_part_0',last=True),2)
        await self.switch('es')
        self.assertEqual(self.t.segments,['it','es','de','es'])
        self.assertEqual(await self.chunk('es','a_part_0'),2)   # tagged Spanish, but from the first segment
        self.assertEqual(await self.chunk('de','b_part_0'),2)
        self.assertEqual(await self.chunk('es','c_part_0',last=True),3)
        self.assertEqual(self.t.dropped,{'earlier_segment':1,'inactive_target':2})
        self.assertEqual(self.targets,['es','de','es']);self.assertFalse(self.receiver.done())

    async def test_every_validated_target_is_sent_as_the_complete_task(self):
        for index,target in enumerate([code for code in SWITCH_TARGETS if code!='it']+['it']):
            self.assertEqual(await self.switch(target),['updated'])
            expected=task_settings('it');expected['pipeline']['translations'][0]['target_language']=target
            self.assertEqual(self.socket.sent[-1],{'message_type':'set_task','data':expected})
            self.assertEqual(self.t.language,target)
            self.assertEqual(await self.chunk(target,f'p{index}',last=True),index+1)
        self.assertEqual(self.targets,[code for code in SWITCH_TARGETS if code!='it']+['it'])
        self.assertEqual(self.t.dropped,{})

    async def test_rejected_update_keeps_the_stream_and_a_retry_succeeds(self):
        for code,reason in (('VALIDATION_ERROR','rejected'),('RATE_LIMIT_EXCEEDED','rate_limited')):
            result,=await self.switch('fr','error',code=code,desc='private-key-canary')
            self.assertIsInstance(result,TargetRefused);self.assertEqual(result.reason,reason)
            self.assertNotIn('private-key-canary',str(result))
            self.assertEqual(self.t.language,'it');self.assertFalse(self.t.updates);self.assertEqual(self.targets,[])
            self.assertFalse(self.receiver.done())
        self.assertEqual(await self.chunk('it','a_part_0'),1)
        self.assertEqual(await self.switch('fr'),['updated'])
        self.assertEqual(self.t.language,'fr')
        self.assertEqual(await self.chunk('fr','b_part_0'),2)

    async def test_other_errors_still_end_the_stream(self):
        # A validation error with no update outstanding is not about a target change.
        self.socket.push('error',code='VALIDATION_ERROR');await settle()
        self.assertIsInstance(self.receiver.exception(),PalabraStreamError)
        self.receiver=asyncio.create_task(self.t.receive())
        request=asyncio.create_task(self.t.set_target('fr'));await settle()
        self.socket.push('error',code='INTERNAL_ERROR');await settle()
        self.assertIsInstance(self.receiver.exception(),PalabraStreamError)
        request.cancel();await asyncio.gather(request,return_exceptions=True)

    async def test_unanswered_update_is_reported_and_a_late_acknowledgement_still_applies(self):
        with patch('live_dub.palabra_translate.ACK_SECONDS',.01):
            with self.assertRaises(TargetRefused) as refused:await self.t.set_target('fr')
        self.assertEqual(refused.exception.reason,'no_acknowledgement')
        self.assertEqual(self.t.language,'it')
        # The retry is a second command; each answer still resolves its own command in order.
        self.now[0]+=SET_TASK_SPACING
        retry=asyncio.create_task(self.t.set_target('fr'));await settle()
        self.socket.push('task_status',**self.UPDATED);await settle()
        self.assertEqual(self.t.language,'fr');self.assertFalse(retry.done())
        self.socket.push('task_status',command='set_task',event='unchanged',task_status='running')
        self.assertEqual(await asyncio.wait_for(retry,2),'unchanged')
        self.assertEqual(self.targets,['fr']);self.assertEqual(self.t.segments,['it','fr'])

    async def test_failed_send_is_a_refusal_without_a_dangling_update(self):
        async def broken(message):raise ConnectionResetError('private-key-canary')
        self.socket.send_json=broken
        with self.assertRaises(TargetRefused) as refused:await self.t.set_target('fr')
        self.assertEqual(refused.exception.reason,'send_failed');self.assertFalse(self.t.updates)
        self.assertNotIn('private-key-canary',str(refused.exception))

    async def test_updates_are_spaced_inside_the_provider_command_limit(self):
        self.assertEqual(await self.switch('fr'),['updated'])
        delays=[];real=asyncio.sleep
        async def sleep(delay,*args):delays.append(delay);await real(0)
        self.now[0]+=.3
        with patch('live_dub.palabra_translate.asyncio.sleep',sleep):
            request=asyncio.create_task(self.t.set_target('it'));await settle()
            self.socket.push('task_status',**self.UPDATED);await asyncio.wait_for(request,2)
        self.assertAlmostEqual(max(delays),SET_TASK_SPACING-.3)

    async def test_phrase_is_open_from_first_partial_until_its_last_chunk(self):
        self.assertFalse(self.t.phrase_open())
        self.socket.push('partial_transcription',transcription={'transcription_id':'a','text':'Please'});await settle()
        self.assertTrue(self.t.phrase_open());self.caption.assert_not_awaited()
        # The confirmed part extends the partial's id; the phrase stays open through its audio.
        self.socket.push('validated_transcription',transcription={'transcription_id':'a_part_0','text':'Please bring me the blue mug.'})
        self.socket.push('translated_transcription',transcription={'transcription_id':'a_part_0','language':'it','text':'Portami la tazza blu.'})
        await self.chunk('it','a_part_0')
        self.assertEqual(self.t.hearing,{});self.assertTrue(self.t.phrase_open())
        self.assertEqual([call.args[0] for call in self.caption.await_args_list],['source','translated'])
        self.assertFalse(self.audio.await_args.kwargs['last'])
        await self.chunk('it','a_part_0',last=True)
        self.assertFalse(self.t.phrase_open())
        # The session flushes its resampler on this flag so the phrase ends complete.
        self.assertTrue(self.audio.await_args.kwargs['last'])

    async def test_phrase_without_audio_stops_blocking_after_the_idle_limit(self):
        self.socket.push('partial_transcription',transcription={'transcription_id':'noise','text':'uh'})
        self.socket.push('validated_transcription',transcription={'transcription_id':'b_part_0','text':'Dropped.'});await settle()
        self.now[0]+=PHRASE_IDLE_SECONDS-.1;self.assertTrue(self.t.phrase_open())
        self.now[0]+=.2;self.assertFalse(self.t.phrase_open())


if __name__=='__main__':unittest.main()
