from unittest.mock import AsyncMock, patch
from django.test import SimpleTestCase, override_settings
from .services import media_convert, telegram


class MediaConvertHelpersTests(SimpleTestCase):
    def test_resolve_mode_auto_detects_audio_and_video(self):
        self.assertEqual(media_convert.resolve_mode('auto', {'has_video': False}), 'audio')
        self.assertEqual(media_convert.resolve_mode('auto', {'has_video': True}), 'video')
        self.assertEqual(media_convert.resolve_mode('both', {'has_video': True}), 'both')

    def test_base_stem_sanitizes_filename(self):
        self.assertEqual(media_convert._base_stem('lesson-123/../../weird name!.webm'), 'weirdname')
        self.assertEqual(media_convert._base_stem('!!!'), 'lesson')


@override_settings(BOT_TOKEN='123:test')
class TelegramRecordingSenderTests(SimpleTestCase):
    @patch('classrooms.services.telegram.Bot')
    def test_send_audio_and_video_use_inline_telegram_methods(self, bot_cls):
        from asgiref.sync import async_to_sync

        bot = AsyncMock()
        bot.__aenter__.return_value = bot
        bot.__aexit__.return_value = False
        bot_cls.return_value = bot

        async_to_sync(telegram.send_personal_recording)(
            '/tmp/lesson.mp3', 901, 'Dars audio', 'lesson.mp3',
            kind='audio', duration=42, title='Matematika',
        )
        bot.send_audio.assert_awaited_once()
        self.assertEqual(bot.send_audio.call_args.kwargs['duration'], 42)
        self.assertEqual(bot.send_audio.call_args.kwargs['title'], 'Matematika')

        async_to_sync(telegram.send_personal_recording)(
            '/tmp/lesson.mp4', 901, 'Dars video', 'lesson.mp4',
            kind='video', duration=42, width=1280, height=720,
        )
        bot.send_video.assert_awaited_once()
        self.assertTrue(bot.send_video.call_args.kwargs['supports_streaming'])
        self.assertEqual(bot.send_video.call_args.kwargs['width'], 1280)
        self.assertEqual(bot.send_video.call_args.kwargs['height'], 720)
