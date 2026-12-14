from pathlib import Path
from unittest.mock import AsyncMock, patch

from aiogram.exceptions import TelegramForbiddenError, TelegramNetworkError
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .models import LessonRoom, RoomMembership


@override_settings(ALLOWED_HOSTS=['testserver'], BOT_TOKEN='123:test', BOT_USERNAME='lesson_test_bot')
class PersonalRecordingUploadTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create(username='rec-user', telegram_id=901, display_name='Teacher')
        self.room = LessonRoom.objects.create(title='Math', teacher=self.user)
        RoomMembership.objects.create(room=self.room, user=self.user, role='teacher')
        self.client = APIClient()

    def test_unauthenticated_cannot_upload_recording(self):
        res = self.client.post('/api/recordings/telegram', {'file': SimpleUploadedFile('lesson.webm', b'data')}, format='multipart')
        self.assertIn(res.status_code, (401, 403))

    @patch('classrooms.services.telegram.send_personal_recording', new_callable=AsyncMock)
    def test_sends_recording_only_to_requesting_user_and_removes_temp_file(self, send):
        self.client.force_authenticate(self.user)
        res = self.client.post(
            '/api/recordings/telegram',
            {'file': SimpleUploadedFile('lesson.webm', b'video-bytes'), 'room_id': str(self.room.pk)},
            format='multipart',
        )
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data['ok'])
        self.assertEqual(res.data['bot_link'], 'https://t.me/lesson_test_bot')
        send.assert_awaited_once()
        temp_path, telegram_id, caption, filename = send.call_args.args
        self.assertEqual(telegram_id, 901)
        self.assertIn('Math', caption)
        self.assertEqual(filename, 'lesson.webm')
        self.assertFalse(Path(temp_path).exists())

    @patch('classrooms.services.telegram.send_personal_recording', new_callable=AsyncMock)
    def test_demo_user_cannot_send_recording_to_telegram(self, send):
        self.user.telegram_id = -900000001
        self.user.save(update_fields=['telegram_id'])
        self.client.force_authenticate(self.user)
        res = self.client.post('/api/recordings/telegram', {'file': SimpleUploadedFile('lesson.webm', b'data')}, format='multipart')
        self.assertEqual(res.status_code, 400)
        send.assert_not_awaited()

    @patch('classrooms.services.telegram.send_personal_recording', new_callable=AsyncMock, side_effect=TelegramForbiddenError(method=None, message='blocked'))
    def test_telegram_errors_are_mapped_cleanly_and_cleanup_temp_file(self, send):
        self.client.force_authenticate(self.user)
        res = self.client.post('/api/recordings/telegram', {'file': SimpleUploadedFile('lesson.webm', b'data')}, format='multipart')
        self.assertEqual(res.status_code, 400)
        self.assertFalse(Path(send.call_args.args[0]).exists())

        send.side_effect = TelegramNetworkError(method=None, message='timeout')
        res = self.client.post('/api/recordings/telegram', {'file': SimpleUploadedFile('lesson.webm', b'data')}, format='multipart')
        self.assertEqual(res.status_code, 502)
        self.assertFalse(Path(send.call_args.args[0]).exists())
