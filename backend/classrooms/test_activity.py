import uuid
from unittest.mock import AsyncMock, patch
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from users.models import User
from .models import LessonRoom, RoomMembership, SpeakingRequest, ChatMessage


@override_settings(ALLOWED_HOSTS=['testserver'], BOT_INTERNAL_SECRET='test')
class ActivityTests(TestCase):
    def setUp(self):
        cache.clear()
        self.teacher = User.objects.create(username='activity-teacher', telegram_id=1001, display_name='Teacher')
        self.student = User.objects.create(username='activity-student', telegram_id=1002, display_name='Aziza')
        self.other = User.objects.create(username='activity-other', telegram_id=1003, display_name='Sardor')
        self.outsider = User.objects.create(username='activity-outside', telegram_id=1004)
        self.room = LessonRoom.objects.create(teacher=self.teacher, title='Activities')
        self.owner = RoomMembership.objects.create(room=self.room, user=self.teacher, role='teacher', can_mic=True)
        self.member = RoomMembership.objects.create(room=self.room, user=self.student)
        RoomMembership.objects.create(room=self.room, user=self.other)
        self.client = APIClient()
        self.client.force_authenticate(self.student)
        self.base = f'/api/rooms/{self.room.pk}'

    def post(self, path, data):
        return self.client.post(self.base + path, data, format='json')

    def raise_hand(self, user=None):
        self.client.force_authenticate(user or self.student)
        return self.post('/hand', {'raised': True})

    def moderate(self, action, **data):
        self.client.force_authenticate(self.teacher)
        if action == 'finish' and 'user_id' not in data:
            data['user_id'] = LessonRoom.objects.get(pk=self.room.pk).floor_user_id
        return self.post('/queue', {'action': action, **data})

    def message(self, text='Hello', client_id=None):
        return self.post('/chat', {'text': text, 'client_id': client_id or str(uuid.uuid4())})

    def test_raise_is_idempotent_lower_and_reraise_goes_to_end(self):
        self.assertEqual(self.raise_hand().data['my_position'], 1)
        self.assertEqual(self.raise_hand().data['my_position'], 1)
        self.assertEqual(SpeakingRequest.objects.count(), 1)
        self.assertEqual(self.raise_hand(self.other).data['my_position'], 2)
        self.client.force_authenticate(self.student)
        self.assertIsNone(self.post('/hand', {'raised': False}).data['my_position'])
        self.assertEqual(self.raise_hand().data['my_position'], 2)

    def test_outsiders_kicked_and_anonymous_cannot_read_or_write(self):
        self.member.kicked = True
        self.member.save()
        for user in (self.student, self.outsider, None):
            self.client = APIClient()
            if user:
                self.client.force_authenticate(user)
            self.assertEqual(self.client.get(self.base + '/activity').status_code, 403)
            self.assertEqual(self.raise_or_post(user).status_code, 403)
            self.assertEqual(self.message().status_code, 403)

    def raise_or_post(self, user):
        return self.post('/hand', {'raised': True})

    def test_student_cannot_manage_queue_teacher_does_not_raise(self):
        self.assertEqual(self.post('/queue', {'action': 'next'}).status_code, 403)
        self.assertEqual(self.raise_hand(self.teacher).status_code, 403)

    @patch('classrooms.activity.livekit.sync_member', new_callable=AsyncMock)
    def test_next_is_fifo_and_requires_explicit_finish(self, sync):
        self.raise_hand()
        self.raise_hand(self.other)
        response = self.moderate('next')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['floor']['user_id'], self.student.pk)
        self.member.refresh_from_db()
        self.assertTrue(self.member.can_mic)
        self.assertEqual(self.moderate('next').status_code, 400)
        self.assertEqual(self.raise_hand().status_code, 400)
        self.assertEqual(self.moderate('finish').status_code, 200)
        self.member.refresh_from_db()
        self.assertFalse(self.member.can_mic)
        self.assertEqual(self.moderate('next').data['floor']['user_id'], self.other.pk)

    @patch('classrooms.activity.livekit.sync_member', new_callable=AsyncMock)
    def test_finishing_does_not_revoke_existing_microphone_permission(self, sync):
        self.member.can_mic = True
        self.member.save()
        self.raise_hand()
        self.moderate('next')
        self.moderate('finish')
        self.member.refresh_from_db()
        self.assertTrue(self.member.can_mic)
        sync.assert_not_awaited()

    @patch('classrooms.activity.livekit.sync_member', new_callable=AsyncMock, side_effect=TimeoutError)
    def test_media_failure_does_not_consume_queue_or_persist_permission(self, sync):
        self.raise_hand()
        self.assertEqual(self.moderate('next').status_code, 503)
        self.member.refresh_from_db()
        self.room.refresh_from_db()
        self.assertFalse(self.member.can_mic)
        self.assertIsNone(self.room.floor_user_id)
        self.assertEqual(SpeakingRequest.objects.count(), 1)

    def test_inactive_and_removed_users_are_skipped_in_fifo(self):
        self.raise_hand()
        self.raise_hand(self.other)
        self.member.kicked = True
        self.member.save()
        response = self.client.get(self.base + '/activity')
        self.assertEqual([item['user_id'] for item in response.data['queue']], [self.other.pk])

    def test_chat_idempotency_validation_and_sender_identity(self):
        identifier = str(uuid.uuid4())
        first = self.message('  Hello  ', identifier)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.data['message']['name'], 'Aziza')
        self.assertEqual(self.message('Hello', identifier).status_code, 200)
        self.assertEqual(self.message('Different', identifier).status_code, 400)
        self.assertEqual(ChatMessage.objects.count(), 1)
        for text in ('', '   ', 'a' * 2001, 'bad\x00text'):
            self.assertEqual(self.message(text).status_code, 400)

    def test_read_cursor_is_per_user_monotonic_and_room_scoped(self):
        first = self.message().data['message']['id']
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(self.base + '/activity').data['unread_count'], 1)
        self.assertEqual(self.post('/chat/read', {'through_id': first}).status_code, 200)
        self.assertEqual(self.post('/chat/read', {'through_id': 0}).data['last_read_id'], first)
        self.assertEqual(self.client.get(self.base + '/activity').data['unread_count'], 0)
        foreign = LessonRoom.objects.create(teacher=self.teacher, title='Other room')
        msg = ChatMessage.objects.create(room=foreign, sender=self.teacher, sender_name='Teacher', client_id=uuid.uuid4(), text='Private')
        self.assertEqual(self.post('/chat/read', {'through_id': msg.pk}).status_code, 400)
        self.assertEqual(self.client.get(self.base + '/activity').data['latest_id'], first)

    def test_message_history_pages_are_bounded_and_in_chronological_order(self):
        ChatMessage.objects.bulk_create([ChatMessage(room=self.room, sender=self.teacher, sender_name='Teacher', client_id=uuid.uuid4(), text=str(i)) for i in range(60)])
        state = self.client.get(self.base + '/activity').data
        self.assertEqual(len(state['messages']), 50)
        self.assertTrue(state['has_more'])
        before = state['messages'][0]['id']
        previous = self.client.get(self.base + '/chat', {'before': before}).data
        self.assertEqual(len(previous['messages']), 10)
        self.assertFalse(previous['has_more'])
        self.assertLess(previous['messages'][-1]['id'], before)

    def test_ended_room_keeps_history_but_rejects_new_interactions(self):
        self.message()
        self.room.ended_at = timezone.now()
        self.room.save()
        self.assertEqual(self.client.get(self.base + '/activity').status_code, 200)
        self.assertEqual(self.raise_hand().status_code, 400)
        self.assertEqual(self.message().status_code, 400)
        self.assertEqual(self.moderate('next').status_code, 400)

    def test_chat_is_rate_limited(self):
        for _ in range(20):
            self.assertEqual(self.message().status_code, 201)
        self.assertEqual(self.message().status_code, 429)

    @patch('classrooms.activity.livekit.sync_member', new_callable=AsyncMock)
    def test_stale_finish_cannot_take_away_next_speakers_turn(self, sync):
        self.raise_hand()
        self.raise_hand(self.other)
        self.moderate('next')
        self.moderate('finish', user_id=self.student.pk)
        self.moderate('next')
        self.assertEqual(self.moderate('finish', user_id=self.student.pk).status_code, 400)
        self.room.refresh_from_db()
        self.assertEqual(self.room.floor_user_id, self.other.pk)

    def test_unread_counts_exclude_own_messages(self):
        self.message()
        self.assertEqual(self.client.get(self.base + '/activity').data['unread_count'], 0)

    @patch('classrooms.services.activity.notify')
    def test_realtime_signal_is_scheduled_only_after_committed_changes(self, notify):
        with self.captureOnCommitCallbacks(execute=True):
            self.raise_hand()
        notify.assert_called_once()
        with self.captureOnCommitCallbacks(execute=True):
            self.raise_hand()
        notify.assert_called_once()

    @patch('classrooms.activity.MAX_MESSAGES', 3)
    def test_retention_is_bounded_per_room(self):
        for i in range(5):
            self.message(str(i))
        self.assertEqual(list(self.room.chat_messages.order_by('id').values_list('text', flat=True)), ['2', '3', '4'])

    @patch('classrooms.services.livekit.sync_member', new_callable=AsyncMock)
    def test_kick_removes_hand_and_manual_grant_is_not_revoked_on_finish(self, sync):
        self.raise_hand()
        self.moderate('next')
        self.post(f'/members/{self.student.pk}', {'action': 'grant_mic'})
        self.moderate('finish')
        self.member.refresh_from_db()
        self.assertTrue(self.member.can_mic)
        self.raise_hand()
        self.client.force_authenticate(self.teacher)
        self.assertEqual(self.post(f'/members/{self.student.pk}', {'action': 'kick'}).status_code, 200)
        self.assertFalse(SpeakingRequest.objects.filter(user=self.student).exists())

    @patch('classrooms.services.livekit.sync_member', new_callable=AsyncMock)
    @patch('classrooms.services.livekit.close', new_callable=AsyncMock)
    def test_end_clears_queue_and_temporary_grants_and_reopen_does_not_restore_them(self, close, sync):
        self.raise_hand()
        self.moderate('next')
        self.raise_hand(self.other)
        self.client.force_authenticate(self.teacher)
        self.assertEqual(self.post('/end', {}).status_code, 200)
        self.member.refresh_from_db()
        self.assertFalse(self.member.can_mic)
        self.assertEqual(SpeakingRequest.objects.count(), 0)
        self.assertEqual(self.post('/reopen', {}).status_code, 200)
        self.assertIsNone(self.client.get(self.base + '/activity').data['floor'])

    @patch('classrooms.services.livekit.sync_members', new_callable=AsyncMock)
    @patch('classrooms.services.livekit.sync_member', new_callable=AsyncMock)
    def test_mute_all_mutes_students_clears_floor_and_rolls_back_on_sfu_error(self, sync_one, sync_many):
        self.raise_hand()
        self.moderate('next')
        RoomMembership.objects.filter(room=self.room, user=self.other).update(can_mic=True)
        self.client.force_authenticate(self.student)
        self.assertEqual(self.post('/mute-all', {}).status_code, 403)

        self.client.force_authenticate(self.teacher)
        sync_many.side_effect = RuntimeError('sfu down')
        with self.assertRaises(RuntimeError):
            self.post('/mute-all', {})
        self.member.refresh_from_db()
        self.assertTrue(self.member.can_mic)

        sync_many.side_effect = None
        response = self.post('/mute-all', {})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['muted'], 2)
        self.member.refresh_from_db()
        self.owner.refresh_from_db()
        self.assertFalse(self.member.can_mic)
        self.assertTrue(self.owner.can_mic)
        self.assertFalse(RoomMembership.objects.get(room=self.room, user=self.other).can_mic)
        self.assertIsNone(LessonRoom.objects.get(pk=self.room.pk).floor_user_id)

    def test_activity_since_version_skips_full_snapshot_until_room_changes(self):
        self.message('Salom')
        self.client.force_authenticate(self.other)
        initial = self.client.get(self.base + '/activity').data
        version = initial['version']
        self.assertEqual(initial['unread_count'], 1)
        self.assertIn('messages', initial)

        same = self.client.get(self.base + f'/activity?since_version={version}').data
        self.assertTrue(same['unchanged'])
        self.assertEqual(same['version'], version)
        self.assertEqual(same['unread_count'], 1)
        self.assertNotIn('messages', same)

        self.post('/chat/read', {'through_id': initial['latest_id']})
        read_same = self.client.get(self.base + f'/activity?since_version={version}').data
        self.assertTrue(read_same['unchanged'])
        self.assertEqual(read_same['unread_count'], 0)

        self.raise_hand(self.other)
        changed = self.client.get(self.base + f'/activity?since_version={version}').data
        self.assertNotIn('unchanged', changed)
        self.assertGreater(changed['version'], version)
        self.assertEqual(len(changed['queue']), 1)

    @patch('classrooms.activity.livekit.sync_member', new_callable=AsyncMock)
    def test_parallel_speakers_grant_does_not_mute_previous_speaker_and_finish_is_scoped(self, sync):
        third = User.objects.create(username='activity-third', telegram_id=1005, display_name='Jasur')
        RoomMembership.objects.create(room=self.room, user=third)

        self.raise_hand(self.student)
        self.raise_hand(self.other)
        self.raise_hand(third)

        # Grant floor to all three students concurrently without closing earlier mics.
        r1 = self.moderate('grant', user_id=self.student.pk)
        r2 = self.moderate('grant', user_id=self.other.pk)
        r3 = self.moderate('grant', user_id=third.pk)
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r3.status_code, 200)
        self.assertEqual(len(r3.data['speakers']), 3)
        for user in (self.student, self.other, third):
            member = RoomMembership.objects.get(room=self.room, user=user)
            self.assertTrue(member.can_mic)
            self.assertTrue(member.on_floor)

        # Finishing the second speaker must leave the first and third microphones active.
        done = self.moderate('finish', user_id=self.other.pk)
        self.assertEqual(done.status_code, 200)
        self.assertTrue(RoomMembership.objects.get(room=self.room, user=self.student).can_mic)
        self.assertFalse(RoomMembership.objects.get(room=self.room, user=self.other).can_mic)
        self.assertTrue(RoomMembership.objects.get(room=self.room, user=third).can_mic)
        self.assertEqual({s['user_id'] for s in done.data['speakers']}, {self.student.pk, third.pk})
