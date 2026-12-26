from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError
from aiogram.methods import GetChatMember
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from .models import LessonRoom, RoomInvite, RoomMembership, TelegramGroup
from .services import groups, invites, telegram


@override_settings(
    ALLOWED_HOSTS=['testserver'],
    BOT_TOKEN='123456:gate-test',
    BOT_USERNAME='gate_test_bot',
    LIVEKIT_API_KEY='test-key',
    LIVEKIT_API_SECRET='s' * 40,
    LIVEKIT_PUBLIC_URL='wss://rtc.school.test',
    TEACHER_IDS={801},
)
class GroupMembershipGateTests(TestCase):
    def setUp(self):
        cache.clear()
        User = get_user_model()
        self.teacher = User.objects.create(username='gate-teacher', telegram_id=801, display_name='Teacher', is_teacher=True)
        self.student = User.objects.create(username='gate-student', telegram_id=802, display_name='Student')
        self.group = TelegramGroup.objects.create(
            chat_id=-100900111,
            title='11-B Sinf',
            chat_type='supergroup',
            bot_status='administrator',
            is_active=True,
            invite_link='https://t.me/+GroupInvite123',
        )
        self.room = LessonRoom.objects.create(
            title='Informatika',
            teacher=self.teacher,
            group=self.group,
            telegram_chat_id=self.group.chat_id,
            telegram_chat_title=self.group.title,
            require_group_membership=True,
        )
        RoomMembership.objects.create(room=self.room, user=self.teacher, role='teacher', can_mic=True, can_screen=True)
        self.invite = RoomInvite.objects.create(
            room=self.room,
            key_hash=make_password('Gate_KEY'),
            expires_at=timezone.now() + timedelta(hours=2),
        )
        self.client = APIClient()

    def smart_payload(self):
        return invites.serialize(self.invite, self.room)['join_payload']

    def test_unbound_room_and_disabled_gate_remain_backward_compatible(self):
        unbound = LessonRoom.objects.create(title='Open room', teacher=self.teacher)
        RoomMembership.objects.create(room=unbound, user=self.teacher, role='teacher')
        open_invite = RoomInvite.objects.create(room=unbound, key_hash='', expires_at=timezone.now() + timedelta(hours=1))
        self.client.force_authenticate(self.student)
        self.assertEqual(self.client.post('/api/join', {'token': open_invite.token}).status_code, 200)
        self.assertEqual(self.client.post(f'/api/rooms/{unbound.pk}/token', secure=True).status_code, 200)

        self.room.require_group_membership = False
        self.room.save(update_fields=['require_group_membership'])
        self.assertEqual(self.client.post('/api/join', {'payload': self.smart_payload()}).status_code, 200)

    def test_non_member_is_blocked_without_revoking_invite_and_can_retry_after_joining(self):
        self.client.force_authenticate(self.student)
        with patch('classrooms.services.groups.check_group_member', new_callable=AsyncMock, return_value=False) as check:
            denied = self.client.post('/api/join', {'token': self.invite.token, 'key': 'Gate_KEY'})
            self.assertEqual(denied.status_code, 403)
            self.assertEqual(denied.data['code'], 'group_membership_required')
            self.assertEqual(denied.data['group_title'], '11-B Sinf')
            self.assertEqual(denied.data['invite_link'], 'https://t.me/+GroupInvite123')
            self.assertIn('11-B Sinf', denied.data['detail'])
            self.assertFalse(RoomMembership.objects.filter(room=self.room, user=self.student).exists())
            self.invite.refresh_from_db()
            self.assertTrue(self.invite.active)

            # Second attempt within TTL hits Redis cache without calling Telegram API again.
            denied_cached = self.client.post('/api/join', {'token': self.invite.token, 'key': 'Gate_KEY'})
            self.assertEqual(denied_cached.status_code, 403)
            self.assertEqual(check.await_count, 1)

        # Simulate cache expiry after student joins the Telegram group; same key works!
        cache.delete(groups.member_cache_key(self.group.chat_id, self.student.telegram_id))
        with patch('classrooms.services.groups.check_group_member', new_callable=AsyncMock, return_value=True):
            joined = self.client.post('/api/join', {'token': self.invite.token, 'key': 'Gate_KEY'})
            self.assertEqual(joined.status_code, 200)
            self.assertFalse(joined.data['already_member'])

    def test_room_and_livekit_token_endpoints_enforce_membership_independently(self):
        RoomMembership.objects.create(room=self.room, user=self.student, role='student')
        self.client.force_authenticate(self.student)

        with patch('classrooms.services.groups.check_group_member', new_callable=AsyncMock, return_value=False):
            self.assertEqual(self.client.get(f'/api/rooms/{self.room.pk}').status_code, 403)
            self.assertEqual(self.client.get(f'/api/rooms/{self.room.pk}/activity').status_code, 403)
            self.assertEqual(self.client.post(f'/api/rooms/{self.room.pk}/hand', {'raised': True}, format='json').status_code, 403)
            self.assertEqual(self.client.get(f'/api/rooms/{self.room.pk}/chat').status_code, 403)
            token_denied = self.client.post(f'/api/rooms/{self.room.pk}/token', secure=True)
            self.assertEqual(token_denied.status_code, 403)
            self.assertEqual(token_denied.data['code'], 'group_membership_required')

        cache.clear()
        with patch('classrooms.services.groups.check_group_member', new_callable=AsyncMock, return_value=True) as check:
            self.assertEqual(self.client.get(f'/api/rooms/{self.room.pk}').status_code, 200)
            token_ok = self.client.post(f'/api/rooms/{self.room.pk}/token', secure=True)
            self.assertEqual(token_ok.status_code, 200)
            self.assertIn('token', token_ok.data)
            self.assertEqual(check.await_count, 1)

    def test_transient_telegram_errors_return_503_and_do_not_pollute_cache(self):
        RoomMembership.objects.create(room=self.room, user=self.student, role='student')
        self.client.force_authenticate(self.student)
        err = TelegramNetworkError(method=GetChatMember(chat_id=self.group.chat_id, user_id=self.student.telegram_id), message='timeout')
        with patch('classrooms.services.groups.check_group_member', new_callable=AsyncMock, side_effect=err):
            response = self.client.post(f'/api/rooms/{self.room.pk}/token', secure=True)
            self.assertEqual(response.status_code, 503)
        self.assertIsNone(cache.get(groups.member_cache_key(self.group.chat_id, self.student.telegram_id)))

        with patch('classrooms.services.groups.check_group_member', new_callable=AsyncMock, return_value=True):
            self.assertEqual(self.client.post(f'/api/rooms/{self.room.pk}/token', secure=True).status_code, 200)

    def test_check_group_member_status_mapping(self):
        from asgiref.sync import async_to_sync

        def fake_bot(result=None, exc=None):
            bot = MagicMock()
            bot.__aenter__ = AsyncMock(return_value=bot)
            bot.__aexit__ = AsyncMock(return_value=False)
            bot.get_chat_member = AsyncMock(side_effect=exc, return_value=result)
            return bot

        for status in ('creator', 'administrator', 'member'):
            with patch('classrooms.services.telegram.Bot', return_value=fake_bot(SimpleNamespace(status=status))):
                self.assertTrue(async_to_sync(telegram.check_group_member)(self.group.chat_id, 999))

        with patch('classrooms.services.telegram.Bot', return_value=fake_bot(SimpleNamespace(status='restricted', is_member=True))):
            self.assertTrue(async_to_sync(telegram.check_group_member)(self.group.chat_id, 999))

        for member in (
            SimpleNamespace(status='restricted', is_member=False),
            SimpleNamespace(status='left'),
            SimpleNamespace(status='kicked'),
        ):
            with patch('classrooms.services.telegram.Bot', return_value=fake_bot(member)):
                self.assertFalse(async_to_sync(telegram.check_group_member)(self.group.chat_id, 999))

        user_not_found = TelegramBadRequest(method=GetChatMember(chat_id=self.group.chat_id, user_id=999), message='Bad Request: user not found')
        with patch('classrooms.services.telegram.Bot', return_value=fake_bot(exc=user_not_found)):
            self.assertFalse(async_to_sync(telegram.check_group_member)(self.group.chat_id, 999))

        chat_not_found = TelegramBadRequest(method=GetChatMember(chat_id=self.group.chat_id, user_id=999), message='Bad Request: chat not found')
        with patch('classrooms.services.telegram.Bot', return_value=fake_bot(exc=chat_not_found)):
            with self.assertRaises(TelegramBadRequest):
                async_to_sync(telegram.check_group_member)(self.group.chat_id, 999)
