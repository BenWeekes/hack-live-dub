"""Temporary-token boundaries; fake upstreams never require credentials or billing."""
import unittest
from unittest.mock import AsyncMock, patch
from live_dub.browser_tokens import BrowserTokens, BrokerRefused


class BrowserTokenChecks(unittest.IsolatedAsyncioTestCase):
    async def test_gemini_model_target_and_short_single_use_are_locked(self):
        broker = BrowserTokens()
        broker.exchange = AsyncMock(return_value={'name': 'auth_tokens/temporary'})
        with patch('live_dub.browser_tokens.load_key', return_value='master-secret'):
            result = await broker.mint('gemini', 'fr', 'alice')
        provider, headers, body = broker.exchange.call_args.args
        self.assertEqual(headers, {'x-goog-api-key': 'master-secret'})
        self.assertEqual(body['uses'], 1)
        setup = body['bidiGenerateContentSetup']
        self.assertEqual(setup['model'], 'models/gemini-4-live-translate')
        self.assertEqual(setup['generationConfig']['translationConfig']['targetLanguageCode'], 'fr')
        self.assertEqual(result['authParameter'], 'access_token')
        self.assertNotIn('master-secret', str(result))
        self.assertNotIn('temporary', str(broker.leases))
        self.assertFalse(await broker.release(result['id'], 'bob'))
        self.assertTrue(await broker.release(result['id'], 'alice'))
        self.assertIn(result['id'], broker.leases, 'Gemini admission must survive a claimed close')

    async def test_palabra_limits_and_no_master_key_returned(self):
        broker = BrowserTokens()
        broker.exchange = AsyncMock(return_value={'data': {'id': 'ses_test', 'token': 'temporary'}})
        with patch('live_dub.browser_tokens.credentials', return_value={'PALABRA_API_KEY': 'master-secret'}):
            result = await broker.mint('palabra', 'es', 'alice')
        _, _, body = broker.exchange.call_args.args
        self.assertEqual(body, dict(intent='s2s', connection_type='ws', expires_in_seconds=60,
                                    max_session_duration_seconds=180, single_use=True))
        self.assertEqual(result['setup']['data']['pipeline']['translations'][0]['translation_model'], 'delta2')
        self.assertNotIn('master-secret', str(result))

    async def test_invalid_input_rate_limit_and_error_redaction(self):
        broker = BrowserTokens()
        for provider, lang in [('invalid', 'fr'), ('palabra', 'tr')]:
            with self.assertRaises(BrokerRefused):
                await broker.mint(provider, lang, 'alice')
        broker.exchange = AsyncMock(side_effect=RuntimeError('https://provider?key=master-secret'))
        with patch('live_dub.browser_tokens.load_key', return_value='master-secret'):
            for _ in range(3):
                with self.assertRaises(BrokerRefused) as error:
                    await broker.mint('gemini', 'de', 'alice')
                self.assertNotIn('master-secret', str(error.exception))
            with self.assertRaises(BrokerRefused) as error:
                await broker.mint('gemini', 'de', 'alice')
            self.assertEqual(error.exception.status, 429)
        self.assertFalse(broker.pending)

    async def test_concurrent_mint_is_refused(self):
        broker = BrowserTokens()
        broker.pending = True
        with self.assertRaises(BrokerRefused) as error:
            await broker.mint('gemini', 'fr', 'alice')
        self.assertEqual(error.exception.status, 429)
