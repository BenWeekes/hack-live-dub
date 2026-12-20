"""Gemini Live Translate adapter for the comparison page (docs/product-lab.md).

API settings follow commentary/experiments/live_translate/live_session.py and its dated
live_translate.md notes. Keys are read server-side only; no provider exception is published.
"""
import os
import re
from pathlib import Path

import numpy as np

MODEL = 'gemini-4-live-translate'
LANGUAGES = {'fr': 'French', 'es': 'Spanish', 'de': 'German', 'it': 'Italian',
             'pt': 'Portuguese', 'tr': 'Turkish', 'ja': 'Japanese', 'zh': 'Chinese', 'en': 'English'}


def load_key(path=None):
    key = os.environ.get('GEMINI_LIVE_KEY', '')
    if not key and path and Path(path).is_file():
        from dotenv import dotenv_values
        key = dotenv_values(path).get('GEMINI_LIVE_KEY', '') or ''
    return key


class GeminiTranslation:
    def __init__(self, key, language, on_audio, on_caption):
        if language not in LANGUAGES:
            raise ValueError('Unsupported target language')
        self.key, self.language = key, language
        self.on_audio, self.on_caption = on_audio, on_caption
        self.client = self.connection = self.session = None
        self.phrase_audio = False
        self.input_chunk_ms=40;self.pending=bytearray();self.paced_warm_input=False
        self.voice_name=os.getenv('GEMINI_TRANSLATION_VOICE','')
        self.source_hint=os.getenv('GEMINI_SOURCE_LANGUAGE_HINT','')

    def config(self):
        from google.genai import types
        options=dict(response_modalities=['AUDIO'],
            translation_config=types.TranslationConfig(target_language_code=self.language,echo_target_language=self.language=='en'),
            input_audio_transcription=types.AudioTranscriptionConfig(),output_audio_transcription=types.AudioTranscriptionConfig())
        if self.voice_name:
            options['speech_config']=types.SpeechConfig(voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=self.voice_name)))
        if self.source_hint in LANGUAGES:
            options['system_instruction']=(f'The source speaker is speaking {LANGUAGES[self.source_hint]}. '
                f'Translate faithfully into {LANGUAGES[self.language]}, including short phrases and closings. Do not add speech.')
        return types.LiveConnectConfig(**options)

    async def start(self):
        from google import genai
        from google.genai import types
        self.model_name = os.environ.get('GEMINI_LIVE_MODEL',MODEL)
        self.client = genai.Client(api_key=self.key, http_options={'api_version': 'v1beta'})
        config = self.config()
        self.connection = self.client.aio.live.connect(model=self.model_name, config=config)
        self.session = await self.connection.__aenter__()

    async def send(self, pcm):
        from google.genai import types
        self.pending.extend(pcm)
        count=self.input_chunk_ms*32
        while len(self.pending)>=count:
            data=bytes(self.pending[:count]);del self.pending[:count]
            await self.session.send_realtime_input(audio=types.Blob(data=data,mime_type='audio/pcm;rate=16000'))

    def discard_input_buffer(self):self.pending.clear()

    async def receive(self):
        while True:
            received = False
            async for message in self.session.receive():
                received = True
                content = message.server_content
                if content is None:
                    continue
                if content.model_turn:
                    for part in content.model_turn.parts or []:
                        inline = part.inline_data
                        if inline and inline.data:
                            match = re.search(r'(?:^|;)\s*rate=(\d+)', inline.mime_type or '')
                            if not match or int(match.group(1)) != 24000:
                                raise ValueError('Unsupported translated audio format')
                            data = bytes(inline.data)
                            if len(data) % 2:
                                raise ValueError('Invalid translated audio')
                            self.phrase_audio = True
                            await self.on_audio(np.frombuffer(data, '<i2').astype(np.float32)/32768)
                for attr, kind in (('input_transcription', 'source'),
                                   ('output_transcription', 'translated')):
                    transcript = getattr(content, attr, None)
                    if transcript and transcript.text:
                        await self.on_caption(kind, transcript.text)
                if self.phrase_audio and any(getattr(content,name,False) for name in ('generation_complete','turn_complete','interrupted')):
                    await self.on_audio(np.empty(0,np.float32),last=True)
                    self.phrase_audio = False
            if not received:
                raise RuntimeError('Translation stream ended')

    async def close(self):
        try:
            if self.connection is not None:
                await self.connection.__aexit__(None, None, None)
        finally:
            if self.client is not None:
                await self.client.aio.aclose()
