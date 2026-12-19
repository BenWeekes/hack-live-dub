import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch
import numpy as np
from live_dub.live_translate import GeminiTranslation

class GeminiChecks(unittest.IsolatedAsyncioTestCase):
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
            await adapter.send(b'\x01\x00')
            blob=session.send_realtime_input.await_args.kwargs['audio']
            self.assertEqual(blob.mime_type,'audio/pcm;rate=16000');self.assertEqual(blob.data,b'\x01\x00')
            await adapter.close();client.aio.aclose.assert_awaited_once();connection.__aexit__.assert_awaited_once()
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
