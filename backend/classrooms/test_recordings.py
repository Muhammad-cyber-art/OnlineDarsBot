from pathlib import Path
from unittest.mock import AsyncMock, patch

from aiogram.exceptions import TelegramForbiddenError, TelegramNetworkError
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .models import LessonRoom, RoomMembership
from .services import media_convert


def fake_build_media(source_path, filename, mode='auto', out_dir=None, fallback_duration=None):
    target_dir = Path(out_dir)
    resolved = 'audio' if mode in ('auto', 'audio') else mode
    items = []
    if resolved in ('audio', 'both'):
        mp3 = target_dir / 'lesson.mp3'
        mp3.write_bytes(b'mp3-bytes')
        items.append({
            'kind': 'audio',
            'path': str(mp3),
            'filename': 'lesson.mp3',
            'size': 9,
            'duration': fallback_duration or 12,
            'width': None,
            'height': None,
        })
    if resolved in ('video', 'both'):
        mp4 = target_dir / 'lesson.mp4'
        mp4.write_bytes(b'mp4-bytes')
        items.append({
            'kind': 'video',
            'path': str(mp4),
            'filename': 'lesson.mp4',
            'size': 9,
            'duration': fallback_duration or 12,
            'width': 1280,
            'height': 720,
        })
    return resolved, items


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

    def test_invalid_mode_is_rejected(self):
        self.client.force_authenticate(self.user)
        res = self.client.post(
            '/api/recordings/telegram',
            {'file': SimpleUploadedFile('lesson.webm', b'data'), 'mode': 'webp'},
            format='multipart',
        )
        self.assertEqual(res.status_code, 400)

    @patch('classrooms.services.media_convert.build_telegram_media', side_effect=fake_build_media)
    @patch('classrooms.services.telegram.send_personal_recording', new_callable=AsyncMock)
    def test_audio_only_sends_mp3_via_send_audio_metadata(self, send, build):
        self.client.force_authenticate(self.user)
        res = self.client.post(
            '/api/recordings/telegram',
            {'file': SimpleUploadedFile('lesson.webm', b'audio-bytes'), 'room_id': str(self.room.pk), 'mode': 'audio', 'duration_ms': '15000'},
            format='multipart',
        )
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data['ok'])
        self.assertEqual(res.data['mode'], 'audio')
        self.assertEqual(res.data['sent'], [{'kind': 'audio', 'filename': 'lesson.mp3', 'size': 9}])
        self.assertEqual(res.data['bot_link'], 'https://t.me/lesson_test_bot')
        self.assertEqual(build.call_args.kwargs['mode'], 'audio')
        self.assertEqual(build.call_args.kwargs['fallback_duration'], 15)
        send.assert_awaited_once()
        temp_path, telegram_id, caption, filename = send.call_args.args
        self.assertEqual(telegram_id, 901)
        self.assertIn('Math', caption)
        self.assertEqual(filename, 'lesson.mp3')
        self.assertEqual(send.call_args.kwargs['kind'], 'audio')
        self.assertEqual(send.call_args.kwargs['duration'], 15)
        self.assertEqual(send.call_args.kwargs['title'], 'Math')
        self.assertFalse(Path(temp_path).exists())

    @patch('classrooms.services.media_convert.build_telegram_media', side_effect=fake_build_media)
    @patch('classrooms.services.telegram.send_personal_recording', new_callable=AsyncMock)
    def test_video_only_sends_mp4_with_dimensions(self, send, _build):
        self.client.force_authenticate(self.user)
        res = self.client.post(
            '/api/recordings/telegram',
            {'file': SimpleUploadedFile('lesson.webm', b'video-bytes'), 'room_id': str(self.room.pk), 'mode': 'video'},
            format='multipart',
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['mode'], 'video')
        self.assertEqual(res.data['sent'], [{'kind': 'video', 'filename': 'lesson.mp4', 'size': 9}])
        send.assert_awaited_once()
        temp_path, telegram_id, _caption, filename = send.call_args.args
        self.assertEqual(telegram_id, 901)
        self.assertEqual(filename, 'lesson.mp4')
        self.assertEqual(send.call_args.kwargs['kind'], 'video')
        self.assertEqual(send.call_args.kwargs['width'], 1280)
        self.assertEqual(send.call_args.kwargs['height'], 720)
        self.assertFalse(Path(temp_path).exists())

    @patch('classrooms.services.media_convert.build_telegram_media', side_effect=fake_build_media)
    @patch('classrooms.services.telegram.send_personal_recording', new_callable=AsyncMock)
    def test_both_mode_sends_mp3_and_mp4(self, send, _build):
        self.client.force_authenticate(self.user)
        res = self.client.post(
            '/api/recordings/telegram',
            {'file': SimpleUploadedFile('lesson.webm', b'mixed-bytes'), 'room_id': str(self.room.pk), 'mode': 'both'},
            format='multipart',
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['mode'], 'both')
        self.assertEqual([item['kind'] for item in res.data['sent']], ['audio', 'video'])
        self.assertEqual(send.await_count, 2)
        first, second = send.await_args_list
        self.assertEqual(first.kwargs['kind'], 'audio')
        self.assertEqual(first.args[3], 'lesson.mp3')
        self.assertEqual(second.kwargs['kind'], 'video')
        self.assertEqual(second.args[3], 'lesson.mp4')
        self.assertFalse(Path(first.args[0]).exists())
        self.assertFalse(Path(second.args[0]).exists())

    @patch('classrooms.services.media_convert.build_telegram_media', side_effect=media_convert.MediaConversionUnavailable('No FFmpeg'))
    def test_missing_ffmpeg_returns_503(self, _build):
        self.client.force_authenticate(self.user)
        res = self.client.post('/api/recordings/telegram', {'file': SimpleUploadedFile('lesson.webm', b'data')}, format='multipart')
        self.assertEqual(res.status_code, 503)
        self.assertEqual(res.data['code'], 'ffmpeg_unavailable')

    @patch('classrooms.services.media_convert.build_telegram_media', side_effect=media_convert.MediaTooLargeError('Too big'))
    def test_oversized_converted_file_returns_400(self, _build):
        self.client.force_authenticate(self.user)
        res = self.client.post('/api/recordings/telegram', {'file': SimpleUploadedFile('lesson.webm', b'data')}, format='multipart')
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data['code'], 'media_too_large')

    @patch('classrooms.services.telegram.send_personal_recording', new_callable=AsyncMock)
    def test_demo_user_cannot_send_recording_to_telegram(self, send):
        self.user.telegram_id = -900000001
        self.user.save(update_fields=['telegram_id'])
        self.client.force_authenticate(self.user)
        res = self.client.post('/api/recordings/telegram', {'file': SimpleUploadedFile('lesson.webm', b'data')}, format='multipart')
        self.assertEqual(res.status_code, 400)
        send.assert_not_awaited()

    @patch('classrooms.services.media_convert.build_telegram_media', side_effect=fake_build_media)
    @patch('classrooms.services.telegram.send_personal_recording', new_callable=AsyncMock, side_effect=TelegramForbiddenError(method=None, message='blocked'))
    def test_telegram_errors_are_mapped_cleanly_and_cleanup_temp_file(self, send, _build):
        self.client.force_authenticate(self.user)
        res = self.client.post('/api/recordings/telegram', {'file': SimpleUploadedFile('lesson.webm', b'data')}, format='multipart')
        self.assertEqual(res.status_code, 400)
        self.assertFalse(Path(send.call_args.args[0]).exists())

        send.side_effect = TelegramNetworkError(method=None, message='timeout')
        res = self.client.post('/api/recordings/telegram', {'file': SimpleUploadedFile('lesson.webm', b'data')}, format='multipart')
        self.assertEqual(res.status_code, 502)
        self.assertFalse(Path(send.call_args.args[0]).exists())

    @patch('classrooms.services.media_convert.build_telegram_media', side_effect=fake_build_media)
    @patch('classrooms.services.telegram.send_personal_recording', new_callable=AsyncMock)
    def test_partial_failure_in_both_mode_reports_sent_audio(self, send, _build):
        send.side_effect = [None, TelegramNetworkError(method=None, message='timeout')]
        self.client.force_authenticate(self.user)
        res = self.client.post('/api/recordings/telegram', {'file': SimpleUploadedFile('lesson.webm', b'data'), 'mode': 'both'}, format='multipart')
        self.assertEqual(res.status_code, 502)
        self.assertEqual(len(res.data['sent']), 1)
        self.assertEqual(res.data['sent'][0]['kind'], 'audio')
        self.assertIn('Audio yuborildi', res.data['detail'])
