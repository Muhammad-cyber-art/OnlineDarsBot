import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

from django.conf import settings
from django.core.cache import cache
from django.core import signing
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .models import User


@override_settings(ALLOWED_HOSTS=['testserver'], BOT_INTERNAL_SECRET='access-test',
                   BOT_TOKEN='123:testing', TEACHER_IDS={501}, LOCAL_DEMO_ENABLED=False)
class AccountAccessTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create(username='access-teacher', telegram_id=501,
                                        display_name='Teacher', is_teacher=True)
        self.client = APIClient()

    def bearer(self):
        self.client.credentials(HTTP_AUTHORIZATION='Bearer ' + signing.dumps(
            {'uid': self.user.pk}, salt='session'))

    def test_disabled_account_cannot_use_bot_credentials_or_bearer(self):
        self.user.is_active = False
        self.user.save(update_fields=['is_active'])
        self.client.credentials(HTTP_X_BOT_SECRET='access-test', HTTP_X_TELEGRAM_ID='501')
        self.assertEqual(self.client.post('/api/rooms', {'title': 'Denied'}).status_code, 403)
        self.bearer()
        self.assertEqual(self.client.get('/api/rooms').status_code, 403)

    def test_disabled_account_cannot_receive_desktop_code(self):
        self.user.is_active = False
        self.user.save(update_fields=['is_active'])
        response = self.client.post('/api/internal/identity', {'id': 501},
                                    HTTP_X_BOT_SECRET='access-test')
        self.assertEqual(response.status_code, 403)
        self.assertNotIn('login_code', response.data)

    def test_active_account_can_use_bot_credentials(self):
        self.client.credentials(HTTP_X_BOT_SECRET='access-test', HTTP_X_TELEGRAM_ID='501')
        self.assertEqual(self.client.post('/api/rooms', {'title': 'Allowed'}).status_code, 201)

    def test_bot_credentials_cannot_reuse_demo_identity_when_demo_is_disabled(self):
        self.user.telegram_id = -900000001
        self.user.save(update_fields=['telegram_id'])
        self.client.credentials(HTTP_X_BOT_SECRET='access-test', HTTP_X_TELEGRAM_ID='-900000001')
        self.assertEqual(self.client.get('/api/rooms').status_code, 403)

    def test_disabling_account_invalidates_previously_issued_desktop_code(self):
        cache.set('desktop:previous-code', self.user.pk, 90)
        self.user.is_active = False
        self.user.save(update_fields=['is_active'])
        self.assertEqual(self.client.post('/api/auth/desktop', {'code': 'previous-code'}).status_code, 403)

    def test_disabled_account_cannot_login_with_valid_telegram_signature(self):
        self.user.is_active = False
        self.user.save(update_fields=['is_active'])
        fields = {'auth_date': str(int(time.time())), 'user': json.dumps({'id': 501})}
        secret = hmac.new(b'WebAppData', settings.BOT_TOKEN.encode(), hashlib.sha256).digest()
        fields['hash'] = hmac.new(secret, '\n'.join(f'{k}={v}' for k, v in sorted(fields.items())).encode(), hashlib.sha256).hexdigest()
        self.assertEqual(self.client.post('/api/auth/telegram', {'init_data': urlencode(fields)}).status_code, 403)

    def test_teacher_removal_takes_effect_on_existing_session(self):
        self.bearer()
        self.assertEqual(self.client.post('/api/rooms', {'title': 'Allowed'}).status_code, 201)
        with override_settings(TEACHER_IDS=set()):
            self.assertEqual(self.client.post('/api/rooms', {'title': 'Denied'}).status_code, 403)

    def test_newly_configured_teacher_does_not_need_to_login_again(self):
        self.user.is_teacher = False
        self.user.save(update_fields=['is_teacher'])
        self.bearer()
        self.assertEqual(self.client.post('/api/rooms', {'title': 'Allowed'}).status_code, 201)

    def test_session_profile_uses_current_teacher_configuration(self):
        from .views import session
        with override_settings(TEACHER_IDS=set()):
            self.assertFalse(session(self.user)['user']['is_teacher'])

    def test_disabled_account_cannot_mint_session(self):
        from rest_framework.exceptions import AuthenticationFailed
        from .views import session
        self.user.is_active = False
        with self.assertRaises(AuthenticationFailed):
            session(self.user)

    def test_invalid_desktop_login_code_is_rejected_without_polluting_cache(self):
        for bad in ('', '   ', 'has space', 'x' * 65):
            response = self.client.post('/api/auth/desktop', {'code': bad}, format='json')
            self.assertEqual(response.status_code, 400)
            if bad.strip() and not any(c.isspace() for c in bad):
                self.assertIsNone(cache.get(f'claimed:{bad.strip()}'))

    def test_me_endpoint_reflects_current_teacher_config_and_null_first_name_defaults_safely(self):
        from .views import identity
        created = identity({'id': 502, 'first_name': None})
        self.assertEqual(created.display_name, 'User')
        blank = identity({'id': 503, 'first_name': '   '})
        self.assertEqual(blank.display_name, 'User')
        full = identity({'id': 504, 'first_name': 'Ali', 'last_name': 'Valiyev'})
        self.assertEqual(full.display_name, 'Ali Valiyev')

        self.assertEqual(self.client.get('/api/auth/me').status_code, 403)
        self.bearer()
        with override_settings(TEACHER_IDS=set()):
            res = self.client.get('/api/auth/me')
            self.assertEqual(res.status_code, 200)
            self.assertFalse(res.data['user']['is_teacher'])
        with override_settings(TEACHER_IDS={501}):
            res = self.client.get('/api/auth/me')
            self.assertTrue(res.data['user']['is_teacher'])

    def test_runtime_bot_username_sync_overrides_stale_env_and_resets_when_token_changes(self):
        from .views import current_bot_username, _bot_token_hash
        with override_settings(BOT_TOKEN='111:first', BOT_USERNAME='@old_bot'):
            self.assertEqual(current_bot_username(), 'old_bot')
            self.assertEqual(self.client.post('/api/internal/bot-info', {'username': 'Jamshidaudiochatbot'}).status_code, 403)
            res = self.client.post(
                '/api/internal/bot-info',
                {'username': '@Jamshidaudiochatbot'},
                HTTP_X_BOT_SECRET='access-test',
            )
            self.assertEqual(res.status_code, 200)
            self.assertEqual(current_bot_username(), 'Jamshidaudiochatbot')
        # Changing BOT_USERNAME in env must immediately drop the cached override.
        with override_settings(BOT_TOKEN='111:first', BOT_USERNAME="'@FreshEnvBot'"):
            self.assertEqual(current_bot_username(), 'FreshEnvBot')
        # Legacy cache entries without env_username must never override env BOT_USERNAME.
        with override_settings(BOT_TOKEN='111:first', BOT_USERNAME='Jamshidaudiochatbot'):
            cache.set('runtime:bot_username', {'token_hash': _bot_token_hash(), 'username': 'Jamshid_ibn_tarix_bot'}, 3600)
            self.assertEqual(current_bot_username(), 'Jamshidaudiochatbot')
        with override_settings(BOT_TOKEN='222:second', BOT_USERNAME='fallback_new_bot'):
            self.assertEqual(current_bot_username(), 'fallback_new_bot')
