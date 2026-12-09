from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied, ValidationError
from ..models import LessonRoom, RoomMembership
from ..permissions import membership
from .livekit import sync_member
from . import activity

@transaction.atomic
def assign_admin(room_id, actor, telegram_id, enabled):
    room = get_object_or_404(LessonRoom.objects.select_for_update(), pk=room_id)
    if membership(room, actor).role != 'teacher':
        raise PermissionDenied('Only the room teacher assigns administrators')
    if room.ended_at:
        raise ValidationError('Lesson has ended')
    user = get_object_or_404(get_user_model(), telegram_id=telegram_id, is_active=True)
    if user.pk == room.teacher_id:
        raise PermissionDenied('Teacher role is protected')
    member, created = RoomMembership.objects.get_or_create(room=room, user=user)
    if not enabled and member.kicked:
        raise PermissionDenied('Member removed')
    member.room = room
    member.user = user
    member.role = 'admin' if enabled else 'student'
    member.can_mic = member.can_screen = member.can_camera = enabled
    if enabled:
        member.kicked = False
    async_to_sync(sync_member)(member)
    member.save()
    activity.member_changed(room, member, 'promote' if enabled else 'demote')
    return member
