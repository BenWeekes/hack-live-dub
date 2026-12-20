"""Server-side Palabra S2S adapter; the final 24-kHz PCM feeds the shared ledger."""
import asyncio
import base64
import copy
import json
import secrets
import time
from collections import Counter, OrderedDict, deque
from contextlib import suppress
from pathlib import Path

import numpy as np
from .live_translate import LANGUAGES
from .limits import SESSION_SECONDS

SOURCE_LANGUAGE = 'en'
DELTA2_TARGETS = ('fr', 'es', 'de')
# Targets that may replace one another during a session; any other target is fixed at Start.
# Each one was accepted from English, delivered audio tagged with its own code and played
# without mid-phrase gaps at the continuation margin (docs/validation.md). A target added to
# LANGUAGES stays fixed until it has passed the same checks.
SWITCH_TARGETS = ('fr', 'es', 'de', 'it', 'pt', 'tr', 'ja', 'zh', 'en')
SET_TASK_SPACING = 1.1    # Palabra allows five set_task commands in five seconds.
ACK_SECONDS = 5           # An update is normally acknowledged within a quarter of a second.
PHRASE_IDLE_SECONDS = 3   # A phrase with no further provider message is treated as finished.
PHRASE_MEMORY = 512
# Palabra answers a refused set_task with one of these and keeps the running task unchanged.
UPDATE_REFUSALS = {'VALIDATION_ERROR': 'rejected', 'RATE_LIMIT_EXCEEDED': 'rate_limited'}


def task_settings(language, model="standard"):
    """The complete set_task payload. Every set_task replaces the whole task."""
    if model not in ('standard','delta2'):raise ValueError('Unsupported Palabra model')
    if model=='delta2' and language not in DELTA2_TARGETS:raise ValueError('Delta2 target unavailable')
    task = {
        'input_stream':{'content_type':'audio','source':{'type':'ws','format':'pcm_s16le','sample_rate':16000,'channels':1}},
        'output_stream':{'content_type':'audio','target':{'type':'ws','format':'pcm_s16le','sample_rate':24000,'channels':1}},
        # Partial transcriptions only reveal a phrase that is still being recognised; they are not captions.
        'pipeline':{'allowed_message_types':['partial_transcription','validated_transcription','translated_transcription'],
                    'preprocessing':{},'transcription':{'source_language':SOURCE_LANGUAGE},
                    'translations':[{'target_language':language,'speech_generation':{}}]}}
    if model=='delta2':
        task['pipeline']={
            'transcription':{'source_language':SOURCE_LANGUAGE,'detectable_languages':[],'diarize_speakers':False,
                'verification':{'allow_verification_glossaries':True,'allowed_verification_glossary_ids':None}},
            'translations':[{'target_language':language,'translation_model':'delta2',
                'allow_translation_glossaries':True,'allowed_translation_glossary_ids':None,
                'speech_generation':{'voice_cloning':False,'voice_id':'default_low',
                    'voice_timbre_detection':{'enabled':False,'high_timbre_voices':['default_high'],'low_timbre_voices':['default_low']}}}],
            'allowed_message_types':['translated_transcription','partial_transcription','partial_translated_transcription','validated_transcription']}
    return task



class PalabraStreamError(RuntimeError):
    """Only allowlisted metadata may reach logs/reports; never provider descriptions."""
    def __init__(self,category,body=None,close_code=None):
        super().__init__('Palabra stream ended' if category=='stream_closed' else 'Palabra provider error')
        body=body or {};code=body.get('code')
        allowed={'VALIDATION_ERROR','INTERNAL_ERROR','TRANSLATION_ERROR','TTS_ERROR',
                 'NO_SPEECH_DETECTED','NO_SPEECH_RECOGNIZED','AUDIO_STREAM_TOO_FAST',
                 'AUDIO_STREAM_TOO_SLOW','AUDIO_STREAM_STALLED','session_revoked',
                 'session_expired','max_duration_reached','session_in_use','session_already_used'}
        self.safe_details=dict(provider='palabra',category=category)
        if type(code) is int or (isinstance(code,str) and code in allowed):self.safe_details['code']=code
        if type(close_code) is int:self.safe_details['close_code']=close_code


class TargetRefused(RuntimeError):
    """A target update that did not take effect. The stream and its previous target remain usable."""
    def __init__(self,reason):
        super().__init__('Palabra target update '+reason)
        self.reason=reason


