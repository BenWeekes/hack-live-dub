"""Single-session live dubbing review service, behind the existing HTTPS nginx host."""
import argparse
import os
import hmac
import logging
import re
import time
import secrets
import copy
import gc
from urllib.parse import urlsplit
import asyncio
from contextlib import suppress
from pathlib import Path

from aiohttp import web
from .live_guard import busy_reason, snapshot, watchdog
from .live_session import LiveSession
from .live_translate import LANGUAGES
from .palabra_translate import DELTA2_TARGETS
from .channel import select_channel
from .video_recovery import MODES,validate_mode
from .browser_tokens import BrowserTokens, BrokerRefused

WEB=Path(__file__).with_name('web')


def create_app(args):
    if urlsplit(args.public_origin).hostname not in ('localhost','127.0.0.1','::1') and not (getattr(args,'access_token','') or getattr(args,'trust_proxy_auth',False)):
        raise ValueError('A non-local deployment requires LIVE_DUB_ACCESS_TOKEN')
    app=web.Application(client_max_size=16384)
    state={'session':None,'starting':False}
    browser_tokens=BrowserTokens(getattr(args,'env',None))

    def proxy_authenticated(request):
        return bool(getattr(args,'trust_proxy_auth',False) and request.remote in ('127.0.0.1','::1')
                    and request.headers.get('X-Live-Dub-User'))

    def authorize(request):
        if proxy_authenticated(request):return
        token=request.headers.get('X-Live-Dub-Token')
        if token is None:
            value=request.headers.get('Authorization','')
            token=value[7:] if value.startswith('Bearer ') else ''
        required=getattr(args,'access_token','')
        if required and not hmac.compare_digest(token.encode(),required.encode()):
            raise web.HTTPUnauthorized(text='Site login or access token required')
        if getattr(args,'trust_proxy_auth',False) and not required:
            raise web.HTTPUnauthorized(text='Site login required')

    def origin(request):
        authorize(request)
        if request.headers.get('Origin')!=args.public_origin:raise web.HTTPForbidden(text='Origin refused')

    def browser_owner(request):
        return request.headers['X-Live-Dub-User'] if proxy_authenticated(request) else 'operator'

    async def browser_token(request):
        origin(request)
        try:data=await request.json()
        except ValueError:raise web.HTTPBadRequest(text='Expected provider and language') from None
        if not isinstance(data,dict) or set(data)!={'provider','language'} or not all(isinstance(v,str) for v in data.values()):
            raise web.HTTPBadRequest(text='Expected provider and language')
        try:result=await browser_tokens.mint(data['provider'],data['language'],browser_owner(request))
        except BrokerRefused as error:return web.json_response({'error':str(error)},status=error.status,headers={'Cache-Control':'no-store'})
        return web.json_response(result,headers={'Cache-Control':'no-store','Pragma':'no-cache'})

    async def browser_token_stop(request):
        origin(request)
        released=await browser_tokens.release(request.match_info['id'],browser_owner(request))
        return web.json_response({'released':released},headers={'Cache-Control':'no-store'})

    def reference_clip():
        from .reference_source import ReferenceClip
        return ReferenceClip(args.work.parent/'ben2-fixture')

    async def start(request):
        origin(request)
        try:data=await request.json()
        except ValueError:raise web.HTTPBadRequest(text='Invalid settings JSON')
        if not isinstance(data,dict):raise web.HTTPBadRequest(text='Expected settings object')
        provider=data.get('provider');language=data.get('language');source_kind=data.get('source','camera')
        # Reserve after the last request-body await, before any startup await.
        if state['starting'] or (state['session'] and not state['session'].finished):
            raise web.HTTPConflict(text='One live session is already running')
        if not isinstance(provider,str) or not isinstance(language,str) or provider not in ('gemini','palabra') or language not in LANGUAGES:
            raise web.HTTPBadRequest(text='Unsupported provider or language')
        if not isinstance(source_kind,str) or source_kind not in ('camera','channel','reference'):
            raise web.HTTPBadRequest(text='Unsupported source')
        if provider=='palabra' and getattr(args,'palabra_model','standard')=='delta2' and language not in DELTA2_TARGETS:
            raise web.HTTPBadRequest(text='Delta2 supports French, Spanish and German in this deployment')
        from .source_slots import validate_source_window
        from .appearance_settings import options_for,parse_options
        try:
            appearance_mode=data.get('appearance_mode','baseline')
            appearance_options=parse_options(data.get('appearance',{}),options_for(appearance_mode))
            recovery=validate_mode(data.get('video_recovery','original'))
            source_window=validate_source_window(data.get('source_window'),'channel' if source_kind=='reference' else source_kind)
            if source_kind=='reference':
                clip=reference_clip()
                incoming=select_channel({'input':{'channel':'live-dub-reference-'+secrets.token_hex(6),'source_uid':'1101','browser_uid':'1104','observer_uid':'1103'}},args,'channel')
                reference_loop=data.get('reference_loop',True)
                if not isinstance(reference_loop,bool):raise ValueError('Reference loop must be boolean')
                source_window=None if reference_loop else (clip.lead_seconds*1000,round(clip.duration*1000))
            else:incoming=select_channel(data,args,source_kind)
        except ValueError as error:raise web.HTTPBadRequest(text=str(error)) from None
        try:host=snapshot()
        except (OSError,ValueError,KeyError):raise web.HTTPServiceUnavailable(text='Host pressure monitor unavailable') from None
        reason=busy_reason(host,admission=True)
        if reason:raise web.HTTPServiceUnavailable(text=reason)
        state['starting']=True;s=None
        try:
            if state['session'] is not None:
                # Drop the closed task/session cycles before loading another
                # renderer/model under the shared memory high-water limit.
                state['session']=None
                def reclaim_closed_session():
                    gc.collect()
                    import ctypes
                    try:ctypes.CDLL(None).malloc_trim(0)
                    except (AttributeError,OSError):pass
                await asyncio.to_thread(reclaim_closed_session)
            session_args=copy.copy(args)
            session_args.appearance_options=appearance_options
            session_args.appearance_mode=appearance_mode
            session_args.progressive_appearance=appearance_options.skin
            if source_kind=='reference':
                session_args.render_headroom_ms=2000
                session_args.palabra_source_delay_ms=8000
                session_args.gemini_source_delay_ms=8000
            s=LiveSession(session_args,provider,language,source_kind,incoming);s.source_window=source_window;state['session']=s
            if source_kind=='reference':
                from .reference_source import ReferencePublisher
                s.reference_loop=reference_loop
                s.reference_source=ReferencePublisher(s,clip)
            s.set_video_recovery(recovery)
            startup=asyncio.create_task(s.start())
            result=await asyncio.wait_for(startup,65)
            return web.json_response(result)
        except BaseException as error:
            if s:await s.close()
            if isinstance(error,asyncio.CancelledError) and asyncio.current_task().cancelling():raise
            code=getattr(error,'code',None)
            logging.getLogger(__name__).warning('Session startup failed (%s, code=%s)',type(error).__name__,code if isinstance(code,int) else None)
            if type(error) is ValueError and str(error) in ('External A2C model is not configured','Face landmark model is not configured'):
                raise web.HTTPServiceUnavailable(text=str(error)) from None
            # Provider exception strings may contain URLs/tokens.
            raise web.HTTPServiceUnavailable(text='Session startup failed ('+type(error).__name__+')') from None
        finally:state['starting']=False

    def session(request):
        s=state['session']
        if s is None or request.match_info['id']!=s.id:raise web.HTTPNotFound()
        return s

    async def play_reference(request):
        origin(request);s=session(request)
        if s.closed or not getattr(s,'reference_source',None):raise web.HTTPBadRequest(text='No active reference source')
        try:
            data=await request.json()
            if not isinstance(data,dict) or set(data)-{'preview_position_ms'}:raise ValueError('Expected preview position only')
            position=data.get('preview_position_ms')
            if position is not None and (isinstance(position,bool) or not isinstance(position,(int,float)) or not 0<=position<=40000):raise ValueError('Invalid preview position')
            return web.json_response(await s.reference_source.start(position))
        except ValueError as error:raise web.HTTPBadRequest(text=str(error)) from None
        except asyncio.CancelledError:
            await s.close();raise
        except Exception:
            await s.close()
            raise web.HTTPServiceUnavailable(text='Reference source startup failed') from None

    async def bind_source_window(request):
        origin(request);s=session(request)
        try:
            data=await request.json()
            if not isinstance(data,dict) or set(data)!={'start_epoch_ms'}:raise ValueError('Expected source epoch')
            result=s.bind_source_window(data['start_epoch_ms'])
        except ValueError as error:raise web.HTTPBadRequest(text=str(error)) from None
        return web.json_response(result)

    async def status(request):
        authorize(request);s=session(request);s.last_poll=time.monotonic();s.viewer_seen=True;return web.json_response(s.report())

    async def config(request):
        authorize(request)
        try:reference_available=reference_clip().preview.is_file()
        except ValueError:reference_available=False
        return web.json_response(dict(reference_available=reference_available,video_recovery_modes=list(MODES),app_id=args.app_id,providers=['gemini','palabra'],languages=LANGUAGES,provider_languages={'palabra':list(DELTA2_TARGETS) if getattr(args,'palabra_model','standard')=='delta2' else list(LANGUAGES),'gemini':list(LANGUAGES)},palabra_model=getattr(args,'palabra_model','standard'),login_mode='site' if proxy_authenticated(request) else 'code'))
    async def stop(request):
        origin(request);s=session(request);await s.close();return web.json_response(s.report())

    async def input_state(request):
        origin(request);s=session(request)
        if s.closed:raise web.HTTPConflict(text='Session is closed')
        try:data=await request.json()
        except ValueError:raise web.HTTPBadRequest(text='Invalid input settings')
        if not isinstance(data,dict) or type(data.get('muted')) is not bool:
            raise web.HTTPBadRequest(text='A boolean muted setting is required')
        echo=data.get('echo_cancellation')
        if echo is not None and type(echo) is not bool:
            raise web.HTTPBadRequest(text='Invalid echo cancellation setting')
        if s.closed:raise web.HTTPConflict(text='Session is closed')
        s.set_input_state(data['muted'],echo)
        return web.json_response(dict(input_muted=s.input_muted,capture_echo_cancellation=s.capture_echo_cancellation))

    async def language(request):
        origin(request);s=session(request)
        if s.closed:raise web.HTTPConflict(text='Session is closed')
        try:data=await request.json()
        except ValueError:raise web.HTTPBadRequest(text='Invalid language settings')
        if not isinstance(data,dict) or not isinstance(data.get('language'),str):
            raise web.HTTPBadRequest(text='A target language is required')
        if s.closed:raise web.HTTPConflict(text='Session is closed')
        # The session applies the change at the next phrase boundary; this returns its state now.
        try:return web.json_response(s.request_language(data['language']))
        except ValueError as error:raise web.HTTPBadRequest(text=str(error)) from None

    async def clear_scene(request):
        origin(request);s=session(request)
        if s.closed:raise web.HTTPConflict(text='Session is closed')
        try:return web.json_response(await s.clear_scene())
        except ValueError as error:raise web.HTTPConflict(text=str(error)) from None

    async def video_recovery(request):
        origin(request);s=session(request)
        if s.closed:raise web.HTTPConflict(text='Session is closed')
        try:
            data=await request.json()
            if not isinstance(data,dict) or set(data)!={'mode'}:raise ValueError('A video recovery mode is required')
            mode=validate_mode(data['mode'])
        except ValueError as error:raise web.HTTPBadRequest(text=str(error)) from None
        if s.closed:raise web.HTTPConflict(text='Session is closed')
        return web.json_response(s.set_video_recovery(mode))

    async def appearance_image(request):
        authorize(request);s=session(request)
        index=request.match_info['index']
        if not re.fullmatch(r'[0-9]{1,4}',index):raise web.HTTPNotFound()
        if not hasattr(s,'appearance_history') or not any(e.get('index')==int(index) for e in s.appearance_history.entries):raise web.HTTPNotFound()
        generation=request.query.get('generation')
        if generation is None and getattr(s.appearance_history,'generation',0)>0:raise web.HTTPNotFound()
        if generation is not None and generation!=str(getattr(s.appearance_history,'generation',0)):raise web.HTTPNotFound()
        path=s.appearance_history.path(int(index)) if hasattr(s.appearance_history,'path') else s.work/'appearance-history'/f'{int(index)}.jpg'
        if not path.is_file():raise web.HTTPNotFound()
        return web.FileResponse(path,headers={'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})

    async def appearance_settings(request):
        origin(request);s=session(request)
        if s.closed:raise web.HTTPConflict(text='Session is closed')
        try:
            data=await request.json()
            result=await s.set_appearance(data)
        except ValueError as error:raise web.HTTPBadRequest(text=str(error)) from None
        return web.json_response(result)

    async def reference_preview(request):
        authorize(request)
        try:clip=reference_clip()
        except ValueError:raise web.HTTPNotFound() from None
        if not clip.preview.is_file():raise web.HTTPNotFound()
        return web.FileResponse(clip.preview,headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

    async def browser_baseline(request):
        authorize(request)
        if request.match_info['revision']!='9aae0fa':raise web.HTTPNotFound()
        name=request.match_info.get('name','browser-test.html')
        allowed={'browser-test.html','browser-test.js','browser-mouth.js','browser-tracker.js',
                 'browser-materials.js','browser-appearance.js','browser-replay.js',
                 'browser-model.js','browser-audio.js','browser-provider.js'}
        root=(args.work.parent/'browser-baselines'/'9aae0fa').resolve()
        path=(root/name).resolve()
        if name not in allowed or path.parent!=root or not path.is_file():raise web.HTTPNotFound()
        return web.FileResponse(path,headers={'Cache-Control':'no-store'})

    async def static(request):
        name=request.match_info.get('name','index.html')
        if name not in ('index.html','app.js','style.css','pitch.html','review-player.js',
                        'browser-test.html','browser-test.js','browser-tracker.js',
                        'browser-audio.js','browser-model.js','browser-appearance.js','browser-mouth.js',
                        'browser-replay.js','browser-materials.js','browser-provider.js','browser-mouth-bank.js','review-mouth-bank.js'):raise web.HTTPNotFound()
        return web.FileResponse(WEB/name,headers={'Cache-Control':'no-store'})

    async def browser_landmarks(request):
        # Public MediaPipe landmark task only. Never expose A2C_MODEL_PATH or arbitrary assets.
        authorize(request)
        if request.match_info.get('revision','9aae0fa')!='9aae0fa':raise web.HTTPNotFound()
        path=getattr(args,'landmarks',None)
        if not path or not Path(path).is_file():raise web.HTTPNotFound()
        return web.FileResponse(path,headers={'Cache-Control':'no-store',
            'Content-Type':'application/octet-stream','X-Content-Type-Options':'nosniff'})

    async def browser_mouth(request):
        authorize(request)
        if request.match_info.get('revision','9aae0fa')!='9aae0fa':raise web.HTTPNotFound()
        name=request.match_info['file']
        allowed={'manifest.json','rig.json','reference.json','reference.mp4','languages.json'}
        allowed.update(f'{prefix}-{language}.{suffix}' for language in ('fr','es','de','en')
                       for prefix,suffix in [('language','json'),('audio','m4a')])
        if name not in allowed:raise web.HTTPNotFound()
        root=(args.work.parent/'browser-mouth').resolve()
        path=(root/name).resolve()
        if path.parent!=root or not path.is_file():raise web.HTTPNotFound()
        return web.FileResponse(path,headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

    async def review(request):
        authorize(request)
        batch=request.match_info['batch']
        name=request.match_info.get('file','index.html')
        if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}',batch):raise web.HTTPNotFound()
        if not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{0,95}\.(?:html|mp4|jpg|png|json|vtt)',name) or '..' in name:
            raise web.HTTPNotFound()
        root=(args.work.parent/'reviews').resolve()
        path=(root/batch/name).resolve()
        if root not in path.parents or not path.is_file():raise web.HTTPNotFound()
        return web.FileResponse(path,headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
            'Content-Security-Policy':"default-src 'none'; connect-src 'self'; script-src 'self'; media-src 'self'; style-src 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'self'"})

    async def baseline_review(request):
        if request.match_info['revision']!='9aae0fa':raise web.HTTPNotFound()
        return await review(request)

    async def demo(request):
        # One explicitly reviewed team recording; no arbitrary file access.
        path=WEB.parents[1]/'submission'/'yi-demo.mp4'
        if path.is_file():return web.FileResponse(path,headers={'Cache-Control':'no-store'})
        raise web.HTTPFound('https://raw.githubusercontent.com/BenWeekes/hack-live-dub/main/submission/yi-demo.mp4')

    async def lifetime(app):
        args.work.mkdir(parents=True,exist_ok=True,mode=0o700)
        async def pressure(reason):
            s=state['session']
            if s and not s.closed:
                s.error='HostResourcePressure';s.end_reason='host_pressure'
                await s.close()
        guard=asyncio.create_task(watchdog(pressure))
        yield
        guard.cancel();await asyncio.gather(guard,return_exceptions=True)
        if state['session']:await state['session'].close()
        await browser_tokens.close()

    app.cleanup_ctx.append(lifetime)
    app.router.add_get('/api/config',config)
    app.router.add_get('/reference-source.mp4',reference_preview)
    app.router.add_post('/api/browser-token',browser_token)
    app.router.add_post('/api/browser-token/{id}/stop',browser_token_stop)
    app.router.add_post('/api/start',start);app.router.add_get('/api/session/{id}',status)
    app.router.add_post('/api/session/{id}/stop',stop)
    app.router.add_post('/api/session/{id}/input',input_state)
    app.router.add_post('/api/session/{id}/language',language)
    app.router.add_post('/api/session/{id}/scene',clear_scene)
    app.router.add_post('/api/session/{id}/recovery',video_recovery)
    app.router.add_post('/api/session/{id}/appearance',appearance_settings)
    app.router.add_post('/api/session/{id}/source-window',bind_source_window)
    app.router.add_post('/api/session/{id}/reference',play_reference)
    app.router.add_get('/api/session/{id}/appearance/{index}.jpg',appearance_image)
    app.router.add_get('/review/{batch}/',review)
    app.router.add_get('/review/{batch}/{file}',review)
    app.router.add_get('/yi-demo.mp4',demo)
    app.router.add_get('/browser-assets/face_landmarker.task',browser_landmarks)
    app.router.add_get('/browser-mouth/{file}',browser_mouth)
    app.router.add_get('/browser-baseline/{revision}/browser-mouth/{file}',browser_mouth)
    app.router.add_get('/browser-baseline/{revision}/review/{batch}/{file}',baseline_review)
    app.router.add_get('/browser-baseline/{revision}/browser-assets/face_landmarker.task',browser_landmarks)
    app.router.add_post('/browser-baseline/{revision}/api/browser-token',browser_token)
    app.router.add_post('/browser-baseline/{revision}/api/browser-token/{id}/stop',browser_token_stop)
    app.router.add_get('/browser-baseline/{revision}/',browser_baseline)
    app.router.add_get('/browser-baseline/{revision}/{name}',browser_baseline)
    app.router.add_get('/',static);app.router.add_get('/{name}',static)
    return app


def arguments():
    from dotenv import load_dotenv
    pre=argparse.ArgumentParser(add_help=False);pre.add_argument('--env',type=Path,default=Path('.env'))
    loaded,_=pre.parse_known_args();load_dotenv(loaded.env)
    p=argparse.ArgumentParser(description=__doc__,parents=[pre])
    p.add_argument('--port',type=int,default=int(os.getenv('PORT','8878')))
    p.add_argument('--progressive-appearance',action='store_true',help='Experimental bounded background exterior refinement; off by default')
    p.add_argument('--public-origin',default=os.getenv('PUBLIC_ORIGIN','http://localhost:8878'))
    p.add_argument('--work',type=Path,default=Path('.run/sessions'))
    p.add_argument('--model',type=Path,default=os.getenv('A2C_MODEL_PATH'))
    p.add_argument('--landmarks',type=Path,default=os.getenv('FACE_LANDMARKER_PATH','.models/face_landmarker.task'))
    p.add_argument('--binary',type=Path,default=Path(os.getenv('AGORA_BRIDGE_BINARY','.build/agora-bridge')).resolve())
    p.add_argument('--sdk-lib',type=Path,default=os.getenv('AGORA_SDK_LIB','.deps/agora-sdk/agora_sdk'))
    p.add_argument('--landmark-delegate',choices=['cpu','gpu'],default='cpu')
    p.add_argument('--palabra-model',choices=['standard','delta2'],default=os.getenv('PALABRA_TRANSLATION_MODEL','standard'))
    p.add_argument('--palabra-input-chunk-ms',type=int,choices=[40,160,320],default=int(os.getenv('PALABRA_INPUT_CHUNK_MS','320')))
    p.add_argument('--gpu-colour',action='store_true')
    p.add_argument('--video-width',type=int,choices=[640,960,1280],default=int(os.getenv('LIVE_DUB_VIDEO_WIDTH','640')))
    p.add_argument('--render-fps',type=int,choices=[20,25,30],default=int(os.getenv('LIVE_DUB_RENDER_FPS','30')))
    from .focused_compositor import processing_region
    p.add_argument('--processing-region',type=processing_region,default=os.getenv('LIVE_DUB_PROCESSING_REGION') or None)
    p.add_argument('--render-headroom-ms',type=int,choices=[160,240,500,1000,1500,2000],default=int(os.getenv('RENDER_HEADROOM_MS','240')))
    p.add_argument('--gemini-max-speech-rate',type=float,choices=[1.,1.25,1.5,1.6,1.8,2.,2.5],default=float(os.getenv('GEMINI_MAX_SPEECH_RATE','1')))
    p.add_argument('--palabra-max-speech-rate',type=float,choices=[1.,1.1,1.2,1.3,1.5],default=float(os.getenv('PALABRA_MAX_SPEECH_RATE','1')))
    p.add_argument('--palabra-source-delay-ms',type=int,choices=[4500,5000,5500,6000,6500,7000,8000],default=int(os.getenv('PALABRA_SOURCE_DELAY_MS','4500')))
    p.add_argument('--gemini-source-delay-ms',type=int,choices=[4500,5000,5500,6000,6500,7000,8000],default=int(os.getenv('GEMINI_SOURCE_DELAY_MS','4500')))
    p.add_argument('--adaptive-mouth-mask',action='store_true')
    p.add_argument('--deferred-calibration',action='store_true')
    args=p.parse_args();args.app_id=os.getenv('AGORA_APP_ID','');args.certificate=os.getenv('AGORA_APP_CERTIFICATE','')
    args.access_token=os.getenv('LIVE_DUB_ACCESS_TOKEN','')
    args.trust_proxy_auth=os.getenv('TRUST_PROXY_AUTH','').lower() in ('1','true','yes')
    args.app_id=args.app_id.lower()
    import re
    if not re.fullmatch(r'[a-fA-F0-9]{32}',args.app_id):p.error('Configure AGORA_APP_ID in the environment or --env file')
    if args.certificate and not re.fullmatch(r'[a-fA-F0-9]{32}',args.certificate):p.error('Invalid AGORA_APP_CERTIFICATE format')
    return args


def main():
    args=arguments();web.run_app(create_app(args),host='127.0.0.1',port=args.port,access_log=None)

if __name__=='__main__':main()
