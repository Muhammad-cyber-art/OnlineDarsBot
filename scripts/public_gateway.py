"""Loopback HTTP gateway for the temporary Telegram HTTPS tunnel.

Only built frontend files, explicit public DRF routes, and the signed Telegram
webhook are reachable. Django internal identity/webhooks and Vite are excluded.
"""
import re
import asyncio
import json
from pathlib import Path
from aiohttp import web, ClientSession, ClientTimeout
from env_config import read_config
from rtc_gateway import RTC_PATHS, relay_rtc

ROOT = Path(__file__).resolve().parent.parent
PUBLIC_API = re.compile(r'/api/(?:auth/(?:telegram|desktop|me|browser(?:/complete)?)|join|groups(?:/-[0-9]+/(?:sync|bind|unbind|send-invite|leave))?|rooms(?:/[a-fA-F0-9-]{36}(?:/(?:invite(?:/revoke)?|deliveries(?:/[a-fA-F0-9-]{36}/retry)?|activity|hand|queue|chat(?:/read)?|token|upload|end|reopen|bind|admins|mute-all|selection(?:/[A-Za-z0-9_-]{32})?|members/[0-9]+))?)?)')
HOP_HEADERS = {'host','connection','keep-alive','proxy-authenticate','proxy-authorization','te','trailer','transfer-encoding','upgrade'}
INTERNAL_HEADERS = {'x-bot-secret','x-telegram-id','forwarded','x-forwarded-host','x-forwarded-for','x-forwarded-proto'}

def request_headers(headers):
    return {key:value for key,value in headers.items() if key.lower() not in HOP_HEADERS | INTERNAL_HEADERS}

def response_headers(headers):
    return {key:value for key,value in headers.items() if key.lower() not in HOP_HEADERS | {'server'}}

