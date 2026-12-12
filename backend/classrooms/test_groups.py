from unittest.mock import AsyncMock, patch
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from .models import LessonRoom, RoomMembership, TelegramGroup


@override_settings(
    ALLOWED_HOSTS=['testserver'],
    BOT_INTERNAL_SECRET='group-secret',
    BOT_TOKEN='123456:test',
    BOT_USERNAME='lesson_test_bot',
    TEACHER_IDS={701},
)
class BotGroupsTests(TestCase):
    def setUp(self):
        cache.clear()
        User = get_user_model()
        self.teacher = User.objects.create(username='grp-teacher', telegram_id=701, display_name='Teacher', is_teacher=True)
        self.student = User.objects.create(username='grp-student', telegram_id=702, display_name='Student')
        self.room = LessonRoom.objects.create(title='Matematika', teacher=self.teacher)
        RoomMembership.objects.create(room=self.room, user=self.teacher, role='teacher', can_mic=True, can_screen=True, can_camera=True)
        RoomMembership.objects.create(room=self.room, user=self.student, role='student')
        self.client = APIClient()

    def test_internal_group_sync_requires_bot_secret_and_updates_active_and_left_states(self):
        payload = {
            'chat_id': -1001234567890,
            'title': '10-A Sinf',
            'chat_type': 'supergroup',
            'bot_status': 'administrator',
            'actor_telegram_id': 701,
        }
        self.assertEqual(self.client.post('/api/internal/groups/sync', payload, format='json').status_code, 403)
        response = self.client.post(
            '/api/internal/groups/sync',
            payload,
            format='json',
            HTTP_X_BOT_SECRET='group-secret',
        )
        self.assertEqual(response.status_code, 200)
        group = TelegramGroup.objects.get(chat_id=-1001234567890)
        self.assertTrue(group.is_active)
        self.assertEqual(group.bot_status, 'administrator')

        self.room.telegram_chat_id = -1001234567890
        self.room.telegram_chat_title = '10-A Sinf'
        self.room.save(update_fields=['telegram_chat_id', 'telegram_chat_title'])

        leave_response = self.client.post(
            '/api/internal/groups/sync',
            {**payload, 'bot_status': 'left'},
            format='json',
            HTTP_X_BOT_SECRET='group-secret',
        )
        self.assertEqual(leave_response.status_code, 200)
        group.refresh_from_db()
        self.room.refresh_from_db()
        self.assertFalse(group.is_active)
        self.assertIsNone(self.room.telegram_chat_id)

    def test_only_teachers_access_groups_and_can_bind_unbind_sync_invite_and_leave(self):
        TelegramGroup.objects.create(
            chat_id=-100555444,
            title='Fizika guruhi',
            chat_type='supergroup',
            bot_status='administrator',
            is_active=True,
        )
        self.client.force_authenticate(self.student)
        self.assertEqual(self.client.get('/api/groups').status_code, 403)

        anon = APIClient()
        self.assertIn(anon.get('/api/groups').status_code, (401, 403))

        self.client.force_authenticate(self.teacher)
        listing = self.client.get('/api/groups')
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data['groups'][0]['chat_id'], -100555444)

        with patch('classrooms.services.groups.group_details', new_callable=AsyncMock, return_value={'id': -100555444, 'title': 'Fizika guruhi', 'chat_type': 'supergroup'}):
            bound = self.client.post('/api/groups/-100555444/bind', {'room_id': str(self.room.pk)}, format='json')
            self.assertEqual(bound.status_code, 200)
        self.room.refresh_from_db()
        self.assertEqual(self.room.telegram_chat_id, -100555444)

        with patch('classrooms.services.groups.group_details', new_callable=AsyncMock, return_value={'id': -100555444, 'title': 'Fizika guruhi', 'chat_type': 'supergroup'}), \
             patch('classrooms.services.groups.send_group_invite', new_callable=AsyncMock) as send_invite:
            invited = self.client.post('/api/groups/-100555444/send-invite', {'room_id': str(self.room.pk)}, format='json')
            self.assertEqual(invited.status_code, 200)
            send_invite.assert_awaited_once()
            self.assertIn('https://t.me/lesson_test_bot?start=join_1_', send_invite.call_args.args[2])

        with patch('classrooms.services.groups.inspect_group', new_callable=AsyncMock, return_value={
            'chat_id': -100555444,
            'title': 'Fizika yangi nomi',
            'chat_type': 'supergroup',
            'bot_status': 'administrator',
            'is_active': True,
            'actor_is_admin': True,
            'member_count': 28,
        }):
            synced = self.client.post('/api/groups/-100555444/sync', {}, format='json')
            self.assertEqual(synced.status_code, 200)
            self.assertEqual(synced.data['groups'][0]['member_count'], 28)
            self.room.refresh_from_db()
            self.assertEqual(self.room.telegram_chat_title, 'Fizika yangi nomi')

        unbound = self.client.post('/api/groups/-100555444/unbind', {'room_id': str(self.room.pk)}, format='json')
        self.assertEqual(unbound.status_code, 200)
        self.room.refresh_from_db()
        self.assertIsNone(self.room.telegram_chat_id)

        with patch('classrooms.services.groups.inspect_group', new_callable=AsyncMock, return_value={
            'chat_id': -100555444,
            'title': 'Fizika yangi nomi',
            'chat_type': 'supergroup',
            'bot_status': 'administrator',
            'is_active': True,
            'actor_is_admin': True,
            'member_count': 28,
        }), patch('classrooms.services.groups.leave_group', new_callable=AsyncMock, return_value=True) as leave_call:
            left = self.client.post('/api/groups/-100555444/leave', {}, format='json')
            self.assertEqual(left.status_code, 200)
            leave_call.assert_awaited_once_with(-100555444)
        self.assertFalse(TelegramGroup.objects.get(chat_id=-100555444).is_active)

    def test_groups_endpoint_backfills_legacy_bound_room_groups(self):
        LessonRoom.objects.create(
            title='Eski bog‘langan xona',
            teacher=self.teacher,
            telegram_chat_id=-100777888,
            telegram_chat_title='Tarix guruhi',
        )
        self.client.force_authenticate(self.teacher)
        response = self.client.get('/api/groups')
        self.assertEqual(response.status_code, 200)
        ids = [item['chat_id'] for item in response.data['groups']]
        self.assertIn(-100777888, ids)
        self.assertTrue(LessonRoom.objects.filter(telegram_chat_id=-100777888, group__chat_id=-100777888).exists())

    def test_demote_does_not_unkick_removed_member_and_empty_livekit_keys_disable_media(self):
        RoomMembership.objects.filter(room=self.room, user=self.student).update(kicked=True)
        self.client.force_authenticate(self.teacher)
        demote = self.client.post(f'/api/rooms/{self.room.pk}/admins', {'telegram_id': self.student.telegram_id, 'enabled': False}, format='json')
        self.assertEqual(demote.status_code, 403)
        self.assertTrue(RoomMembership.objects.get(room=self.room, user=self.student).kicked)

        with override_settings(LIVEKIT_PUBLIC_URL='wss://rtc.school.test', LIVEKIT_API_KEY='', LIVEKIT_API_SECRET=''):
            room_res = self.client.get(f'/api/rooms/{self.room.pk}', secure=True)
            self.assertFalse(room_res.data['media']['available'])
            self.assertEqual(self.client.post(f'/api/rooms/{self.room.pk}/token', secure=True).status_code, 503)

    @override_settings(TEACHER_IDS={701, 709})
    def test_groups_listing_isolates_other_teachers_private_groups_and_sync_is_not_anon_throttled(self):
        other_teacher = get_user_model().objects.create(
            username='grp-teacher-2', telegram_id=709, display_name='Teacher 2', is_teacher=True
        )
        TelegramGroup.objects.create(
            chat_id=-100111222,
            title='Teacher 1 group',
            chat_type='supergroup',
            bot_status='administrator',
            is_active=True,
            added_by_telegram_id=701,
        )
        TelegramGroup.objects.create(
            chat_id=-100333444,
            title='Teacher 2 group',
            chat_type='supergroup',
            bot_status='administrator',
            is_active=True,
            added_by_telegram_id=709,
        )
        self.client.force_authenticate(self.teacher)
        ids_1 = [g['chat_id'] for g in self.client.get('/api/groups').data['groups']]
        self.assertIn(-100111222, ids_1)
        self.assertNotIn(-100333444, ids_1)

        self.client.force_authenticate(other_teacher)
        ids_2 = [g['chat_id'] for g in self.client.get('/api/groups').data['groups']]
        self.assertIn(-100333444, ids_2)
        self.assertNotIn(-100111222, ids_2)

        anon = APIClient()
        for i in range(32):
            res = anon.post(
                '/api/internal/groups/sync',
                {'chat_id': -100444000 - i, 'title': f'G{i}', 'chat_type': 'group', 'bot_status': 'member'},
                format='json',
                HTTP_X_BOT_SECRET='group-secret',
            )
            self.assertEqual(res.status_code, 200)
