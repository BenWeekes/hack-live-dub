"""Bounded credential broker. Browser media never passes through this module."""
import asyncio
import secrets
import time
from collections import deque
from datetime import datetime, timedelta, timezone

from aiohttp import ClientSession, ClientTimeout
from .live_translate import LANGUAGES, MODEL, load_key
from .palabra_translate import credentials, task_settings, DELTA2_TARGETS


class BrokerRefused(RuntimeError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class BrowserTokens:
    def __init__(self, env=None):
        self.env = env
        self.attempts = deque()
        self.leases = {}
        self.pending = False

    async def exchange(self, provider, headers, body):
        url = ('https://api.palabra.ai/session-storage/v2/sessions' if provider == 'palabra'
               else 'https://generativelanguage.googleapis.com/v1beta/auth_tokens')
        async with ClientSession(timeout=ClientTimeout(total=15)) as http:
            async with http.post(url, headers=headers, json=body) as response:
                if response.status not in (200, 201):
                    raise BrokerRefused(502, 'Provider refused temporary session')
                return await response.json()

    async def mint(self, provider, language, owner):
        if provider not in ('palabra', 'gemini') or language not in LANGUAGES:
            raise BrokerRefused(400, 'Unsupported provider or language')
        if provider == 'palabra' and language not in DELTA2_TARGETS:
            raise BrokerRefused(400, 'Delta2 supports French, Spanish and German here')
        now = time.monotonic()
        # No token strings are kept in controller state. Include the connection window
        # when bounding a Palabra lease: its stream lifetime begins at connection.
        self.leases = {k: v for k, v in self.leases.items() if v['until'] > now}
        while self.attempts and now - self.attempts[0] >= 60:
            self.attempts.popleft()
        if self.pending or len(self.leases) >= 2 or len(self.attempts) >= 3:
            raise BrokerRefused(429, 'Browser session limit; stop the current test or wait one minute')
        self.attempts.append(now)
        self.pending = True
        try:
            if provider == 'palabra':
                c = credentials(self.env)
                if c.get('PALABRA_API_KEY'):
                    headers = {'Authorization': 'Bearer ' + c['PALABRA_API_KEY']}
                elif c.get('PALABRA_CLIENT_ID') and c.get('PALABRA_CLIENT_SECRET'):
                    headers = {'ClientID': c['PALABRA_CLIENT_ID'], 'ClientSecret': c['PALABRA_CLIENT_SECRET']}
                else:
                    raise BrokerRefused(503, 'Palabra credentials are not configured')
                result = await self.exchange(provider, headers, dict(intent='s2s', connection_type='ws',
                    expires_in_seconds=60, max_session_duration_seconds=180, single_use=True))
                token = result['data']['token']
                session_id = result['data']['id']
                if not isinstance(session_id, str) or not session_id.startswith('ses_') or not session_id.replace('_', '').isalnum():
                    raise BrokerRefused(502, 'Invalid provider session response')
                setup = {'message_type': 'set_task', 'data': task_settings(language, 'delta2')}
                endpoint = 'wss://streaming.palabra.ai/streaming-api/' + secrets.token_hex(16) + '/v1/speech-to-speech/stream'
                auth_parameter = 'token'
            else:
                key = load_key(self.env)
                if not key:
                    raise BrokerRefused(503, 'Gemini credentials are not configured')
                headers = {'x-goog-api-key': key}
                stamp = datetime.now(timezone.utc)
                iso = lambda seconds: (stamp + timedelta(seconds=seconds)).isoformat().replace('+00:00', 'Z')
                setup = dict(model='models/' + MODEL, generationConfig={'responseModalities': ['AUDIO'],
                    'translationConfig': {'targetLanguageCode': language, 'echoTargetLanguage': language == 'en'}},
                    inputAudioTranscription={}, outputAudioTranscription={})
                result = await self.exchange(provider, headers, dict(uses=1, expireTime=iso(180),
                    newSessionExpireTime=iso(60), bidiGenerateContentSetup=setup))
                token = result['name']
                session_id = None
                endpoint = 'wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContentConstrained'
                auth_parameter = 'access_token'
                setup = {'setup': setup}
            if not isinstance(token, str) or not token or len(token) > 16384:
                raise BrokerRefused(502, 'Invalid temporary credential response')
            handle = secrets.token_hex(16)
            self.leases[handle] = dict(owner=owner, provider=provider, session_id=session_id,
                                      headers=headers if provider == 'palabra' else {}, until=now + 240)
            return dict(id=handle, provider=provider, language=language, token=token,
                        endpoint=endpoint, authParameter=auth_parameter, setup=setup,
                        connectWithinSeconds=60, maximumSeconds=180, singleUse=True)
        except BrokerRefused:
            raise
        except Exception:
            # Response bodies, headers and URL exceptions can contain credentials.
            raise BrokerRefused(502, 'Temporary session could not be created') from None
        finally:
            self.pending = False

    async def release(self, handle, owner):
        lease = self.leases.get(handle)
        if not lease or lease['owner'] != owner:
            return False
        if lease['provider'] == 'palabra':
            try:
                async with ClientSession(timeout=ClientTimeout(total=8)) as http:
                    async with http.delete('https://api.palabra.ai/session-storage/v2/sessions/' + lease['session_id'],
                                           headers=lease['headers']) as response:
                        if response.status not in (200, 204, 404, 410):
                            return False
            except Exception:
                return False
            self.leases.pop(handle, None)
        # Gemini tokens cannot be revoked here. Keep their admission lease until
        # expiry, even after the client reports closing its WebSocket.
        return True

    async def close(self):
        await asyncio.gather(*(self.release(k, v['owner']) for k, v in list(self.leases.items())))
