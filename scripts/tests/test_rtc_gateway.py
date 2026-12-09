import asyncio
import json
from unittest.mock import patch
import sys
from pathlib import Path
import unittest
from aiohttp import web, WSMsgType, WSServerHandshakeError
from aiohttp.test_utils import TestClient, TestServer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from public_gateway import create_app

class RtcGatewayTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.seen=[]
        async def endpoint(request):
            self.seen.append((request.path,dict(request.query),dict(request.headers)))
            if request.query.get('access_token')!='valid_test':
                raise web.HTTPUnauthorized()
            if request.path.endswith('/validate'):return web.Response(text='OK')
            if request.path=='/rtc/v1':raise web.HTTPNotFound()
            socket=web.WebSocketResponse()
            await socket.prepare(request)
            async for message in socket:
                if message.type==WSMsgType.TEXT:
                    if message.data=='shutdown-upstream':
                        await socket.close(code=1012,message=b'private close text');break
                    await socket.send_str(message.data)
                elif message.type==WSMsgType.BINARY:await socket.send_bytes(message.data)
            return socket
        app=web.Application();app.router.add_route('*','/{tail:.*}',endpoint)
        self.upstream=TestServer(app);await self.upstream.start_server()
        self.client=TestClient(TestServer(create_app(rtc=str(self.upstream.make_url('')).rstrip('/'),hotspot=True)))
        await self.client.start_server()
    async def asyncTearDown(self):
        await self.client.close();await self.upstream.close()
    async def test_bidirectional_text_binary_and_query_are_preserved(self):
        async with self.client.ws_connect('/rtc?access_token=valid_test&join_request=a%2Bb%2Fc%3D',headers={'X-Bot-Secret':'forged'}) as socket:
            await socket.send_bytes(b'offer');self.assertEqual((await socket.receive()).data,b'offer')
            await socket.send_str('ping');self.assertEqual((await socket.receive()).data,'ping')
        self.assertEqual(self.seen[0][1]['join_request'],'a+b/c=')
        self.assertNotIn('X-Bot-Secret',self.seen[0][2])
    async def test_invalid_token_rejected_before_websocket_upgrade(self):
        with self.assertRaises(WSServerHandshakeError) as result:
            await self.client.ws_connect('/rtc?access_token=bad')
        self.assertEqual(result.exception.status,401)
    async def test_missing_new_protocol_path_preserves_404_for_sdk_fallback(self):
        with self.assertRaises(WSServerHandshakeError) as result:
            await self.client.ws_connect('/rtc/v1?access_token=valid_test')
        self.assertEqual(result.exception.status,404)
    async def test_only_signaling_and_validation_are_exposed(self):
        response=await self.client.get('/rtc/validate?access_token=valid_test')
        self.assertEqual(response.status,200)
        self.assertEqual((await self.client.get('/rtc/validate?access_token=bad')).status,401)
        for path in ('/twirp/livekit.RoomService/ListRooms','/rtc/admin','/rtc/../twirp'):
            self.assertEqual((await self.client.get(path)).status,404)
        self.assertEqual((await self.client.post('/rtc')).status,405)
        self.assertEqual((await self.client.get('/rtc')).status,426)
    async def test_hotspot_disabled_blocks_signaling(self):
        other=TestClient(TestServer(create_app(hotspot=False)))
        await other.start_server()
        try:self.assertEqual((await other.get('/rtc')).status,404)
        finally:await other.close()
    async def test_closing_browser_releases_upstream_socket(self):
        socket=await self.client.ws_connect('/rtc?access_token=valid_test')
        await socket.close()
        for _ in range(30):
            if not self.client.server.app['rtc_sockets']:break
            await asyncio.sleep(.01)
        self.assertFalse(self.client.server.app['rtc_sockets'])

    async def test_upstream_close_is_attributed_without_credentials_or_close_text(self):
        with patch('rtc_gateway.print',create=True) as output:
            socket=await self.client.ws_connect('/rtc?access_token=valid_test')
            await socket.send_str('shutdown-upstream')
            await socket.receive(timeout=2)
            for _ in range(50):
                if not self.client.server.app['rtc_sockets']:break
                await asyncio.sleep(.01)
            await socket.close()
            records=[json.loads(call.args[0]) for call in output.call_args_list]
        self.assertTrue(records)
        self.assertEqual(records[-1]['ended_by'],'livekit')
        self.assertEqual(records[-1]['close_codes']['livekit'],1012)
        serialized=json.dumps(records)
        for secret in ['valid_test','private close text','access_token']:
            self.assertNotIn(secret,serialized)
