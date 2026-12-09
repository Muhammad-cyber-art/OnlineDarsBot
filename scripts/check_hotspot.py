"""Verify public WSS signaling on an isolated room; does not disturb real users."""
import asyncio
from datetime import timedelta
import sys
from urllib.parse import urlencode
import uuid
import aiohttp
import httpx
from livekit import api
from livekit.protocol import rtc
from env_config import read_config

async def signaling(values):
    name='hotspot-probe-'+uuid.uuid4().hex
    token=api.AccessToken(values['LIVEKIT_API_KEY'],values['LIVEKIT_API_SECRET']).with_identity('isolated-hotspot-probe').with_ttl(timedelta(seconds=60)).with_grants(
        api.VideoGrants(room_join=True,room=name,can_subscribe=True,can_publish=False)).to_jwt()
    url=values['LIVEKIT_PUBLIC_URL'].rstrip('/')+'/rtc?'+urlencode({'access_token':token,'sdk':'js','version':'2.15.6','protocol':'15','auto_subscribe':'1'})
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25)) as client:
            async with client.ws_connect(url) as socket:
                message=await socket.receive(timeout=15)
                assert message.type==aiohttp.WSMsgType.BINARY
                assert rtc.SignalResponse.FromString(message.data).HasField('join')
            try:
                async with client.ws_connect(values['LIVEKIT_PUBLIC_URL']+'/rtc?access_token=invalid'):
                    raise AssertionError('Unsigned RTC login accepted')
            except aiohttp.WSServerHandshakeError as error:
                assert error.status in (400,401,403)
    finally:
        async with api.LiveKitAPI(values['LIVEKIT_URL'],values['LIVEKIT_API_KEY'],values['LIVEKIT_API_SECRET']) as client:
            try:await client.room.delete_room(api.DeleteRoomRequest(room=name))
            except api.TwirpError as error:
                if error.code!='not_found':raise

def main():
    values=read_config()
    assert values.get('HOTSPOT_ENABLED')=='1'
    assert values['LIVEKIT_PUBLIC_URL']=='wss://'+values['APP_URL'].removeprefix('https://').rstrip('/')
    with httpx.Client(timeout=25) as client:
        response=client.get(values['APP_URL']+'/healthz');response.raise_for_status()
        assert response.json()['media']=='hotspot'
        assert client.get(values['APP_URL']+'/twirp/livekit.RoomService/ListRooms').status_code==404
    asyncio.run(signaling(values))
    print('PASS: public WSS signaling and signed RTC admission; administration API remains private')
    print('LAN media still requires same hotspot, reachable ports and no client isolation.')
    print('Open the Telegram bot on each device; use real accounts and the same lesson invitation.')

if __name__=='__main__':
    try:main()
    except Exception as error:
        print('Hotspot check failed ('+type(error).__name__+'); credentials omitted.',file=sys.stderr)
        raise SystemExit(1)
