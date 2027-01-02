import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from aiohttp.test_utils import TestClient,TestServer
from live_dub.live_server import create_app
from live_dub.live_session import LiveSession
from live_dub.palabra_translate import SWITCH_TARGETS

class HttpChecks(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory();self.sessions=[];test=self
        class Session:
            def __init__(self,args,provider,language,source,incoming):
                self.args=args;self.id='test';self.closed=False;self.finished=False;self.incoming=incoming;self.input_muted=False;self.capture_echo_cancellation=None;test.sessions.append(self)
            async def start(self):return {'id':self.id}
            async def close(self):self.closed=True;self.finished=True
            def report(self):return {'id':self.id,'closed':self.closed}
            async def clear_scene(self):
                self.scene_cleared=True;return {'cleared':True}
            def set_video_recovery(self,mode):self.recovery_mode=mode;return {'mode':mode}
            async def set_appearance(self,data):
                from live_dub.appearance_settings import parse_options
                self.appearance_options=parse_options(data,self.args.appearance_options)
                return {'options':self.appearance_options.report(),'state':{}}
            def set_input_state(self,m,e):self.input_muted=m;self.capture_echo_cancellation=e
            def request_language(self,language):
                if language not in SWITCH_TARGETS:raise ValueError('This session cannot switch to that language')
                self.wanted=language;return {'active':'it','pending':language if language!='it' else None}
        args=SimpleNamespace(work=Path(self.temp.name),app_id='a'*32,certificate='',public_origin='http://localhost',access_token='test-access')
        self.patches=[patch('live_dub.live_server.LiveSession',Session),patch('live_dub.live_server.snapshot',return_value={}),patch('live_dub.live_server.busy_reason',return_value=None)]
        for p in self.patches:p.start()
        self.args=args
        self.client=TestClient(TestServer(create_app(args)));await self.client.start_server()
        self.headers={'Origin':'http://localhost','Authorization':'Bearer test-access'}
    async def asyncTearDown(self):
        await self.client.close()
        for p in self.patches:p.stop()
        self.temp.cleanup()
    async def test_reference_source_admission_and_explicit_start(self):
        from unittest.mock import AsyncMock
        preview=Path(self.temp.name)/'preview.mp4';preview.write_bytes(b'0123456789')
        clip=SimpleNamespace(duration=20,lead_seconds=3,preview=preview)
        with patch('live_dub.reference_source.ReferenceClip',return_value=clip):
            config=await self.client.get('/api/config',headers=self.headers)
            self.assertTrue((await config.json())['reference_available'])
            self.assertEqual((await self.client.get('/reference-source.mp4')).status,401)
            response=await self.client.get('/reference-source.mp4',headers=dict(self.headers,Range='bytes=0-3'))
            self.assertEqual(response.status,206);self.assertEqual(await response.read(),b'0123')
            self.assertFalse(self.sessions)
            result=await self.client.post('/api/start',headers=self.headers,json={'source':'reference','reference_loop':False,'provider':'palabra','language':'fr','input':{'channel':'must-be-ignored'}})
            self.assertEqual(result.status,200)
            session=self.sessions[-1]
            self.assertTrue(session.incoming.channel.startswith('live-dub-reference-'))
            self.assertEqual(session.incoming.browser_uid,'1104')
            self.assertEqual(session.source_window,(3000,20000))
            self.assertEqual(session.args.palabra_source_delay_ms,8000)
            self.assertEqual(session.args.render_headroom_ms,2000)
            self.assertFalse(hasattr(self.args,'palabra_source_delay_ms'),'Reference defaults must not mutate other modes')
            with patch.object(session.reference_source,'start',new=AsyncMock(return_value={'lead_seconds':10})) as play:
                self.assertEqual((await self.client.post('/api/session/test/reference',headers={'Authorization':'Bearer test-access'},json={})).status,403)
                self.assertEqual((await self.client.post('/api/session/test/reference',headers=self.headers,json={})).status,200)
                play.assert_awaited_once()

    async def test_pinned_browser_only_serves_allowlisted_prepared_files(self):
        self.args.work=Path(self.temp.name)/'sessions'
        target=self.args.work.parent/'browser-baselines'/'9aae0fa'
        target.mkdir(parents=True,exist_ok=True)
        path=target/'browser-test.html';path.write_text('baseline marker')
        try:
            self.assertEqual((await self.client.get('/browser-baseline/9aae0fa/')).status,401)
            response=await self.client.get('/browser-baseline/9aae0fa/',headers=self.headers)
            self.assertEqual(await response.text(),'baseline marker')
            for suffix in ('../.env','model.ort','manifest.json'):
                self.assertEqual((await self.client.get('/browser-baseline/9aae0fa/'+suffix,headers=self.headers)).status,404)
            self.assertEqual((await self.client.get('/browser-baseline/arbitrary/',headers=self.headers)).status,404)
            self.assertFalse(self.sessions)
        finally:path.unlink();target.rmdir();target.parent.rmdir()

    async def test_reference_loop_and_appearance_are_explicit_and_bounded(self):
        preview=Path(self.temp.name)/'preview.mp4';preview.write_bytes(b'preview')
        clip=SimpleNamespace(duration=20,lead_seconds=3,preview=preview)
        with patch('live_dub.reference_source.ReferenceClip',return_value=clip):
            for invalid in ({'appearance_mode':'invented'},{'reference_loop':'yes'}):
                response=await self.client.post('/api/start',headers=self.headers,json={'source':'reference','provider':'palabra','language':'fr',**invalid})
                self.assertEqual(response.status,400)
            self.assertFalse(self.sessions)
            response=await self.client.post('/api/start',headers=self.headers,json={'source':'reference','provider':'palabra','language':'fr','appearance_mode':'progressive_skin'})
            self.assertEqual(response.status,200)
            s=self.sessions[-1]
            self.assertIsNone(s.source_window)
            self.assertTrue(s.reference_loop);self.assertTrue(s.args.progressive_appearance)
            self.assertFalse(getattr(self.args,'progressive_appearance',False))
            s.work=Path(self.temp.name)/'history-session'
            directory=s.work/'appearance-history';directory.mkdir(parents=True)
            (directory/'0.jpg').write_bytes(b'jpeg')
            s.appearance_history=SimpleNamespace(entries=[{'index':0}])
            self.assertEqual((await self.client.get('/api/session/test/appearance/0.jpg')).status,401)
            image=await self.client.get('/api/session/test/appearance/0.jpg',headers=self.headers)
            self.assertEqual(await image.read(),b'jpeg')
            self.assertEqual(image.headers['Cache-Control'],'private, no-store')
            self.assertEqual((await self.client.get('/api/session/test/appearance/1.jpg',headers=self.headers)).status,404)
            s.appearance_history.generation=1
            self.assertEqual((await self.client.get('/api/session/test/appearance/0.jpg',headers=self.headers)).status,404)
            self.assertEqual((await self.client.get('/api/session/test/appearance/0.jpg?generation=0',headers=self.headers)).status,404)


    async def test_live_appearance_controls_auth_validation_and_no_global_mutation(self):
        response=await self.client.post('/api/start',headers=self.headers,json={'source':'camera','provider':'palabra','language':'fr','appearance_mode':'auto'})
        self.assertEqual(response.status,200);s=self.sessions[-1]
        self.assertEqual(s.args.appearance_options.mode,'auto')
        self.assertFalse(hasattr(self.args,'appearance_options'))
        endpoint='/api/session/test/appearance'
        self.assertEqual((await self.client.post(endpoint,json={'colour':True})).status,401)
        self.assertEqual((await self.client.post(endpoint,headers={'Authorization':'Bearer test-access'},json={'colour':True})).status,403)
        for invalid in ([],{'mode':'invented'},{'contrast':float('nan')},{'opening_gain':4},{'frozen':1},{'path':'/tmp/private'}):
            self.assertEqual((await self.client.post(endpoint,headers=self.headers,json=invalid)).status,400)
        response=await self.client.post(endpoint,headers=self.headers,json={'mode':'blend','frozen':True,'opening_gain':.8})
        self.assertEqual(response.status,200);settings=(await response.json())['options']
        self.assertTrue(settings['frozen']);self.assertEqual(settings['opening_gain'],.8)
        await self.client.post('/api/session/test/stop',headers=self.headers,json={})
        self.assertEqual((await self.client.post(endpoint,headers=self.headers,json={})).status,409)

    async def test_pitch_and_reviewed_demo_do_not_start_media(self):
        pitch=await self.client.get('/pitch.html')
        self.assertEqual(pitch.status,200)
        self.assertIn('13LiveDub',await pitch.text())
        demo=await self.client.get('/yi-demo.mp4',headers={'Range':'bytes=0-31'})
        self.assertEqual(demo.status,206)
        self.assertEqual(demo.content_type,'video/mp4')
        self.assertEqual((await self.client.get('/../.env')).status,404)
        self.assertFalse(self.sessions)

    async def test_browser_token_auth_origin_and_payload(self):
        data={'provider':'gemini','language':'fr'}
        self.assertEqual((await self.client.post('/api/browser-token',json=data)).status,401)
        self.assertEqual((await self.client.post('/api/browser-token',json=data,headers={'Authorization':'Bearer test-access'})).status,403)
        for invalid in ([],{'provider':[],'language':'fr'},{**data,'api_key':'must-not-be-accepted'}):
            self.assertEqual((await self.client.post('/api/browser-token',json=invalid,headers=self.headers)).status,400)
        from unittest.mock import AsyncMock
        with patch('live_dub.live_server.BrowserTokens.mint',new=AsyncMock(return_value={'token':'single-use'})) as mint:
            response=await self.client.post('/api/browser-token',json=data,headers=self.headers)
            self.assertEqual(response.status,200)
            self.assertEqual(response.headers['Cache-Control'],'no-store')
            self.assertEqual(await response.json(),{'token':'single-use'})
            mint.assert_awaited_once_with('gemini','fr','operator')
        self.assertFalse(self.sessions)

    async def test_browser_pipeline_page_and_public_landmark_task(self):
        for name in ('browser-test.html','browser-test.js','browser-tracker.js',
                     'browser-audio.js','browser-model.js','browser-appearance.js','browser-mouth.js'):
            self.assertEqual((await self.client.get('/'+name)).status,200)
        task=Path(self.temp.name)/'public.task'
        task.write_bytes(b'public-landmark-task')
        self.args.landmarks=task
        self.assertEqual((await self.client.get('/browser-assets/face_landmarker.task')).status,401)
        response=await self.client.get('/browser-assets/face_landmarker.task',headers=self.headers)
        self.assertEqual(response.status,200)
        self.assertEqual(await response.read(),b'public-landmark-task')
        self.assertEqual((await self.client.get('/browser-assets/model.ort',headers=self.headers)).status,404)
        self.assertEqual((await self.client.get('/browser-assets/.env',headers=self.headers)).status,404)
        self.assertFalse(self.sessions)

    async def test_browser_mouth_asset_allowlist_and_authentication(self):
        self.args.work=Path(self.temp.name)/'sessions'
        directory=Path(self.temp.name)/'browser-mouth';directory.mkdir()
        (directory/'rig.json').write_text('{"schema":1}')
        (directory/'reference.mp4').write_bytes(b'0123456789')
        self.assertEqual((await self.client.get('/browser-mouth/rig.json')).status,401)
        response=await self.client.get('/browser-mouth/rig.json',headers=self.headers)
        self.assertEqual(response.status,200)
        response=await self.client.get('/browser-mouth/reference.mp4',headers=dict(self.headers,Range='bytes=0-3'))
        self.assertEqual(response.status,206);self.assertEqual(await response.read(),b'0123')
        self.assertEqual((await self.client.get('/browser-mouth/model.ort',headers=self.headers)).status,404)
        self.assertEqual((await self.client.get('/browser-mouth/.env',headers=self.headers)).status,404)
        (directory/'rig.json').unlink();(directory/'rig.json').symlink_to(Path(self.temp.name)/'private.json')
        (Path(self.temp.name)/'private.json').write_text('private')
        self.assertEqual((await self.client.get('/browser-mouth/rig.json',headers=self.headers)).status,404)
        self.assertFalse(self.sessions)

    async def test_delta2_configuration_limits_targets_before_start(self):
        self.args.palabra_model='delta2'
        config=await (await self.client.get('/api/config',headers=self.headers)).json()
        self.assertEqual(config['provider_languages']['palabra'],['fr','es','de'])
        self.assertIn('ja',config['provider_languages']['gemini'])
        response=await self.client.post('/api/start',json={'provider':'palabra','language':'ja'},headers=self.headers)
        self.assertEqual(response.status,400)
        self.assertFalse(self.sessions)

    async def test_review_media_stays_authenticated_and_cannot_escape_root(self):
        directory=self.args.work.parent/'reviews'/'test-review'
        directory.mkdir(parents=True,exist_ok=True)
        (directory/'index.html').write_text('<h1>Review</h1>')
        (directory/'clip.mp4').write_bytes(b'0123456789')
        (directory/'cover.png').write_bytes(b'\x89PNG\r\n\x1a\n')
        try:
            self.assertEqual((await self.client.get('/review/test-review/')).status,401)
            response=await self.client.get('/review/test-review/',headers=self.headers)
            self.assertEqual(response.status,200)
            self.assertIn('Review',await response.text())
            policy=response.headers['Content-Security-Policy']
            self.assertIn("default-src 'none'",policy)
            self.assertIn("connect-src 'self'",policy)
            response=await self.client.get('/review/test-review/clip.mp4',headers=dict(self.headers,Range='bytes=0-3'))
            self.assertEqual(response.status,206);self.assertEqual(await response.read(),b'0123')
            alias='/browser-baseline/9aae0fa/review/test-review/clip.mp4'
            self.assertEqual((await self.client.get(alias)).status,401)
            response=await self.client.get(alias,headers=dict(self.headers,Range='bytes=0-3'))
            self.assertEqual(response.status,206);self.assertEqual(await response.read(),b'0123')
            self.assertEqual((await self.client.get('/browser-baseline/unknown/review/test-review/clip.mp4',headers=self.headers)).status,404)
            self.assertEqual((await self.client.get('/review/test-review/cover.png')).status,401)
            response=await self.client.get('/review/test-review/cover.png',headers=self.headers)
            self.assertEqual(response.status,200);self.assertEqual(response.content_type,'image/png')
            self.assertEqual(await response.read(),b'\x89PNG\r\n\x1a\n')
            self.assertFalse(self.sessions)
            self.assertEqual((await self.client.get('/review/test-review/.env',headers=self.headers)).status,404)
            (directory/'escape.png').symlink_to(self.args.work.parent/'private.mp4')
            (directory/'escape.mp4').symlink_to(self.args.work.parent/'private.mp4')
            (self.args.work.parent/'private.mp4').write_bytes(b'private')
            self.assertEqual((await self.client.get('/review/test-review/escape.mp4',headers=self.headers)).status,404)
            self.assertEqual((await self.client.get('/review/test-review/escape.png',headers=self.headers)).status,404)
        finally:
            import shutil
            shutil.rmtree(directory)
            (self.args.work.parent/'private.mp4').unlink(missing_ok=True)

    async def test_site_login_headers_are_explicitly_trusted(self):
        self.assertEqual((await self.client.get('/api/config',headers={'X-Live-Dub-User':'tester'})).status,401)
        self.args.trust_proxy_auth=True
        r=await self.client.get('/api/config',headers={'X-Live-Dub-User':'tester','Authorization':'Basic site-login'})
        self.assertEqual(r.status,200);self.assertEqual((await r.json())['login_mode'],'site')
        self.assertEqual((await self.client.get('/api/config',headers={'Authorization':'Basic site-login'})).status,401)

    async def test_app_token_does_not_overwrite_basic_login(self):
        r=await self.client.get('/api/config',headers={'Authorization':'Basic site-login','X-Live-Dub-Token':'test-access'})
        self.assertEqual(r.status,200)

    async def test_pressure_rejects_media_but_keeps_page_available(self):
        with patch('live_dub.live_server.busy_reason',return_value='Host disk I/O pressure is high'):
            r=await self.client.post('/api/start',json={'provider':'palabra','language':'fr'},headers=self.headers)
        self.assertEqual(r.status,503);self.assertFalse(self.sessions)
        self.assertEqual((await self.client.get('/')).status,200)

    async def test_public_origin_requires_access_token(self):
        args=SimpleNamespace(public_origin='https://demo.example',access_token='')
        with self.assertRaisesRegex(ValueError,'requires LIVE_DUB_ACCESS_TOKEN'):create_app(args)

    async def test_auth_origin_validation_and_one_session(self):
        body={'provider':'gemini','language':'fr','source':'channel','input':{'channel':'demo','source_uid':'12345'}}
        self.assertEqual((await self.client.post('/api/start',json=body)).status,401)
        self.assertEqual((await self.client.post('/api/start',json=body,headers={'Authorization':'Bearer test-access'})).status,403)
        self.assertEqual((await self.client.post('/api/start',json=body,headers=self.headers)).status,200)
        self.assertEqual(self.sessions[0].incoming.source_uid,'12345')
        self.assertEqual((await self.client.get('/api/session/test')).status,401)
        self.assertEqual((await self.client.post('/api/start',json=body,headers=self.headers)).status,409)
    async def test_no_native_start_for_invalid_settings(self):
        for body in [[],{'provider':'bad','language':'fr'}, {'provider':'gemini','language':'fr','source':'channel','input':{'channel':'demo','source_uid':'1003'}}]:
            self.assertEqual((await self.client.post('/api/start',json=body,headers=self.headers)).status,400)
        self.assertFalse(self.sessions)

    async def test_visual_recovery_requires_valid_settings_auth_origin_and_open_session(self):
        body={'provider':'palabra','language':'fr','video_recovery':'cover'}
        self.assertEqual((await self.client.post('/api/start',json=body,headers=self.headers)).status,400)
        self.assertFalse(self.sessions)
        body['video_recovery']='hold_overlay'
        self.assertEqual((await self.client.post('/api/start',json=body,headers=self.headers)).status,200)
        self.assertEqual(self.sessions[0].recovery_mode,'hold_overlay')
        path='/api/session/test/recovery'
        self.assertEqual((await self.client.post(path,json={'mode':'freeze_frame'})).status,401)
        self.assertEqual((await self.client.post(path,json={'mode':'freeze_frame'},headers={'Authorization':'Bearer test-access'})).status,403)
        for value in [[],{}, {'mode':'cover'}, {'mode':None},{'mode':'original','extra':1}]:
            self.assertEqual((await self.client.post(path,json=value,headers=self.headers)).status,400)
        response=await self.client.post(path,json={'mode':'freeze_frame'},headers=self.headers)
        self.assertEqual(await response.json(),{'mode':'freeze_frame'})
        await self.client.post('/api/session/test/stop',json={},headers=self.headers)
        self.assertEqual((await self.client.post(path,json={'mode':'original'},headers=self.headers)).status,409)
    async def test_input_gate_types_identity_and_closed(self):
        await self.client.post('/api/start',json={'provider':'palabra','language':'fr'},headers=self.headers)
        path='/api/session/test/input'
        for bad in [[],{}, {'muted':'false'},{'muted':1},{'muted':True,'echo_cancellation':'yes'}]:
            self.assertEqual((await self.client.post(path,json=bad,headers=self.headers)).status,400)
        r=await self.client.post(path,json={'muted':True,'echo_cancellation':True},headers=self.headers)
        self.assertTrue((await r.json())['input_muted'])
        self.assertEqual((await self.client.post('/api/session/wrong/input',json={'muted':True},headers=self.headers)).status,404)
        await self.client.post('/api/session/test/stop',json={},headers=self.headers)
        self.assertEqual((await self.client.post(path,json={'muted':False},headers=self.headers)).status,409)
    async def test_scene_clear_requires_login_origin_and_an_open_session(self):
        await self.client.post('/api/start',json={'provider':'palabra','language':'fr'},headers=self.headers)
        path='/api/session/test/scene'
        self.assertEqual((await self.client.post(path,json={})).status,401)
        self.assertEqual((await self.client.post(path,json={},headers={'Authorization':'Bearer test-access'})).status,403)
        self.assertFalse(hasattr(self.sessions[0],'scene_cleared'))
        r=await self.client.post(path,json={},headers=self.headers)
        self.assertEqual(r.status,200);self.assertEqual(await r.json(),{'cleared':True})
        self.assertTrue(self.sessions[0].scene_cleared)
        self.assertEqual((await self.client.post('/api/session/wrong/scene',json={},headers=self.headers)).status,404)
        await self.client.post('/api/session/test/stop',json={},headers=self.headers)
        self.assertEqual((await self.client.post(path,json={},headers=self.headers)).status,409)

    async def test_language_switch_requires_origin_a_target_and_an_open_session(self):
        await self.client.post('/api/start',json={'provider':'palabra','language':'it'},headers=self.headers)
        path='/api/session/test/language'
        self.assertEqual((await self.client.post(path,json={'language':'fr'})).status,401)
        self.assertEqual((await self.client.post(path,json={'language':'fr'},headers={'Authorization':'Bearer test-access'})).status,403)
        for bad in [[],{},{'language':1},{'language':'ko'}]:
            self.assertEqual((await self.client.post(path,json=bad,headers=self.headers)).status,400)
        self.assertFalse(hasattr(self.sessions[0],'wanted'))
        r=await self.client.post(path,json={'language':'fr'},headers=self.headers)
        self.assertEqual(r.status,200);self.assertEqual(await r.json(),{'active':'it','pending':'fr'})
        self.assertEqual(self.sessions[0].wanted,'fr')
        self.assertEqual((await self.client.post('/api/session/wrong/language',json={'language':'fr'},headers=self.headers)).status,404)
        await self.client.post('/api/session/test/stop',json={},headers=self.headers)
        self.assertEqual((await self.client.post(path,json={'language':'it'},headers=self.headers)).status,409)

    async def test_language_route_refuses_targets_the_session_cannot_switch_to(self):
        test=self
        class Session(LiveSession):
            """The real switching rules, without media, provider or renderer."""
            def __init__(self,*args):
                super().__init__(*args);self.translator=SimpleNamespace(phrase_open=lambda:False)
                test.sessions.append(self)
            async def start(self):return {'id':self.id,'language_switch':self.language_state()}
        async def attempt(provider,language,target):
            r=await self.client.post('/api/start',json={'provider':provider,'language':language},headers=self.headers)
            self.assertEqual(r.status,200);started=await r.json()
            r=await self.client.post(f"/api/session/{started['id']}/language",json={'language':target},headers=self.headers)
            result=(r.status,(await r.json())['pending'] if r.status==200 else await r.text())
            await self.client.post(f"/api/session/{started['id']}/stop",json={},headers=self.headers)
            return started['language_switch']['switchable'],result
        with patch('live_dub.live_server.LiveSession',Session):
            self.assertEqual(await attempt('palabra','ja','de'),(list(SWITCH_TARGETS),(200,'de')))
            self.assertEqual(await attempt('palabra','ja','ko'),(list(SWITCH_TARGETS),(400,'This session cannot switch to that language')))
            self.assertEqual((await attempt('gemini','es','fr'))[1][0],400)
            # A listed target outside the validated set stays fixed for its session.
            with patch('live_dub.live_session.SWITCH_TARGETS',('it','fr')):
                self.assertEqual(await attempt('palabra','es','fr'),([],(400,'This session cannot switch to that language')))

    async def test_finite_source_window_is_validated_before_start(self):
        body={'provider':'palabra','language':'fr','source':'camera','source_window':{'lead_ms':0,'duration_ms':1000}}
        response=await self.client.post('/api/start',json=body,headers=self.headers)
        self.assertEqual(response.status,400);self.assertFalse(self.sessions)
        body.update(source='channel',input={'channel':'source','source_uid':'1101','browser_uid':'1104','observer_uid':'1103'})
        response=await self.client.post('/api/start',json=body,headers=self.headers)
        self.assertEqual(response.status,200)
        self.assertEqual(self.sessions[0].source_window,(0,1000))
