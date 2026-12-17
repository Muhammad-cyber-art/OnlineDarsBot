import asyncio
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
from .services import telegram
from users.views import current_bot_username

UPLOAD_SLOTS = threading.BoundedSemaphore(2)


class PersonalRecordingUploadView(APIView):
    """Stream one local recording directly to the requesting user's own Telegram chat."""

    parser_classes = [MultiPartParser]

    def post(self, request):
        if request.user.telegram_id <= 0:
            raise ValidationError('Lokal demo hisobi Telegram’ga fayl yubora olmaydi.')
        if not settings.BOT_TOKEN:
            error = APIException('Telegram bot hali sozlanmagan.')
            error.status_code = 503
            raise error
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
                    room = LessonRoom.objects.filter(pk=room_uuid, memberships__user=request.user, memberships__kicked=False).only('title').first()
                    if room:
                        room_title = room.title
            acquired = UPLOAD_SLOTS.acquire(timeout=2)
            if not acquired:
                error = APIException('Hozir boshqa yozuvlar yuborilmoqda. Birozdan keyin qayta urinib ko‘ring.')
                error.status_code = 503
                raise error
            filename = (getattr(upload, 'name', '') or 'lesson.webm')[:120]
            caption = (f'{room_title}\n{filename}' if room_title else filename)[:1024]
            try:
                async_to_sync(telegram.send_personal_recording)(
                    upload.temporary_file_path(),
                    request.user.telegram_id,
                    caption,
                    filename,
                )
            except (TelegramForbiddenError, TelegramBadRequest):
                raise ValidationError('Telegram botga /start yuboring va bot bloklanmaganini tekshiring.')
            except (TelegramNetworkError, TimeoutError, asyncio.TimeoutError):
                error = APIException('Telegram bilan aloqa uzildi. Qayta urinib ko‘ring.')
                error.status_code = 502
                raise error
            bot_name = current_bot_username()
            return Response({
                'ok': True,
                'bot_link': f'https://t.me/{bot_name}' if bot_name else '',
            })
        finally:
            if acquired:
                UPLOAD_SLOTS.release()
            if upload:
                upload.close()
