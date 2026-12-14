"""Room lifecycle operations keep the room identity and all memberships intact."""
import logging
from asgiref.sync import async_to_sync
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied
from ..models import LessonRoom
from ..permissions import membership
from . import activity, livekit

log=logging.getLogger(__name__)

@transaction.atomic
def reopen(room_id,actor):
    room=get_object_or_404(LessonRoom.objects.select_for_update(),pk=room_id)
    membership(room,actor,manage=True)
    changed=room.ended_at is not None
    if changed:
        room.ended_at=None
        room.save(update_fields=['ended_at'])
        activity.changed(room)
    # Invitations revoked at lesson end stay revoked. Existing members need no invitation.
    # LiveKit creates the media room lazily when an authorized participant connects.
    return room,changed

@transaction.atomic
def delete_room(room_id,actor):
    room=get_object_or_404(LessonRoom.objects.select_for_update(),pk=room_id)
    member=membership(room,actor)
    if member.role!='teacher' or room.teacher_id!=actor.pk:
        raise PermissionDenied('Faqat xonani yaratgan o‘qituvchi uni o‘chira oladi.')
    media_closed=True
    try:
        async_to_sync(livekit.close)(room)
    except Exception as exc:
        media_closed=False
        log.warning('LiveKit cleanup failed for deleted room %s (%s)',room.pk,type(exc).__name__)
    deleted_id=str(room.pk)
    room.delete()
    return {'ok':True,'id':deleted_id,'media_closed':media_closed}
