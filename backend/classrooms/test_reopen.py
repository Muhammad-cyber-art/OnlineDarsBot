from datetime import timedelta
from unittest.mock import AsyncMock,patch
from django.test import TestCase,override_settings
from django.core.cache import cache
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient
from .models import LessonRoom,RoomMembership,RoomInvite
from .services.invites import serialize

@override_settings(ALLOWED_HOSTS=['testserver'],LIVEKIT_PUBLIC_URL='wss://rtc.school.test',
                   LIVEKIT_API_KEY='test',LIVEKIT_API_SECRET='s'*40,BOT_USERNAME='lesson_test_bot')
class ReopenRoomTests(TestCase):
    def setUp(self):
        cache.clear();User=get_user_model()
        self.teacher=User.objects.create(username='reopen-teacher',telegram_id=310,is_teacher=True)
        self.admin=User.objects.create(username='reopen-admin',telegram_id=311)
        self.student=User.objects.create(username='reopen-student',telegram_id=312)
        self.removed=User.objects.create(username='removed-student',telegram_id=313)
        self.outsider=User.objects.create(username='outside',telegram_id=314)
        self.room=LessonRoom.objects.create(title='Recurring lesson',teacher=self.teacher,ended_at=timezone.now(),
            telegram_chat_id=-100123456,telegram_chat_title='Class group')
        RoomMembership.objects.create(room=self.room,user=self.teacher,role='teacher',can_mic=True,can_screen=True)
        RoomMembership.objects.create(room=self.room,user=self.admin,role='admin',can_mic=True,can_screen=True)
        RoomMembership.objects.create(room=self.room,user=self.student,can_mic=True,can_screen=False)
        RoomMembership.objects.create(room=self.room,user=self.removed,kicked=True)
        self.invite=RoomInvite.objects.create(room=self.room,active=False,expires_at=timezone.now()-timedelta(days=1))
        self.client=APIClient();self.base='/api/rooms/'+str(self.room.pk)
    def as_user(self,user):
        self.client.force_authenticate(user)
    def memberships(self):
        return list(RoomMembership.objects.filter(room=self.room).order_by('pk').values('id','user_id','role','can_mic','can_screen','kicked'))
    def test_teacher_reopens_same_room_without_changing_members_roles_or_group(self):
        before=self.memberships();self.as_user(self.teacher)
        response=self.client.post(self.base+'/reopen')
        self.assertEqual(response.status_code,200);self.assertTrue(response.data['reopened'])
        self.assertEqual(response.data['id'],str(self.room.pk));self.assertFalse(response.data['ended'])
        self.room.refresh_from_db();self.assertIsNone(self.room.ended_at)
        self.assertEqual(self.memberships(),before)
        self.assertEqual(self.room.telegram_chat_id,-100123456)
        self.assertEqual(self.room.telegram_chat_title,'Class group')
        self.assertEqual(LessonRoom.objects.count(),1)
    def test_admin_may_reopen_but_students_and_outsiders_may_not(self):
        for user in (self.student,self.outsider,self.removed):
            self.as_user(user);self.assertEqual(self.client.post(self.base+'/reopen').status_code,403)
        self.as_user(self.admin);self.assertEqual(self.client.post(self.base+'/reopen').status_code,200)
    def test_existing_student_can_get_media_token_without_new_invitation(self):
        self.as_user(self.teacher);self.client.post(self.base+'/reopen')
        self.as_user(self.student)
        listed=self.client.get('/api/rooms')
        self.assertEqual(listed.data[0]['id'],str(self.room.pk));self.assertFalse(listed.data[0]['ended'])
        response=self.client.get(self.base)
        self.assertEqual(response.status_code,200);self.assertTrue(response.data['media']['available'])
        self.assertEqual(self.client.post(self.base+'/token').status_code,200)
        # Even an old revoked/expired link still opens an existing admitted membership.
        payload=serialize(self.invite,self.room)['join_payload']
        response=self.client.post('/api/join',{'payload':payload},format='json')
        self.assertEqual(response.status_code,200);self.assertTrue(response.data['already_member'])
    def test_reopen_does_not_revive_old_invites_or_removed_members(self):
        self.as_user(self.teacher);self.client.post(self.base+'/reopen')
        self.invite.refresh_from_db();self.assertFalse(self.invite.active)
        self.as_user(self.removed)
        self.assertEqual(self.client.get(self.base).status_code,403)
        self.assertEqual(self.client.post(self.base+'/token').status_code,403)
        self.assertEqual(self.client.get('/api/rooms').data,[])
        self.as_user(self.outsider)
        payload=serialize(self.invite,self.room)['join_payload']
        self.assertEqual(self.client.post('/api/join',{'payload':payload},format='json').status_code,404)
    def test_repeated_reopen_is_idempotent(self):
        self.as_user(self.teacher)
        first=self.client.post(self.base+'/reopen');before=self.memberships()
        second=self.client.post(self.base+'/reopen')
        self.assertTrue(first.data['reopened']);self.assertFalse(second.data['reopened'])
        self.assertEqual(self.memberships(),before)
    @patch('classrooms.services.livekit.close',new_callable=AsyncMock)
    def test_multiple_end_reopen_cycles_preserve_access(self,close):
        self.as_user(self.teacher);self.client.post(self.base+'/reopen')
        before=self.memberships()
        for _ in range(2):
            self.assertEqual(self.client.post(self.base+'/end').status_code,200)
            self.assertEqual(self.client.get(self.base).data['media']['code'],'lesson_ended')
            self.assertEqual(self.client.post(self.base+'/reopen').status_code,200)
            self.assertEqual(self.client.post(self.base+'/token').status_code,200)
        self.assertEqual(self.memberships(),before)
        self.assertEqual(close.await_count,2)
    def test_unauthenticated_user_cannot_reopen(self):
        self.client=APIClient()
        self.assertIn(self.client.post(self.base+'/reopen').status_code,(401,403))
