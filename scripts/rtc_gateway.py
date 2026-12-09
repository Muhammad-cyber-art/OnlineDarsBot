"""Narrow LiveKit signaling proxy. Does not expose LiveKit administration APIs."""
import asyncio
import json
import time
import uuid
from datetime import datetime, timezone
from aiohttp import web, WSMsgType, WSServerHandshakeError
from yarl import URL

RTC_PATHS={'/rtc','/rtc/v1','/rtc/validate','/rtc/v1/validate'}

async def relay_rtc(request):
    app=request.app
    if not app['hotspot'] or request.path not in RTC_PATHS:
        raise web.HTTPNotFound()
    if request.method!='GET':
        raise web.HTTPMethodNotAllowed(request.method,['GET'])
    url=app['rtc']+request.path
    # Preserve the encoded signed join request; never log this URL.
    if request.rel_url.raw_query_string:url+='?'+request.rel_url.raw_query_string
    url=URL(url,encoded=True)
    headers={}
    if request.headers.get('Authorization'):headers['Authorization']=request.headers['Authorization']
    if request.path.endswith('/validate'):
        try:
            async with app['rtc_http'].get(url,headers=headers,allow_redirects=False) as response:
                status=response.status if response.status in (200,400,401,403,404) else 502
                return web.json_response({'detail':'Media validation OK' if status==200 else 'Media connection rejected'},status=status)
        except Exception:
            return web.json_response({'detail':'Media service unavailable'},status=502)
    if request.headers.get('Upgrade','').lower()!='websocket':
        raise web.HTTPUpgradeRequired()
    try:
        upstream=await app['rtc_http'].ws_connect(url,headers=headers,heartbeat=20,max_msg_size=1024*1024,compress=0)
    except WSServerHandshakeError as error:
        status=error.status if error.status in (400,401,403,404) else 502
        return web.json_response({'detail':'Media connection rejected'},status=status)
    except Exception:
        return web.json_response({'detail':'Media service unavailable'},status=502)
    downstream=web.WebSocketResponse(heartbeat=20,max_msg_size=1024*1024,compress=False)
    tasks=[]
    started=time.monotonic();trace=uuid.uuid4().hex[:12];ended_by='setup';failure=None
    try:
        await downstream.prepare(request)
        app['rtc_sockets'].add(downstream)
        async def copy(source,target,label):
            async for message in source:
                if message.type==WSMsgType.BINARY:await target.send_bytes(message.data)
                elif message.type==WSMsgType.TEXT:await target.send_str(message.data)
                elif message.type==WSMsgType.ERROR:break
            return label
        tasks=[asyncio.create_task(copy(downstream,upstream,'browser-or-tunnel')),asyncio.create_task(copy(upstream,downstream,'livekit'))]
        done,_=await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
        labels=[]
        for task in done:
            if task.exception() is None:labels.append(task.result())
            else:failure=type(task.exception()).__name__
        ended_by=','.join(sorted(labels)) or 'relay-error'
    except asyncio.CancelledError:
        ended_by='gateway-shutdown-or-handler-cancelled'
        raise
    except Exception as error:
        ended_by='relay-error';failure=type(error).__name__
        raise
    finally:
        # Capture close codes before cleanup closes the other side. Never log URLs, headers or messages.
        close_codes={'browser':downstream.close_code,'livekit':upstream.close_code}
        socket_errors=[type(error).__name__ for error in (downstream.exception(),upstream.exception()) if error]
        print(json.dumps({'event':'rtc_relay_closed','at':datetime.now(timezone.utc).isoformat(),
            'trace':trace,'seconds':round(time.monotonic()-started,2),'ended_by':ended_by,
            'close_codes':close_codes,'errors':socket_errors+([failure] if failure else [])}),flush=True)
        for task in tasks:task.cancel()
        if tasks:await asyncio.gather(*tasks,return_exceptions=True)
        await upstream.close()
        if not downstream.closed:await downstream.close()
        app['rtc_sockets'].discard(downstream)
    return downstream
