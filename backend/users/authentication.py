import secrets
from django.core import signing
from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
class SessionAuthentication(BaseAuthentication):
    def authenticate(self, request):
        internal = request.headers.get('X-Bot-Secret', '')
        if internal:
            if not settings.BOT_INTERNAL_SECRET or not secrets.compare_digest(internal, settings.BOT_INTERNAL_SECRET):
                raise AuthenticationFailed('Bot authentication failed')
            try:
                user = get_user_model().objects.get(telegram_id=int(request.headers['X-Telegram-ID']), is_active=True)
                if user.telegram_id <= 0 and not settings.LOCAL_DEMO_ENABLED:
                    raise AuthenticationFailed('Local demo sessions are disabled')
                return user, None
            except (KeyError, ValueError, get_user_model().DoesNotExist):
                raise AuthenticationFailed('Unknown Telegram user')
        value = request.headers.get('Authorization', '')
        if not value.startswith('Bearer '):
            return None
        try:
            data = signing.loads(value[7:], salt='session', max_age=8 * 3600)
            user = get_user_model().objects.get(pk=data['uid'], is_active=True)
            if user.telegram_id <= 0 and not settings.LOCAL_DEMO_ENABLED:
                raise AuthenticationFailed('Local demo sessions are disabled')
            return user, None
        except (signing.BadSignature, KeyError, get_user_model().DoesNotExist):
            raise AuthenticationFailed('Session expired')
