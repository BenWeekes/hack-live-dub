import unittest
from types import SimpleNamespace
from unittest.mock import patch
from live_dub.channel import select_channel

class ChannelChecks(unittest.TestCase):
    def setUp(self):self.args=SimpleNamespace(app_id='a'*32,certificate='b'*32)
    def test_camera_and_output_ids_can_be_in_separate_channels(self):
        with patch('live_dub.channel.rtc_token',side_effect=lambda *args,**kwargs:'signed-for-'+args[3]):
            s=select_channel({},self.args,'camera')
        self.assertTrue(s.channel.startswith('live-dub-input-'))
        self.assertEqual(s.browser_uid,s.source_uid);self.assertNotEqual(s.observer_uid,s.source_uid)
        self.assertEqual(s.observer_token,'signed-for-1003')
    def test_external_app_tokens_and_account_uids(self):
        raw=dict(app_id='c'*32,channel='existing',source_uid='presenter',browser_uid='viewer',observer_uid='translator',uid_type='string',browser_token='private-browser',observer_token='private-observer')
        with patch('live_dub.channel.rtc_token') as token:s=select_channel({'input':raw},self.args,'channel')
        token.assert_not_called();self.assertTrue(s.string_uids);self.assertNotIn('private-browser',repr(s))
    def test_invalid_channel_and_conflicting_uids(self):
        cases=[[],{'channel':''},{'channel':'x','source_uid':'0'},{'channel':'x','source_uid':'1003'},{'channel':'x','source_uid':'1004'},{'channel':'x','source_uid':'4294967296'},{'channel':'x','uid_type':'bad'},{'channel':'x','source_uid':[]},{'channel':'x','app_id':'bad'},{'channel':'x','browser_token':False}]
        for raw in cases:
            with self.subTest(raw=raw),self.assertRaises(ValueError):select_channel({'input':raw},self.args,'channel')
    def test_no_certificate_project_does_not_need_a_token(self):
        self.args.certificate='';s=select_channel({'input':{'channel':'demo'}},self.args,'channel')
        self.assertEqual(s.browser_token,'');self.assertEqual(s.observer_token,'')
