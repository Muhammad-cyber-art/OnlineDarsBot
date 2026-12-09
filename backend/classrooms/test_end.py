from datetime import timedelta
from unittest.mock import AsyncMock, patch

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from users.models import User
from .models import LessonRoom, RoomMembership, RoomInvite


@override_settings(ALLOWED_HOSTS=['testserver'])
class EndLessonTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create(username='end-owner', telegram_id=601)
        self.student = User.objects.create(username='end-student', telegram_id=602)
        self.room = LessonRoom.objects.create(title='Lesson', teacher=self.owner)
        RoomMembership.objects.create(room=self.room, user=self.owner, role='teacher')
        RoomMembership.objects.create(room=self.room, user=self.student)
        self.invite = RoomInvite.objects.create(room=self.room, expires_at=timezone.now() + timedelta(hours=1))
        self.client = APIClient()
        self.client.force_authenticate(self.owner)
        self.base = f'/api/rooms/{self.room.pk}'

    @patch('classrooms.services.livekit.close', new_callable=AsyncMock, side_effect=TimeoutError)
    def test_sfu_failure_still_ends_lesson_revokes_invites_and_denies_tokens(self, close):
        with self.assertLogs('classrooms.views', level='WARNING'):
            response = self.client.post(self.base + '/end')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data['media_closed'])
        self.room.refresh_from_db()
        self.invite.refresh_from_db()
        self.assertIsNotNone(self.room.ended_at)
        self.assertFalse(self.invite.active)
        self.assertEqual(self.client.post(self.base + '/token').status_code, 400)

    @patch('classrooms.services.livekit.close', new_callable=AsyncMock)
    def test_repeated_end_retries_media_cleanup_without_changing_end_time(self, close):
        ended = timezone.now() - timedelta(minutes=1)
        self.room.ended_at = ended
        self.room.save(update_fields=['ended_at'])
        response = self.client.post(self.base + '/end')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['media_closed'])
        self.room.refresh_from_db()
        self.assertEqual(self.room.ended_at, ended)
        close.assert_awaited_once()

    @patch('classrooms.services.livekit.close', new_callable=AsyncMock)
    def test_student_cannot_end_lesson_or_trigger_media_cleanup(self, close):
        self.client.force_authenticate(self.student)
        self.assertEqual(self.client.post(self.base + '/end').status_code, 403)
        self.room.refresh_from_db()
        self.assertIsNone(self.room.ended_at)
        close.assert_not_awaited()

    @patch('classrooms.services.livekit.close', new_callable=AsyncMock)
    def test_cleanup_failure_can_be_retried_after_sfu_recovers(self, close):
        close.side_effect = [ConnectionError('offline'), None]
        with self.assertLogs('classrooms.views', level='WARNING'):
            first = self.client.post(self.base + '/end')
        self.assertFalse(first.data['media_closed'])
        self.room.refresh_from_db()
        ended = self.room.ended_at
        second = self.client.post(self.base + '/end')
        self.assertTrue(second.data['media_closed'])
        self.room.refresh_from_db()
        self.assertEqual(self.room.ended_at, ended)
        self.invite.refresh_from_db()
        self.assertFalse(self.invite.active)
