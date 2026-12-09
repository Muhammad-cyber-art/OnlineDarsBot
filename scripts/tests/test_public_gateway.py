import tempfile
import unittest
from pathlib import Path
import sys
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from public_gateway import create_app

class GatewayTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = tempfile.TemporaryDirectory()
        dist = Path(self.directory.name)
        (dist/'assets').mkdir()
        (dist/'index.html').write_text('Frontend',encoding='utf-8')
        (dist/'assets/favicon.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg"></svg>',encoding='utf-8')
        (dist/'assets/app.js').write_text('const ready=true;',encoding='utf-8')
        upstream = web.Application()
        async def echo(request):
            if request.path.endswith('/token'):
                return web.json_response({'detail':'Media not configured','code':'media_not_configured'},status=503)
            if request.path.endswith('/end'):
                return web.Response(text='private traceback should not be exposed',status=500)
            if request.path == '/telegram/webhook':
                if request.headers.get('X-Telegram-Bot-Api-Secret-Token') != 'signed-test':
                    raise web.HTTPUnauthorized()
                return web.json_response({'ok':True})
            return web.json_response({'headers':dict(request.headers),'body':(await request.read()).decode()})
        upstream.router.add_route('*','/{path:.*}',echo)
        self.upstream = TestServer(upstream)
        await self.upstream.start_server()
        self.client = TestClient(TestServer(create_app(dist, str(self.upstream.make_url('')).rstrip('/'), str(self.upstream.make_url('')).rstrip('/'))))
        await self.client.start_server()
    async def asyncTearDown(self):
        await self.client.close()
        await self.upstream.close()
        self.directory.cleanup()
    async def test_frontend_available_but_secrets_and_internal_endpoints_are_not(self):
        self.assertEqual((await self.client.get('/')).status,200)
        self.assertEqual((await self.client.get('/assets/app.js')).status,200)
        self.assertEqual((await self.client.get('/favicon.ico')).status,200)
        for path in ('/.env','/src/main.jsx','/api/internal/identity','/api/livekit/webhook','/assets/../.env'):
            self.assertEqual((await self.client.get(path)).status,404)
    async def test_forged_internal_headers_are_stripped_and_json_is_forwarded(self):
        response = await self.client.post('/api/auth/telegram',json={'init_data':'test'},headers={'X-Bot-Secret':'forged','X-Telegram-ID':'1','X-Forwarded-Proto':'http'})
        self.assertEqual(response.status,200)
        data=await response.json()
        headers={key.lower():value for key,value in data['headers'].items()}
        self.assertNotIn('x-bot-secret',headers)
        self.assertNotIn('x-telegram-id',headers)
        self.assertEqual(headers['x-forwarded-proto'],'https')
        self.assertIn('init_data',data['body'])
    async def test_unsigned_webhook_is_rejected_but_signed_header_reaches_bot(self):
        self.assertEqual((await self.client.post('/telegram/webhook',json={})).status,401)
        response=await self.client.post('/telegram/webhook',json={},headers={'X-Telegram-Bot-Api-Secret-Token':'signed-test'})
        self.assertEqual(response.status,200)

    async def test_expected_media_503_is_preserved_but_server_tracebacks_are_hidden(self):
        base='/api/rooms/00000000-0000-0000-0000-000000000001'
        response=await self.client.post(base+'/token',json={})
        self.assertEqual(response.status,503)
        self.assertEqual((await response.json())['code'],'media_not_configured')
        response=await self.client.post(base+'/end',json={})
        self.assertEqual(response.status,502)
        self.assertNotIn('private traceback',await response.text())

    async def test_chunked_empty_post_reaches_token_endpoint_without_411(self):
        async def chunks():
            if False:yield b''
        response=await self.client.post('/api/rooms/00000000-0000-0000-0000-000000000001/token',data=chunks())
        self.assertEqual(response.status,503)
        self.assertEqual((await response.json())['code'],'media_not_configured')

    async def test_chunked_json_is_forwarded_with_a_known_length(self):
        async def chunks():
            yield b'{"init_data":'
            yield b'"browser"}'
        response=await self.client.post('/api/auth/telegram',data=chunks(),headers={'Content-Type':'application/json'})
        self.assertEqual(response.status,200)
        data=await response.json()
        self.assertEqual(data['body'],'{"init_data":"browser"}')
        self.assertEqual(int(data['headers']['Content-Length']),len(data['body']))
        self.assertNotIn('Transfer-Encoding',data['headers'])

    async def test_unknown_length_control_body_cannot_exceed_memory_bound(self):
        async def chunks():
            for _ in range(18):yield b'x'*65536
        response=await self.client.post('/api/auth/telegram',data=chunks(),headers={'Content-Type':'application/json'})
        self.assertEqual(response.status,413)

    async def test_reopen_endpoint_is_forwarded_but_internal_routes_stay_closed(self):
        response=await self.client.post('/api/rooms/00000000-0000-0000-0000-000000000001/reopen',json={})
        self.assertEqual(response.status,200)
        self.assertEqual((await self.client.post('/api/internal/reopen',json={})).status,404)

    async def test_activity_routes_and_chat_cursor_are_forwarded_with_private_routes_closed(self):
        base='/api/rooms/00000000-0000-0000-0000-000000000001'
        for path in ('/activity','/hand','/queue','/chat','/chat/read','/mute-all'):
            response=await self.client.post(base+path,json={})
            self.assertEqual(response.status,200,path)
        response=await self.client.get(base+'/chat?before=20')
        self.assertEqual(response.status,200)
        self.assertEqual((await self.client.post('/api/internal/queue',json={})).status,404)
        self.assertEqual((await self.client.get(base+'/chat/admin')).status,404)

    async def test_teacher_group_routes_are_forwarded_while_internal_sync_stays_closed(self):
        self.assertEqual((await self.client.get('/api/auth/me')).status,200)
        self.assertEqual((await self.client.get('/api/groups')).status,200)
        for action in ('sync','bind','unbind','send-invite','leave'):
            self.assertEqual((await self.client.post('/api/groups/-1001234567890/'+action,json={})).status,200,action)
        self.assertEqual((await self.client.post('/api/internal/groups/sync',json={})).status,404)
