"""Sustained three-participant WSS/ICE audio/video test without physical capture."""
import asyncio
from array import array
from datetime import timedelta
from pathlib import Path
import sys
import time
import uuid
import argparse
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'.local/rtc-probe'))
from livekit import api, rtc
from env_config import read_config

async def main(duration):
    values=read_config();name='rtc-stability-'+uuid.uuid4().hex
    publisher=rtc.Room();viewers=[rtc.Room(),rtc.Room()]
    last=[{'audio':0.,'video':0.} for _ in viewers]
    counts=[{'audio':0,'video':0} for _ in viewers]
    gaps=[{'audio':0.,'video':0.} for _ in viewers]
    tasks=set();disconnects=[]
    async def consume(track,index,kind):
        stream=rtc.AudioStream(track) if kind=='audio' else rtc.VideoStream(track)
        try:
            async for event in stream:
                if kind=='audio' and not any(abs(sample)>20 for sample in event.frame.data):continue
                counts[index][kind]+=1;last[index][kind]=time.monotonic()
        finally:await stream.aclose()
    def attach(viewer,index):
        @viewer.on('track_subscribed')
        def subscribed(track,publication,participant):
            kind='audio' if track.kind==rtc.TrackKind.KIND_AUDIO else 'video'
            task=asyncio.create_task(consume(track,index,kind));tasks.add(task);task.add_done_callback(tasks.discard)
        @viewer.on('disconnected')
        def disconnected(reason):disconnects.append(index)
    for index,viewer in enumerate(viewers):attach(viewer,index)
    def token(identity,publish):
        return api.AccessToken(values['LIVEKIT_API_KEY'],values['LIVEKIT_API_SECRET']).with_identity(identity).with_ttl(timedelta(seconds=60)).with_grants(
            api.VideoGrants(room_join=True,room=name,can_publish=publish,can_subscribe=True)).to_jwt()
    try:
        for index,viewer in enumerate(viewers):
            await asyncio.wait_for(viewer.connect(values['LIVEKIT_PUBLIC_URL'],token('viewer-'+str(index),False)),20)
        await asyncio.wait_for(publisher.connect(values['LIVEKIT_PUBLIC_URL'],token('publisher',True)),20)
        audio=rtc.AudioSource(48000,1)
        await publisher.local_participant.publish_track(rtc.LocalAudioTrack.create_audio_track('test-audio',audio),
            rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE))
        video=rtc.VideoSource(320,180,is_screencast=True)
        await publisher.local_participant.publish_track(rtc.LocalVideoTrack.create_video_track('test-screen',video),
            rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_SCREENSHARE))
        frame=rtc.AudioFrame.create(48000,1,480)
        frame.data[:]=array('h',(1000 if i%48<24 else -1000 for i in range(480)))
        started=time.monotonic();index=0
        while time.monotonic()-started<duration:
            if index%5==0:
                picture=rtc.VideoFrame(320,180,rtc.VideoBufferType.RGBA,bytes([index%255,140,220,255])*320*180)
                video.capture_frame(picture)
            await audio.capture_frame(frame);await asyncio.sleep(.01);index+=1
            if time.monotonic()-started>10:
                assert not disconnects,'Unexpected subscriber disconnect'
                for n in range(len(viewers)):
                    for kind in ('audio','video'):
                        assert last[n][kind],'Media never started'
                        gap=time.monotonic()-last[n][kind];gaps[n][kind]=max(gaps[n][kind],gap)
                        assert gap<5,'Media reception stalled'
        for n in range(len(viewers)):
            print(f'Viewer {n+1}: audio={counts[n]["audio"]}, video={counts[n]["video"]}, max gaps audio={gaps[n]["audio"]:.2f}s video={gaps[n]["video"]:.2f}s')
        print(f'PASS: {duration}s, 3 participants, public WSS + real ICE/DTLS/audio/video, unexpected disconnects=0')
    finally:
        for task in list(tasks):task.cancel()
        if tasks:await asyncio.gather(*list(tasks),return_exceptions=True)
        await asyncio.gather(publisher.disconnect(),*(viewer.disconnect() for viewer in viewers),return_exceptions=True)
        async with api.LiveKitAPI(values['LIVEKIT_URL'],values['LIVEKIT_API_KEY'],values['LIVEKIT_API_SECRET']) as client:
            try:await client.room.delete_room(api.DeleteRoomRequest(room=name))
            except api.TwirpError as error:
                if error.code!='not_found':raise

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--duration',type=int,default=90);args=parser.parse_args()
    try:asyncio.run(main(args.duration))
    except Exception as error:
        print('Stability test failed ('+type(error).__name__+'); credentials omitted.',file=sys.stderr)
        raise SystemExit(1)
