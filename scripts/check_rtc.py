"""Actual ICE/DTLS/audio/video local probe, without using a physical microphone."""
import asyncio
from array import array
from datetime import timedelta
from pathlib import Path
import sys
import uuid
import argparse

# Optional native client is kept outside application dependencies.
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'.local/rtc-probe'))
from livekit import api, rtc
from env_config import read_config

async def main(public=False,duration=0):
    values=read_config()
    endpoint=values['LIVEKIT_PUBLIC_URL'] if public else 'ws://127.0.0.1:7880'
    name='rtc-probe-'+uuid.uuid4().hex
    publisher=rtc.Room();subscriber=rtc.Room()
    received=asyncio.Event();video_received=asyncio.Event();tasks=set()
    last_audio=0;last_video=0;audio_frames=0;video_frames=0
    loop=asyncio.get_running_loop()
    disconnected=[]
    @subscriber.on('disconnected')
    def subscriber_disconnected(reason):disconnected.append(('subscriber',reason))
    @publisher.on('disconnected')
    def publisher_disconnected(reason):disconnected.append(('publisher',reason))
    async def consume(track):
        nonlocal last_audio,audio_frames
        stream=rtc.AudioStream(track)
        try:
            async for event in stream:
                if any(abs(sample)>20 for sample in event.frame.data):
                    received.set();last_audio=loop.time();audio_frames+=1
                    if not duration:return
        finally:
            await stream.aclose()
    async def consume_video(track):
        nonlocal last_video,video_frames
        stream=rtc.VideoStream(track)
        try:
            async for event in stream:
                if event.frame.width==320 and event.frame.height==180:
                    video_received.set();last_video=loop.time();video_frames+=1
                    if not duration:return
        finally:
            await stream.aclose()
    @subscriber.on('track_subscribed')
    def subscribed(track,publication,participant):
        if track.kind==rtc.TrackKind.KIND_AUDIO:
            task=asyncio.create_task(consume(track));tasks.add(task);task.add_done_callback(tasks.discard)
        elif track.kind==rtc.TrackKind.KIND_VIDEO:
            task=asyncio.create_task(consume_video(track));tasks.add(task);task.add_done_callback(tasks.discard)
    def token(identity,publish):
        return api.AccessToken(values['LIVEKIT_API_KEY'],values['LIVEKIT_API_SECRET']).with_identity(identity).with_ttl(timedelta(minutes=1)).with_grants(
            api.VideoGrants(room_join=True,room=name,can_publish=publish,can_subscribe=True)).to_jwt()
    try:
        await asyncio.wait_for(subscriber.connect(endpoint,token('probe-listener',False),rtc.RoomOptions(single_peer_connection=False)),20)
        await asyncio.wait_for(publisher.connect(endpoint,token('probe-speaker',True),rtc.RoomOptions(single_peer_connection=False)),20)
        source=rtc.AudioSource(48000,1)
        track=rtc.LocalAudioTrack.create_audio_track('synthetic-test',source)
        options=rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
        await publisher.local_participant.publish_track(track,options)
        video_source=rtc.VideoSource(320,180,is_screencast=True)
        video_track=rtc.LocalVideoTrack.create_video_track('synthetic-screen',video_source)
        await publisher.local_participant.publish_track(video_track,rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_SCREENSHARE))
        video_frame=rtc.VideoFrame(320,180,rtc.VideoBufferType.RGBA,bytes([70,140,220,255])*320*180)
        frame=rtc.AudioFrame.create(48000,1,480)
        frame.data[:]=array('h',(1000 if index%48<24 else -1000 for index in range(480)))
        started=loop.time();index=0
        max_audio_gap=0;max_video_gap=0
        while loop.time()-started < max(duration,5):
            if not duration and received.is_set() and video_received.is_set():break
            if index%5==0:video_source.capture_frame(video_frame)
            await source.capture_frame(frame)
            await asyncio.sleep(.01);index+=1
            if duration and loop.time()-started>10:
                if not last_audio or not last_video:raise AssertionError('Media did not start')
                max_audio_gap=max(max_audio_gap,loop.time()-last_audio)
                max_video_gap=max(max_video_gap,loop.time()-last_video)
                if loop.time()-last_audio>5 or loop.time()-last_video>5:raise AssertionError('Sustained media gap')
                if disconnected:raise AssertionError('Unexpected disconnect')
        await asyncio.wait_for(received.wait(),10)
        await asyncio.wait_for(video_received.wait(),10)
        print('PASS: actual ICE + DTLS + Opus audio and screen-video frames reached a second participant')
        if duration:print(f'Sustained {duration}s: audio frames={audio_frames}, video frames={video_frames}, max receive gap audio={max_audio_gap:.2f}s video={max_video_gap:.2f}s, unexpected disconnects={len(disconnected)}')
        print('No microphone/screen was captured; no Telegram messages were sent.')
    finally:
        for task in list(tasks):task.cancel()
        if tasks:await asyncio.gather(*list(tasks),return_exceptions=True)
        await publisher.disconnect();await subscriber.disconnect()
        async with api.LiveKitAPI('http://127.0.0.1:7880',values['LIVEKIT_API_KEY'],values['LIVEKIT_API_SECRET']) as client:
            await client.room.delete_room(api.DeleteRoomRequest(room=name))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--public',action='store_true');parser.add_argument('--duration',type=int,default=0)
    args=parser.parse_args()
    try:asyncio.run(main(public=args.public,duration=args.duration))
    except Exception as error:
        print('RTC probe failed ('+type(error).__name__+'); credentials omitted.',file=sys.stderr)
        raise SystemExit(1)
