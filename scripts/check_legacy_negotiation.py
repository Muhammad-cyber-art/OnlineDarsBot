"""Probe SDP offer IDs in an isolated room; no capture, media or user traffic."""
import asyncio
import argparse
from datetime import timedelta
import sys
from urllib.parse import urlencode
import uuid
import aiohttp
from livekit import api
from livekit.protocol import rtc
from env_config import read_config

async def main(api_url=None,signal_url=None,expected=7):
    values=read_config();name='legacy-negotiation-'+uuid.uuid4().hex
    token=api.AccessToken(values['LIVEKIT_API_KEY'],values['LIVEKIT_API_SECRET']).with_identity('isolated-probe').with_ttl(timedelta(seconds=60)).with_grants(api.VideoGrants(room_join=True,room=name,can_publish=True,can_subscribe=True)).to_jwt()
    url=(signal_url or values['LIVEKIT_PUBLIC_URL']).rstrip('/')+'/rtc?'+urlencode({'access_token':token,'sdk':'js','version':'2.25.0','protocol':'16','auto_subscribe':'1'})
    sdp='\r\n'.join(['v=0','o=- 12345678 2 IN IP4 127.0.0.1','s=-','t=0 0','a=group:BUNDLE 0','a=msid-semantic: WMS probe','m=audio 9 UDP/TLS/RTP/SAVPF 111','c=IN IP4 0.0.0.0','a=rtcp:9 IN IP4 0.0.0.0','a=ice-ufrag:probeuser','a=ice-pwd:probe-password-1234567890123456','a=ice-options:trickle','a=fingerprint:sha-256 '+':'.join(['AA']*32),'a=setup:actpass','a=mid:0','a=sendonly','a=msid:probe audio','a=rtcp-mux','a=rtpmap:111 opus/48000/2','a=fmtp:111 minptime=10;useinbandfec=1','a=ssrc:12345678 cname:probe',''])
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as client:
            async with client.ws_connect(url) as socket:
                join=await socket.receive(timeout=8)
                response=rtc.SignalResponse.FromString(join.data)
                assert response.HasField('join')
                print('Server version:',response.join.server_version or response.join.server_info.version)
                await socket.send_bytes(rtc.SignalRequest(offer=rtc.SessionDescription(type='offer',sdp=sdp,id=7)).SerializeToString())
                for _ in range(30):
                    message=await socket.receive(timeout=8)
                    if message.type!=aiohttp.WSMsgType.BINARY:break
                    response=rtc.SignalResponse.FromString(message.data)
                    if response.HasField('answer'):
                        print('Offer ID sent: 7; answer ID received:',response.answer.id)
                        print('Legacy unnumbered answer:',response.answer.id==0)
                        assert response.answer.id==expected, 'SDP answer ID mismatch'
                        print('PASS: SDP answer ID matches the expected compatibility contract')
                        return response.answer.id
                raise AssertionError('No SDP answer')
    finally:
        async with api.LiveKitAPI(api_url or values['LIVEKIT_URL'],values['LIVEKIT_API_KEY'],values['LIVEKIT_API_SECRET']) as client:
            try:await client.room.delete_room(api.DeleteRoomRequest(room=name))
            except api.TwirpError as error:
                if error.code!='not_found':raise

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--api-url');parser.add_argument('--signal-url');parser.add_argument('--expected-answer-id',type=int,default=7);args=parser.parse_args()
    try:asyncio.run(asyncio.wait_for(main(args.api_url,args.signal_url,args.expected_answer_id),30))
    except Exception as error:
        print('Negotiation probe failed ('+type(error).__name__+'); credentials omitted.',file=sys.stderr)
        raise SystemExit(1)
