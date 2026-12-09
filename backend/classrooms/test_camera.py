from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import jwt
from django.test import TestCase, SimpleTestCase, override_settings
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from .models import LessonRoom, RoomMembership
from .services import livekit
from .services.roles import assign_admin

@override_settings(LIVEKIT_API_KEY='testing',LIVEKIT_API_SECRET='x'*40)
class CameraGrantTests(SimpleTestCase):
    def test_camera_is_limited_to_authorized_presenters(self):
        for role in ['teacher','admin','student']:
            member=SimpleNamespace(role=role,can_camera=True,can_mic=False,can_screen=False,
                user_id=1,user=SimpleNamespace(display_name='Test'),room=SimpleNamespace(livekit_name='camera-test'))
            grants=jwt.decode(livekit.token(member),'x'*40,algorithms=['HS256'])['video']
            self.assertEqual(grants['canPublishSources'],['camera'] if role!='student' else [])
            member.can_camera=False
            self.assertNotIn('camera',livekit.sources(member))

@override_settings(ALLOWED_HOSTS=['testserver'],TEACHER_IDS={801})
class CameraPermissionTests(TestCase):
    def setUp(self):
        User=get_user_model()
        self.teacher=User.objects.create(username='camera-teacher',telegram_id=801,is_teacher=True)
        self.admin=User.objects.create(username='camera-admin',telegram_id=802)
        self.student=User.objects.create(username='camera-student',telegram_id=803)
        self.room=LessonRoom.objects.create(teacher=self.teacher,title='Camera')
        RoomMembership.objects.create(room=self.room,user=self.teacher,role='teacher',can_camera=True)
        self.member=RoomMembership.objects.create(room=self.room,user=self.admin,role='admin',can_camera=True)
        RoomMembership.objects.create(room=self.room,user=self.student)
        self.client=APIClient();self.client.force_authenticate(self.teacher)
    def action(self,user,action):
        return self.client.post(f'/api/rooms/{self.room.pk}/members/{user.pk}',{'action':action},format='json')
    @patch('classrooms.views.livekit.sync_member',new_callable=AsyncMock)
    def test_teacher_can_revoke_and_grant_admin_camera(self,sync):
        self.assertEqual(self.action(self.admin,'revoke_camera').status_code,200)
        self.member.refresh_from_db();self.assertFalse(self.member.can_camera)
        self.assertEqual(self.action(self.admin,'grant_camera').status_code,200)
        self.member.refresh_from_db();self.assertTrue(self.member.can_camera)
        self.assertEqual(sync.await_count,2)
    def test_student_camera_and_teacher_privileges_are_protected(self):
        self.assertEqual(self.action(self.student,'grant_camera').status_code,403)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.action(self.admin,'grant_camera').status_code,403)
        self.assertEqual(self.action(self.teacher,'revoke_camera').status_code,403)
    @patch('classrooms.views.livekit.sync_member',new_callable=AsyncMock)
    def test_demotion_removes_camera_permission(self,sync):
        self.assertEqual(self.action(self.admin,'demote').status_code,200)
        self.member.refresh_from_db();self.assertFalse(self.member.can_camera);self.assertEqual(self.member.role,'student')
    @patch('classrooms.services.roles.sync_member',new_callable=AsyncMock)
    def test_bot_admin_assignment_updates_camera_flag(self,sync):
        member=assign_admin(self.room.pk,self.teacher,self.student.telegram_id,True)
        self.assertTrue(member.can_camera)
        member=assign_admin(self.room.pk,self.teacher,self.student.telegram_id,False)
        self.assertFalse(member.can_camera)
    def test_room_details_and_new_rooms_include_camera_permission(self):
        response=self.client.get(f'/api/rooms/{self.room.pk}')
        self.assertTrue(response.data['can_camera'])
        self.assertFalse(next(m for m in response.data['members'] if m['id']==self.student.pk)['can_camera'])
        response=self.client.post('/api/rooms',{'title':'New camera lesson'},format='json')
        self.assertEqual(response.status_code,201)
        self.assertTrue(RoomMembership.objects.get(room_id=response.data['id'],user=self.teacher).can_camera)
