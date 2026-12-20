import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch
import numpy as np
from live_dub.live_translate import GeminiTranslation

class GeminiChecks(unittest.IsolatedAsyncioTestCase):
    async def test_optional_preset_voice_is_consistent_without_claiming_a_speed_control(self):
        with patch.dict('os.environ',{'GEMINI_TRANSLATION_VOICE':'Charon','GEMINI_SOURCE_LANGUAGE_HINT':'en'}):
            adapter=GeminiTranslation('not-real','fr',None,None)
            config=adapter.config()
            self.assertEqual(config.speech_config.voice_config.prebuilt_voice_config.voice_name,'Charon')
            self.assertEqual(config.translation_config.target_language_code,'fr')
            self.assertIn('English',str(config.system_instruction))

    async def test_live_translate_configuration_and_pcm_contract(self):
        session=SimpleNamespace(send_realtime_input=AsyncMock())
        connection=SimpleNamespace(__aenter__=AsyncMock(return_value=session),__aexit__=AsyncMock())
        connect=unittest.mock.Mock(return_value=connection)
        client=SimpleNamespace(aio=SimpleNamespace(live=SimpleNamespace(connect=connect),aclose=AsyncMock()))
        with patch('google.genai.Client',return_value=client) as factory:
            adapter=GeminiTranslation('not-a-real-key','fr',None,None);await adapter.start()
            self.assertEqual(factory.call_args.kwargs['http_options']['api_version'],'v1beta')
            config=connect.call_args.kwargs['config']
            self.assertEqual(config.translation_config.target_language_code,'fr')
            self.assertFalse(config.translation_config.echo_target_language)
            pcm=b'\x01\x00'*640
            await adapter.send(pcm)
            blob=session.send_realtime_input.await_args.kwargs['audio']
            self.assertEqual(blob.mime_type,'audio/pcm;rate=16000');self.assertEqual(blob.data,pcm)
            await adapter.close();client.aio.aclose.assert_awaited_once();connection.__aexit__.assert_awaited_once()
    async def test_english_target_explicitly_echoes_english_source(self):
        connection=SimpleNamespace(__aenter__=AsyncMock(return_value=object()),__aexit__=AsyncMock())
        connect=unittest.mock.Mock(return_value=connection)
        client=SimpleNamespace(aio=SimpleNamespace(live=SimpleNamespace(connect=connect),aclose=AsyncMock()))
        with patch('google.genai.Client',return_value=client):
            adapter=GeminiTranslation('not-real','en',None,None)
            await adapter.start()
            self.assertTrue(connect.call_args.kwargs['config'].translation_config.echo_target_language)
            await adapter.close()

    async def test_phrase_end_flushes_once_before_following_turn(self):
        audio=AsyncMock();adapter=GeminiTranslation('not-real','fr',audio,AsyncMock())
        pcm=np.array([1000,-1000],dtype='<i2').tobytes()
        calls=0
        async def messages():
            nonlocal calls
            calls+=1
            if calls>1:return
            for name in ['audio','generation_complete','turn_complete','audio','interrupted']:
                part=SimpleNamespace(inline_data=SimpleNamespace(data=pcm,mime_type='audio/pcm;rate=24000'))
                yield SimpleNamespace(server_content=SimpleNamespace(model_turn=SimpleNamespace(parts=[part]) if name=='audio' else None,
                    input_transcription=None,output_transcription=None,**({name:True} if name!='audio' else {})))
        adapter.session=SimpleNamespace(receive=messages)
        with self.assertRaisesRegex(RuntimeError,'ended'):await adapter.receive()
        self.assertEqual(audio.await_count,4)
        self.assertEqual([call.kwargs for call in audio.await_args_list],[{},dict(last=True),{},dict(last=True)])
        self.assertEqual(len(audio.await_args_list[1].args[0]),0)

    async def test_received_audio_and_both_transcripts(self):
        audio=AsyncMock();caption=AsyncMock();adapter=GeminiTranslation('not-real','fr',audio,caption)
        pcm=np.array([0,32767,-32768],dtype='<i2').tobytes();calls=0
        async def messages():
            nonlocal calls
            calls+=1
            if calls>1:return
            yield SimpleNamespace(server_content=SimpleNamespace(model_turn=SimpleNamespace(parts=[SimpleNamespace(inline_data=SimpleNamespace(data=pcm,mime_type='audio/pcm;rate=24000'))]),input_transcription=SimpleNamespace(text='Hello'),output_transcription=SimpleNamespace(text='Bonjour')))
        adapter.session=SimpleNamespace(receive=messages)
        with self.assertRaisesRegex(RuntimeError,'ended'):await adapter.receive()
        np.testing.assert_allclose(audio.await_args.args[0],[0,32767/32768,-1])
        self.assertEqual(caption.await_args_list[0].args,('source','Hello'))
        self.assertEqual(caption.await_args_list[1].args,('translated','Bonjour'))
