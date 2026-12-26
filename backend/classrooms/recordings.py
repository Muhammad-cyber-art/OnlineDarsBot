import asyncio
import tempfile
import threading
import uuid
from asgiref.sync import async_to_sync
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramNetworkError
from django.conf import settings
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import LessonRoom
from .services import media_convert, telegram
from users.views import current_bot_username

# Limit concurrent FFmpeg conversions so bounded container memory stays safe.
UPLOAD_SLOTS = threading.BoundedSemaphore(1)


def _api_error(detail, status_code, extra=None):
    payload = {'detail': detail}
    if extra:
        payload.update(extra)
    error = APIException(payload)
    error.status_code = status_code
    return error


class PersonalRecordingUploadView(APIView):
    """Convert one local recording to MP3/MP4 via FFmpeg and send to the user's bot chat."""

    parser_classes = [MultiPartParser]

    def post(self, request):
        if request.user.telegram_id <= 0:
            raise ValidationError('Lokal demo hisobi Telegram’ga fayl yubora olmaydi.')
        if not settings.BOT_TOKEN:
            raise _api_error('Telegram bot hali sozlanmagan.', 503)
        mode = str(request.data.get('mode') or 'auto').strip().lower()
        if mode not in media_convert.VALID_MODES:
            raise ValidationError('Noto‘g‘ri yozuv turi. audio, video, both yoki auto bo‘lishi kerak.')
        duration_sec = None
        raw_duration = request.data.get('duration_ms')
        if raw_duration is not None and str(raw_duration).strip() != '':
            try:
                ms = int(float(raw_duration))
                if ms > 0:
                    duration_sec = max(1, int(round(ms / 1000)))
            except (TypeError, ValueError):
                raise ValidationError('Yozuv davomiyligi noto‘g‘ri.')

        upload = None
        acquired = False
        try:
            upload = request.FILES.get('file')
            if not upload or not 0 < upload.size <= settings.MAX_UPLOAD_BYTES:
                raise ValidationError('45 MiB gacha bo‘lgan yozuv faylini tanlang.')
            room_id = str(request.data.get('room_id') or '').strip()
            room_title = ''
            if room_id:
                try:
                    room_uuid = uuid.UUID(room_id)
                except ValueError:
                    room_uuid = None
                if room_uuid:
                    room = LessonRoom.objects.filter(
                        pk=room_uuid,
                        memberships__user=request.user,
                        memberships__kicked=False,
                    ).only('title').first()
                    if room:
                        room_title = room.title
            acquired = UPLOAD_SLOTS.acquire(timeout=2)
            if not acquired:
                raise _api_error(
                    'Hozir boshqa yozuv qayta ishlanmoqda. Birozdan keyin qayta urinib ko‘ring.',
                    503,
                )
            filename = (getattr(upload, 'name', '') or 'lesson.webm')[:120]
            with tempfile.TemporaryDirectory(prefix='lesson-media-') as out_dir:
                try:
                    effective_mode, items = media_convert.build_telegram_media(
                        upload.temporary_file_path(),
                        filename,
                        mode=mode,
                        out_dir=out_dir,
                        fallback_duration=duration_sec,
                    )
                except media_convert.MediaConversionUnavailable as exc:
                    raise _api_error(str(exc), 503, {'code': 'ffmpeg_unavailable'})
                except media_convert.MediaTooLargeError as exc:
                    raise ValidationError({'detail': str(exc), 'code': 'media_too_large'})
                except media_convert.MediaConversionError as exc:
                    raise _api_error(str(exc), 422, {'code': 'conversion_failed'})

                sent = []
                for item in items:
                    label = 'Audio (MP3)' if item['kind'] == 'audio' else 'Video (MP4)'
                    caption = (f'{room_title} · {label}\n{item["filename"]}' if room_title else f'{label}\n{item["filename"]}')[:1024]
                    title = (room_title or item['filename'])[:64] if item['kind'] == 'audio' else None
                    try:
                        async_to_sync(telegram.send_personal_recording)(
                            item['path'],
                            request.user.telegram_id,
                            caption,
                            item['filename'],
                            kind=item['kind'],
                            duration=item.get('duration'),
                            title=title,
                            width=item.get('width'),
                            height=item.get('height'),
                        )
                    except (TelegramForbiddenError, TelegramBadRequest):
                        message = 'Telegram botga /start yuboring va bot bloklanmaganini tekshiring.'
                        if sent:
                            message = f'Audio yuborildi, ammo {label} yuborilmadi. ' + message
                        raise ValidationError({'detail': message, 'sent': sent})
                    except (TelegramNetworkError, TimeoutError, asyncio.TimeoutError):
                        message = 'Telegram bilan aloqa uzildi. Qayta urinib ko‘ring.'
                        if sent:
                            message = f'Audio yuborildi, ammo {label} yuborilmadi. ' + message
                        raise _api_error(message, 502, {'sent': sent})
                    sent.append({
                        'kind': item['kind'],
                        'filename': item['filename'],
                        'size': item['size'],
                    })

            bot_name = current_bot_username()
            return Response({
                'ok': True,
                'mode': effective_mode,
                'sent': sent,
                'bot_link': f'https://t.me/{bot_name}' if bot_name else '',
            })
        finally:
            if acquired:
                UPLOAD_SLOTS.release()
            if upload:
                upload.close()
