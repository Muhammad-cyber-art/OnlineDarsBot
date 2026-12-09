"""Persistent room interaction state; only the server can publish invalidations."""
import asyncio
import json
import logging
from asgiref.sync import async_to_sync
from django.conf import settings
from django.db import transaction
from livekit import api
from ..models import RoomMembership, SpeakingRequest

TOPIC = 'classroom.activity.v1'
log = logging.getLogger(__name__)


async def publish(room_name, version):
    async with api.LiveKitAPI(settings.LIVEKIT_URL, settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET) as client:
        await asyncio.wait_for(client.room.send_data(api.SendDataRequest(
            room=room_name, data=json.dumps({'version': version}).encode(),
            kind=api.DataPacket.RELIABLE, topic=TOPIC)), timeout=2)


def notify(room_name, version):
    if not settings.LIVEKIT_API_KEY or not settings.LIVEKIT_API_SECRET:
        return
    try:
        async_to_sync(publish)(room_name, version)
    except api.TwirpError as exc:
        if exc.code != 'not_found':
            log.warning('Room activity signal unavailable (%s)', type(exc).__name__)
    except Exception as exc:
        # Persistence does not depend on the SFU. HTTP reconciliation recovers
        # missed events. Never broadcast message text or authentication data.
        log.warning('Room activity signal unavailable (%s)', type(exc).__name__)


def changed(room):
    """Call while holding the room row lock, inside its transaction."""
    room.interaction_version += 1
    room.save(update_fields=['interaction_version'])
    transaction.on_commit(lambda name=room.livekit_name, version=room.interaction_version: notify(name, version))


def member_changed(room, member, action):
    # A manual grant owns its lifetime, even if the queue originally granted it.
    if room.floor_user_id == member.user_id and action in ('grant_mic', 'mute', 'promote', 'demote', 'kick'):
        room.floor_granted_mic = False
        if action in ('kick', 'demote', 'mute'):
            room.floor_user = None
        room.save(update_fields=['floor_user', 'floor_granted_mic'])
    if action in ('kick', 'promote', 'demote'):
        SpeakingRequest.objects.filter(room=room, user_id=member.user_id).delete()
    changed(room)


def end(room):
    if room.floor_user_id and room.floor_granted_mic:
        RoomMembership.objects.filter(room=room, user_id=room.floor_user_id, role='student').update(can_mic=False)
    SpeakingRequest.objects.filter(room=room).delete()
    room.floor_user = None
    room.floor_granted_mic = False
    room.save(update_fields=['floor_user', 'floor_granted_mic'])
    changed(room)
