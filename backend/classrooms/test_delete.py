import uuid
from datetime import timedelta
from unittest.mock import AsyncMock, patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from .models import ChatMessage, LessonRoom, RoomInvite, RoomMembership, SpeakingRequest, TelegramGroup


@override_settings(ALLOWED_HOSTS=['testserver'], TEACHER_IDS={701})
class DeleteRoomTests(TestCase):
    def setUp(self):
        cache.clear()
        User = get_user_model()
        self.teacher = User.objects.create(username='del-teacher', telegram_id=701, display_name='Teacher', is_teacher=True)
        self.admin = User.objects.create(username='del-admin', telegram_id=702, display_name='Admin')
        self.student = User.objects.create(username='del-student', telegram_id=703, display_name='Student')
        self.outsider = User.objects.create(username='del-outsider', telegram_id=704, display_name='Outsider')
        self.group = TelegramGroup.objects.create(chat_id=-100777888, title='Test Group', bot_status='administrator')
        self.room = LessonRoom.objects.create(
            title='Deletable Lesson',
            teacher=self.teacher,
            group=self.group,
            telegram_chat_id=self.group.chat_id,
            telegram_chat_title=self.group.title,
        )
        RoomMembership.objects.create(room=self.room, user=self.teacher, role='teacher', can_mic=True, can_screen=True)
        RoomMembership.objects.create(room=self.room, user=self.admin, role='admin', can_mic=True, can_screen=True)
        RoomMembership.objects.create(room=self.room, user=self.student, role='student')
        RoomInvite.objects.create(room=self.room, expires_at=timezone.now() + timedelta(hours=1))
        SpeakingRequest.objects.create(room=self.room, user=self.student)
        ChatMessage.objects.create(room=self.room, sender=self.student, sender_name='Student', client_id=uuid.uuid4(), text='Hi')
        self.client = APIClient()
        self.base = f'/api/rooms/{self.room.pk}'

    @patch('classrooms.services.livekit.close', new_callable=AsyncMock)
    def test_creator_teacher_can_delete_room_and_related_records(self, close):
        self.client.force_authenticate(self.teacher)
        listing = self.client.get('/api/rooms')
        self.assertTrue(listing.data[0]['is_owner'])

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.delete(self.base)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['ok'])
        self.assertTrue(response.data['media_closed'])
        self.assertFalse(LessonRoom.objects.filter(pk=self.room.pk).exists())
        self.assertEqual(RoomMembership.objects.filter(room_id=self.room.pk).count(), 0)
        self.assertEqual(RoomInvite.objects.filter(room_id=self.room.pk).count(), 0)
        self.assertEqual(SpeakingRequest.objects.filter(room_id=self.room.pk).count(), 0)
        self.assertEqual(ChatMessage.objects.filter(room_id=self.room.pk).count(), 0)
        self.assertTrue(TelegramGroup.objects.filter(pk=self.group.pk).exists())
        close.assert_awaited_once()

    @patch('classrooms.services.livekit.close', new_callable=AsyncMock, side_effect=TimeoutError)
    def test_sfu_failure_does_not_block_room_deletion(self, close):
        self.room.ended_at = timezone.now()
        self.room.save(update_fields=['ended_at'])
        self.client.force_authenticate(self.teacher)
        with self.assertLogs('classrooms.services.rooms', level='WARNING'):
            response = self.client.delete(self.base)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data['media_closed'])
        self.assertFalse(LessonRoom.objects.filter(pk=self.room.pk).exists())

    @patch('classrooms.services.livekit.close', new_callable=AsyncMock)
    def test_non_owner_cannot_delete_room(self, close):
        for user in (self.admin, self.student, self.outsider):
            self.client.force_authenticate(user)
            response = self.client.delete(self.base)
            self.assertEqual(response.status_code, 403)
        self.client.force_authenticate(self.admin)
        listing = self.client.get('/api/rooms')
        self.assertFalse(listing.data[0]['is_owner'])
        self.assertTrue(LessonRoom.objects.filter(pk=self.room.pk).exists())
        close.assert_not_awaited()

    def test_unauthenticated_cannot_delete_room(self):
        response = self.client.delete(self.base)
        self.assertIn(response.status_code, (401, 403))
