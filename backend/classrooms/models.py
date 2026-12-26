import secrets
import uuid
from django.conf import settings
from django.db import models
def invite_token():
    return secrets.token_urlsafe(24)
class LessonRoom(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=160)
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='owned_rooms')
    group = models.ForeignKey('TelegramGroup', null=True, blank=True, on_delete=models.SET_NULL, related_name='rooms')
    require_group_membership = models.BooleanField(default=True)
    telegram_chat_id = models.BigIntegerField(null=True, blank=True)
    telegram_chat_title = models.CharField(max_length=255, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    interaction_version = models.PositiveBigIntegerField(default=0)
    floor_user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    floor_granted_mic = models.BooleanField(default=False)
    @property
    def livekit_name(self):
        return f'lesson-{self.pk}'
class RoomMembership(models.Model):
    room = models.ForeignKey(LessonRoom, on_delete=models.CASCADE, related_name='memberships')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    role = models.CharField(max_length=7, choices=[('teacher', 'Teacher'), ('admin', 'Admin'), ('student', 'Student')], default='student')
    can_mic = models.BooleanField(default=False)
    can_screen = models.BooleanField(default=False)
    can_camera = models.BooleanField(default=False)
    kicked = models.BooleanField(default=False)
    on_floor = models.BooleanField(default=False)
    floor_granted_mic = models.BooleanField(default=False)
    last_read_message_id = models.PositiveBigIntegerField(default=0)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['room', 'user'], name='unique_room_user')]
class RoomInvite(models.Model):
    room = models.ForeignKey(LessonRoom, on_delete=models.CASCADE, related_name='invites')
    token = models.CharField(max_length=40, unique=True, default=invite_token)
    key_hash = models.CharField(max_length=128, blank=True)
    expires_at = models.DateTimeField(db_index=True)
    active = models.BooleanField(default=True)


class SpeakingRequest(models.Model):
    room = models.ForeignKey(LessonRoom, on_delete=models.CASCADE, related_name='speaking_requests')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['room', 'user'], name='unique_room_hand')]
        indexes = [models.Index(fields=['room', 'id'], name='room_hand_order')]


class ChatMessage(models.Model):
    room = models.ForeignKey(LessonRoom, on_delete=models.CASCADE, related_name='chat_messages')
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    sender_name = models.CharField(max_length=150)
    client_id = models.UUIDField()
    text = models.CharField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['room', 'sender', 'client_id'], name='unique_chat_submission')]
        indexes = [models.Index(fields=['room', 'id'], name='room_chat_order')]


class TelegramGroup(models.Model):
    chat_id = models.BigIntegerField(unique=True)
    title = models.CharField(max_length=255, blank=True)
    chat_type = models.CharField(max_length=20, default='group')
    bot_status = models.CharField(max_length=20, default='member')
    is_active = models.BooleanField(default=True)
    invite_link = models.CharField(max_length=255, blank=True)
    added_by_telegram_id = models.BigIntegerField(null=True, blank=True)
    member_count = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
