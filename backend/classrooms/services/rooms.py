"""Room lifecycle operations keep the room identity and all memberships intact."""
from django.db import transaction
from django.shortcuts import get_object_or_404
from ..models import LessonRoom
from ..permissions import membership
from . import activity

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