class PalabraTranslation:
    def __init__(self, credentials, language, on_audio, on_caption, on_target=None, model="standard", input_chunk_ms=320):
        if language not in LANGUAGES:
            raise ValueError('Unsupported target language')
        self.credentials, self.language = credentials, language
        self.model = model
        if input_chunk_ms not in (40,160,320):raise ValueError('Unsupported input chunk duration')
        self.input_chunk_ms=input_chunk_ms
        self.input_chunk_bytes=input_chunk_ms*32
        self.on_audio, self.on_caption, self.on_target = on_audio, on_caption, on_target
        self.http = self.ws = self.session_id = None
        self.pending = bytearray()
        self.task = task_settings(language,model=model)
        # Confirmed targets in order. The last one is the segment whose audio is admitted.
        self.segments = [language]
        self.updates = deque()        # (language, task, future) awaiting their answers, in send order
        self.phrases = OrderedDict()  # transcription id -> segment in which it first appeared
        self.hearing = {}             # partial transcription id -> last provider activity
        self.open = {}                # confirmed transcription id -> last provider activity
        self.dropped = Counter()
        self.command_time = None
        self.clock = time.monotonic

    async def start(self):
        from aiohttp import ClientSession, ClientTimeout
        c = self.credentials
        headers = ({'Authorization': 'Bearer '+c['PALABRA_API_KEY']} if c.get('PALABRA_API_KEY') else
                   {'ClientID': c['PALABRA_CLIENT_ID'], 'ClientSecret': c['PALABRA_CLIENT_SECRET']})
        self.http = ClientSession(headers=headers, timeout=ClientTimeout(total=25))
        try:
            async with self.http.post('https://api.palabra.ai/session-storage/v2/sessions',
                json={'intent':'s2s','connection_type':'ws','max_session_duration_seconds':SESSION_SECONDS,
                      'expires_in_seconds':120,'single_use':True}) as response:
                if response.status != 201:
                    raise RuntimeError('Palabra session refused')
                data = (await response.json())['data']
                self.session_id = data['id']
            self.ws = await self.http.ws_connect(
                'wss://streaming.palabra.ai/streaming-api/'+secrets.token_hex(16)+'/v1/speech-to-speech/stream',
                params={'token':data['token']}, heartbeat=10, max_msg_size=2*1024*1024)
            await self.ws.send_json({'message_type':'set_task','data':self.task})
            self.command_time = self.clock()
            async with asyncio.timeout(25):
                while True:
                    message = await self.ws.receive_json()
                    body = self.body(message)
                    if message.get('message_type') == 'error':
                        raise RuntimeError('Palabra task refused')
                    if (message.get('message_type') == 'task_status' and body.get('command') == 'set_task'
                        and body.get('task_status') == 'running'):
                        break
        except BaseException:
            await self.close()
            raise

    @staticmethod
    def body(message):
        data = message.get('data') or {}
        return json.loads(data) if isinstance(data,str) else data

    async def send(self, pcm):
        self.pending.extend(pcm)
        # Input is 16k mono PCM16, paced by the source clock in configured chunks.
        while len(self.pending) >= self.input_chunk_bytes:
            data=bytes(self.pending[:self.input_chunk_bytes]);del self.pending[:self.input_chunk_bytes]
            await self.ws.send_json({'message_type':'input_audio_data',
                                     'data':{'data':base64.b64encode(data).decode('ascii')}})

    def discard_input_buffer(self):
        self.pending.clear()

    async def wait_command_slot(self):
        if self.command_time is not None:
            delay=SET_TASK_SPACING-(self.clock()-self.command_time)
            if delay>0:await asyncio.sleep(delay)

    async def set_target(self, language):
        """Replace the target on the running task and wait for Palabra to answer.

        An update sent while a phrase is in flight truncates that phrase at the provider, so the
        caller waits for `phrase_open()` to clear first. The receive loop applies the answer at its
        place in the message order; this only reports it.
        """
        if language not in (DELTA2_TARGETS if self.model=='delta2' else LANGUAGES):
            raise ValueError('Unsupported target language')
        if self.ws is None:
            raise TargetRefused('send_failed')
        await self.wait_command_slot()
        task=copy.deepcopy(self.task)
        task['pipeline']['translations'][0]['target_language']=language
        update=(language,task,asyncio.get_running_loop().create_future())
        self.updates.append(update);self.command_time=self.clock()
        try:await self.ws.send_json({'message_type':'set_task','data':task})
        except Exception:
            with suppress(ValueError):self.updates.remove(update)
            raise TargetRefused('send_failed') from None
        # A late answer still resolves this entry, so later answers keep matching their commands.
        try:applied,detail=await asyncio.wait_for(asyncio.shield(update[2]),ACK_SECONDS)
        except asyncio.TimeoutError:raise TargetRefused('no_acknowledgement') from None
        if not applied:raise TargetRefused(detail)
        return detail

    def answer(self, applied, detail):
        language,task,future=self.updates.popleft()
        if applied:
            self.task=task
            if language!=self.language:
                self.language=language;self.segments.append(language)
                if self.on_target:self.on_target(language)
        if not future.done():future.set_result((applied,detail))

    def touch(self, phrase, partial=False):
        """Note provider activity for a phrase; returns the segment it first appeared in."""
        if not isinstance(phrase,str) or not phrase:return None
        if phrase not in self.phrases:
            self.phrases[phrase]=len(self.segments)-1
            while len(self.phrases)>PHRASE_MEMORY:self.phrases.popitem(last=False)
        if partial:self.hearing[phrase]=self.clock()
        else:
            # A confirmed part extends the id of the partial it came from.
            for heard in [p for p in self.hearing if phrase.startswith(p)]:del self.hearing[heard]
            self.open[phrase]=self.clock()
        return self.phrases[phrase]

    def admit(self, language, phrase, last):
        """Route one audio chunk: only the current segment's phrases reach playback."""
        segment=self.touch(phrase);current=len(self.segments)-1
        reason=None
        if language!=self.language:reason='inactive_target'
        # The same language again after a return trip: the tag alone cannot place this chunk,
        # but a phrase first seen under an earlier segment with this target belongs to it.
        elif segment is not None and segment!=current and self.segments[segment]==language:reason='earlier_segment'
        if last or reason:self.open.pop(phrase,None)
        if reason:self.dropped[reason]+=1
        return reason is None

    def phrase_open(self):
        """True while Palabra is still recognising, translating or delivering a phrase."""
        cutoff=self.clock()-PHRASE_IDLE_SECONDS
        for group in (self.hearing,self.open):
            for phrase in [p for p,seen in group.items() if seen<cutoff]:del group[phrase]
        return bool(self.hearing or self.open)

    async def receive(self):
        from aiohttp import WSMsgType
        async for raw in self.ws:
            if raw.type != WSMsgType.TEXT:
                raise PalabraStreamError('stream_closed',close_code=getattr(self.ws,'close_code',None))
            message=json.loads(raw.data);body=self.body(message);kind=message.get('message_type')
            if kind=='error':
                # Each set_task gets one answer, in order. Any other error still ends the stream.
                code=body.get('code')
                refusal=UPDATE_REFUSALS.get(code) if self.updates and isinstance(code,str) else None
                if refusal is None:raise PalabraStreamError('provider_error',body)
                self.answer(False,refusal)
            elif kind=='task_status':
                if body.get('command')=='set_task' and body.get('task_status')=='running' and self.updates:
                    self.answer(True,body.get('event'))
            elif kind=='output_audio_data':
                language=body.get('language')
                if language not in self.segments and language not in [update[0] for update in self.updates]:
                    raise ValueError('Unexpected translated language')
                pcm=base64.b64decode(body['data'],validate=True)
                if len(pcm)%2 or len(pcm)>480000:raise ValueError('Invalid translated PCM')
                last=bool(body.get('last_chunk'))
                if self.admit(language,body.get('transcription_id'),last) and (pcm or last):
                    await self.on_audio(np.frombuffer(pcm,'<i2').astype(np.float32)/32768,last=last)
            elif kind in ('partial_transcription','validated_transcription','translated_transcription'):
                transcription=body.get('transcription') or {}
                if not isinstance(transcription,dict):transcription={}
                self.touch(transcription.get('transcription_id'),partial=kind=='partial_transcription')
                text=body.get('text') or transcription.get('text')
                if kind!='partial_transcription' and isinstance(text,str) and text:
                    await self.on_caption('translated' if kind=='translated_transcription' else 'source',text)
        raise PalabraStreamError('stream_closed',close_code=getattr(self.ws,'close_code',None))

    async def close(self):
        if self.ws is not None:
            with suppress(Exception):await self.ws.close()
            self.ws=None
        if self.http is not None:
            if self.session_id:
                with suppress(Exception):
                    async with self.http.delete('https://api.palabra.ai/session-storage/v2/sessions/'+self.session_id):pass
                self.session_id=None
            await self.http.close();self.http=None


def credentials(path=None):
    import os
    from dotenv import dotenv_values
    path=Path(path or '.env')
    values=dotenv_values(path) if path.is_file() else {}
    return {key:os.environ.get(key) or values.get(key,'') for key in
            ('PALABRA_API_KEY','PALABRA_CLIENT_ID','PALABRA_CLIENT_SECRET')}
