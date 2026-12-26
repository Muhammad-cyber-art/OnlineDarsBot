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


def sync_legacy_floor(room):
    """Keep Room.floor_user aligned with one active floor member for compatibility."""
    first = (
        RoomMembership.objects.filter(room=room, on_floor=True, kicked=False, user__is_active=True)
        .order_by('id')
        .first()
    )
    next_user_id = first.user_id if first else None
    next_granted = bool(first.floor_granted_mic) if first else False
    if room.floor_user_id != next_user_id or room.floor_granted_mic != next_granted:
        room.floor_user_id = next_user_id
        room.floor_granted_mic = next_granted
        room.save(update_fields=['floor_user', 'floor_granted_mic'])


def member_changed(room, member, action):
    # A manual grant owns its lifetime, even if the queue originally granted it.
    if action in ('grant_mic', 'mute', 'promote', 'demote', 'kick'):
        updates = []
        if member.floor_granted_mic:
            member.floor_granted_mic = False
            updates.append('floor_granted_mic')
        if action in ('kick', 'demote', 'mute') and member.on_floor:
            member.on_floor = False
            updates.append('on_floor')
        if updates:
            member.save(update_fields=updates)
        if room.floor_user_id == member.user_id:
            if action in ('kick', 'demote', 'mute'):
                room.floor_user = None
            room.floor_granted_mic = False
            room.save(update_fields=['floor_user', 'floor_granted_mic'])
            if action in ('kick', 'demote', 'mute'):
                sync_legacy_floor(room)
    if action in ('kick', 'promote', 'demote'):
        SpeakingRequest.objects.filter(room=room, user_id=member.user_id).delete()
    changed(room)


def end(room):
    temp_ids = set(
        RoomMembership.objects.filter(room=room, on_floor=True, floor_granted_mic=True, role='student')
        .values_list('user_id', flat=True)
    )
    if room.floor_user_id and room.floor_granted_mic:
        temp_ids.add(room.floor_user_id)
    if temp_ids:
        RoomMembership.objects.filter(room=room, user_id__in=temp_ids, role='student').update(can_mic=False)
    RoomMembership.objects.filter(room=room).filter(on_floor=True).update(on_floor=False, floor_granted_mic=False)
    RoomMembership.objects.filter(room=room, floor_granted_mic=True).update(floor_granted_mic=False)
    SpeakingRequest.objects.filter(room=room).delete()
    room.floor_user = None
    room.floor_granted_mic = False
    room.save(update_fields=['floor_user', 'floor_granted_mic'])
    changed(room)