def create_app(dist=None, backend='http://127.0.0.1:8000', bot='http://127.0.0.1:8080', rtc='http://127.0.0.1:7880', hotspot=False):
    app = web.Application(client_max_size=46*1024*1024)
    app['dist'] = Path(dist) if dist else ROOT / 'frontend/dist'
    app['backend'] = backend
    app['bot'] = bot
    app['rtc'] = rtc
    app['hotspot'] = hotspot
    app['rtc_sockets'] = set()
    async def session_context(app):
        app['http'] = ClientSession(timeout=ClientTimeout(total=210), auto_decompress=False)
        app['rtc_http'] = ClientSession(timeout=ClientTimeout(total=None,connect=10),auto_decompress=False)
        try:
            yield
        finally:
            await asyncio.gather(*(socket.close(code=1001) for socket in list(app['rtc_sockets'])),return_exceptions=True)
            await app['rtc_http'].close()
            await app['http'].close()
    app.cleanup_ctx.append(session_context)
    async def handler(request):
        path = request.path
        if path in RTC_PATHS:
            return await relay_rtc(request)
        if path == '/healthz':
            return web.json_response({'status':'ok','mode':'telegram-test','media':'hotspot' if app['hotspot'] else 'local-only'})
        if PUBLIC_API.fullmatch(path):
            target = app['backend']
        elif path == '/telegram/webhook':
            if request.method != 'POST':
                raise web.HTTPMethodNotAllowed(request.method,['POST'])
            target = app['bot']
        else:
            if path.startswith('/api/') or path.startswith('/telegram/'):
                raise web.HTTPNotFound()
            if request.method not in ('GET','HEAD'):
                raise web.HTTPMethodNotAllowed(request.method,['GET','HEAD'])
            if path in ('/','/index.html'):
                file = app['dist'] / 'index.html'
            elif path == '/favicon.ico':
                file = app['dist'] / 'assets/favicon.svg'
            elif path.startswith('/assets/'):
                file = (app['dist'] / path.lstrip('/')).resolve()
                if not file.is_relative_to((app['dist'] / 'assets').resolve()):
                    raise web.HTTPNotFound()
            else:
                raise web.HTTPNotFound()
            if not file.is_file():
                raise web.HTTPNotFound()
            response = web.FileResponse(file)
            response.headers['Cache-Control'] = 'no-store' if path in ('/','/index.html') else 'public, max-age=86400'
            return response
        if request.method not in ('GET','POST'):
            raise web.HTTPMethodNotAllowed(request.method,['GET','POST'])
        limit = 1024*1024 if path == '/telegram/webhook' else 46*1024*1024
        if request.content_length is not None and request.content_length > limit:
            raise web.HTTPRequestEntityTooLarge(max_size=limit, actual_size=request.content_length)
        headers = request_headers(request.headers)
        buffered_body = None
        if request.can_read_body and request.content_length is None:
            # A tunnel can forward even an empty POST as chunked HTTP/1.1.
            # Normalize bounded control requests for WSGI, without buffering file uploads.
            if request.content_type.startswith('multipart/'):
                raise web.HTTPLengthRequired()
            buffered_body = bytearray()
            try:
                async with asyncio.timeout(15):
                    async for chunk in request.content.iter_chunked(65536):
                        if len(buffered_body)+len(chunk)>1024*1024:
                            raise web.HTTPRequestEntityTooLarge(max_size=1024*1024,actual_size=len(buffered_body)+len(chunk))
                        buffered_body.extend(chunk)
            except TimeoutError:
                raise web.HTTPRequestTimeout()
            buffered_body=bytes(buffered_body)
            headers['Content-Length']=str(len(buffered_body))
        headers['Host'] = '127.0.0.1'
        headers['X-Forwarded-Proto'] = 'https'
        async def body():
            size = 0
            async for chunk in request.content.iter_chunked(65536):
                size += len(chunk)
                if size > limit:
                    raise web.HTTPRequestEntityTooLarge(max_size=limit, actual_size=size)
                yield chunk
        url = target + path
        if request.query_string:
            url += '?' + request.query_string
        try:
            async with app['http'].request(request.method,url,headers=headers,
                    data=buffered_body if buffered_body is not None else (body() if request.can_read_body else None),allow_redirects=False) as upstream:
                if upstream.status >= 500:
                    if upstream.status in (502,503) and upstream.content_type == 'application/json':
                        body = await upstream.content.read(16385)
                        if len(body) <= 16384:
                            try:
                                error = json.loads(body)
                                if isinstance(error.get('detail'),str):
                                    result = {'detail':error['detail'][:1024]}
                                    if isinstance(error.get('code'),str): result['code']=error['code'][:80]
                                    return web.json_response(result,status=upstream.status)
                            except (ValueError,AttributeError):
                                pass
                    return web.json_response({'detail':'Local service is temporarily unavailable.'},status=502)
                response = web.StreamResponse(status=upstream.status, headers=response_headers(upstream.headers))
                response.headers['X-Content-Type-Options'] = 'nosniff'
                response.headers['Referrer-Policy'] = 'no-referrer'
                await response.prepare(request)
                async for chunk in upstream.content.iter_chunked(65536):
                    await response.write(chunk)
                await response.write_eof()
                return response
        except web.HTTPException:
            raise
        except Exception:
            return web.json_response({'detail':'Local service is temporarily unavailable.'},status=502)
    app.router.add_route('*','/{path:.*}',handler)
    return app

if __name__ == '__main__':
    values = read_config()
    if values.get('LOCAL_DEV') != '1' or values.get('LOCAL_DEMO_ENABLED') != '0' or values.get('DEBUG') != '0':
        raise SystemExit('Public tunnel requires LOCAL_DEV=1, LOCAL_DEMO_ENABLED=0 and DEBUG=0.')
    web.run_app(create_app(hotspot=values.get('HOTSPOT_ENABLED')=='1'),host='127.0.0.1',port=8090,access_log=None)
