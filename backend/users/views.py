import hashlib
import hmac
import json
import re
import secrets
import time
from urllib.parse import parse_qsl
from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.contrib.auth import get_user_model
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework.permissions import AllowAny
def identity(data):
    uid = int(data['id'])
    if not -(2**63) <= uid <= 2**63 - 1:
        raise ValidationError('Invalid Telegram ID')
    if uid <= 0 and not settings.LOCAL_DEMO_ENABLED:
        raise ValidationError('Local demo identities are disabled')
    if get_user_model().objects.filter(telegram_id=uid, is_active=False).exists():
        raise AuthenticationFailed('Account is disabled')
    first_name = str(data.get('first_name') or '').replace('\x00', '').strip()
    last_name = str(data.get('last_name') or '').replace('\x00', '').strip()
    raw_name = ' '.join(part for part in (first_name, last_name) if part)
    user, _ = get_user_model().objects.update_or_create(telegram_id=uid, defaults={
        'username': f'tg_{uid}', 'display_name': (raw_name or 'User')[:150],
        'is_teacher': uid in settings.TEACHER_IDS,
    })
    if not user.is_active:
        raise AuthenticationFailed('Account is disabled')
    return user
def session(user):
    if not user.is_active:
        raise AuthenticationFailed('Account is disabled')
    return {'token': signing.dumps({'uid': user.pk}, salt='session'), 'user': {'id': user.pk, 'name': user.display_name, 'is_teacher': user.can_create_rooms}}
class AuthView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    def post(self, request):
        try:
            pairs = parse_qsl(request.data['init_data'], keep_blank_values=True, strict_parsing=True)
            data = dict(pairs)
            if len(data) != len(pairs):
                raise ValueError()
            received = data.pop('hash')
            secret = hmac.new(b'WebAppData', settings.BOT_TOKEN.encode(), hashlib.sha256).digest()
            expected = hmac.new(secret, '\n'.join(f'{k}={v}' for k, v in sorted(data.items())).encode(), hashlib.sha256).hexdigest()
            if not settings.BOT_TOKEN or not hmac.compare_digest(expected, received) or not -30 <= time.time() - int(data['auth_date']) <= 3600:
                raise ValueError()
            user = identity(json.loads(data['user']))
        except (ValueError, KeyError, TypeError):
            raise AuthenticationFailed('Invalid Telegram initData')
        return Response(session(user))
class BotIdentityView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []
    def post(self, request):
        if not settings.BOT_INTERNAL_SECRET or not secrets.compare_digest(request.headers.get('X-Bot-Secret', ''), settings.BOT_INTERNAL_SECRET):
            raise AuthenticationFailed()
        user = identity(request.data)
        code = secrets.token_urlsafe(24)
        cache.set(f'desktop:{code}', user.pk, 90)
        return Response({'id': user.pk, 'login_code': code})
class DesktopLoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    def post(self, request):
        code = str(request.data.get('code', '')).strip()
        if not code or len(code) > 64 or any(char.isspace() for char in code):
            raise ValidationError('Login code is invalid')
        if not cache.add(f'claimed:{code}', True, 100):
            raise ValidationError('Login code already used')
        uid = cache.get(f'desktop:{code}')
        cache.delete(f'desktop:{code}')
        if not uid:
            raise ValidationError('Login code expired')
        try:
            user = get_user_model().objects.get(pk=uid, is_active=True)
        except get_user_model().DoesNotExist:
            raise AuthenticationFailed('Account is unavailable')
        if user.telegram_id <= 0 and not settings.LOCAL_DEMO_ENABLED:
            raise ValidationError('Local demo login is disabled')
        return Response(session(user))


class MeView(APIView):
    def get(self, request):
        user = request.user
        return Response({'user': {'id': user.pk, 'name': user.display_name, 'is_teacher': user.can_create_rooms}})


def _clean_bot_username(value):
    return str(value or '').strip(" \"'@\t\r\n")


def _bot_token_hash():
    return hashlib.sha256(settings.BOT_TOKEN.encode()).hexdigest()[:16] if settings.BOT_TOKEN else ''


def current_bot_username():
    env_username = _clean_bot_username(settings.BOT_USERNAME)
    entry = cache.get('runtime:bot_username')
    if (
        isinstance(entry, dict)
        and entry.get('token_hash') == _bot_token_hash()
        and 'env_username' in entry
        and entry.get('env_username') == env_username
        and entry.get('username')
    ):
        return _clean_bot_username(entry['username'])
    return env_username


class BotInfoView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    def post(self, request):
        if not settings.BOT_INTERNAL_SECRET or not secrets.compare_digest(request.headers.get('X-Bot-Secret', ''), settings.BOT_INTERNAL_SECRET):
            raise AuthenticationFailed()
        username = _clean_bot_username(request.data.get('username'))
        if not re.fullmatch(r'[A-Za-z0-9_]{3,64}', username):
            raise ValidationError('Invalid bot username')
        cache.set(
            'runtime:bot_username',
            {
                'token_hash': _bot_token_hash(),
                'env_username': _clean_bot_username(settings.BOT_USERNAME),
                'username': username,
            },
            7 * 24 * 3600,
        )
        return Response({'ok': True, 'username': username})
