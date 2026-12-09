import asyncio
import json
from datetime import timedelta
from django.conf import settings
from livekit import api
def camera_allowed(member):
    return member.role in ('teacher','admin') and getattr(member,'can_camera',False)

def sources(member):
    privileged = member.role in ('teacher', 'admin')
    return (['microphone'] if member.can_mic else []) + (['screen_share', 'screen_share_audio'] if member.can_screen else []) + (['camera'] if camera_allowed(member) else [])
def metadata(member):
    return json.dumps({'role': member.role, 'can_mic': member.can_mic, 'can_screen': member.can_screen, 'can_camera': camera_allowed(member)})
def token(member):
    return api.AccessToken(settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET).with_identity(str(member.user_id)).with_name(member.user.display_name).with_metadata(metadata(member)).with_ttl(timedelta(seconds=60)).with_grants(api.VideoGrants(room_join=True, room=member.room.livekit_name, can_subscribe=True, can_publish=bool(sources(member)), can_publish_sources=sources(member), can_publish_data=False, can_update_own_metadata=False)).to_jwt()
async def _apply_member(client, member, kick=False):
    try:
        if kick:
            await client.room.remove_participant(api.RoomParticipantIdentity(room=member.room.livekit_name, identity=str(member.user_id)))
        else:
            names = {'microphone': api.TrackSource.MICROPHONE, 'screen_share': api.TrackSource.SCREEN_SHARE, 'screen_share_audio': api.TrackSource.SCREEN_SHARE_AUDIO, 'camera': api.TrackSource.CAMERA}
            await client.room.update_participant(api.UpdateParticipantRequest(room=member.room.livekit_name, identity=str(member.user_id), metadata=metadata(member), permission=api.ParticipantPermission(can_subscribe=True, can_publish=bool(sources(member)), can_publish_sources=[names[s] for s in sources(member)], can_publish_data=False, can_update_metadata=False)))
    except api.TwirpError as exc:
        if exc.code != 'not_found':
            raise
async def sync_member(member, kick=False):
    async with api.LiveKitAPI(settings.LIVEKIT_URL, settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET) as client:
        await _apply_member(client, member, kick=kick)
async def sync_members(members, kick=False):
    if not members:
        return
    async with api.LiveKitAPI(settings.LIVEKIT_URL, settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET) as client:
        await asyncio.gather(*(_apply_member(client, member, kick=kick) for member in members))
async def close(room):
    async with api.LiveKitAPI(settings.LIVEKIT_URL, settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET) as client:
        try:
            await client.room.delete_room(api.DeleteRoomRequest(room=room.livekit_name))
        except api.TwirpError as exc:
            if exc.code != 'not_found':
                raise
