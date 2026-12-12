import hashlib
import hmac
import json
import time
from datetime import timedelta
from unittest.mock import AsyncMock, patch
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient
from urllib.parse import urlencode
from .models import LessonRoom, RoomMembership, RoomInvite
from .services.livekit import token
from livekit import api
import jwt

@override_settings(BOT_TOKEN='123456:testing', BOT_INTERNAL_SECRET='internal-testing', LIVEKIT_API_KEY='testing', LIVEKIT_API_SECRET='x' * 40, ALLOWED_HOSTS=['testserver'])
class SecurityTests(TestCase):
    def setUp(self):
        cache.clear()
        User = get_user_model()
        self.teacher = User.objects.create(username='teacher', telegram_id=1, display_name='Teacher', is_teacher=True)
        self.student = User.objects.create(username='student', telegram_id=2, display_name='Student')
        self.admin = User.objects.create(username='admin', telegram_id=3, display_name='Admin')
        self.room = LessonRoom.objects.create(title='Lesson', teacher=self.teacher)
        RoomMembership.objects.create(room=self.room, user=self.teacher, role='teacher', can_mic=True, can_screen=True)
        self.member = RoomMembership.objects.create(room=self.room, user=self.student)
        RoomMembership.objects.create(room=self.room, user=self.admin, role='admin', can_mic=True, can_screen=True)
        self.client = APIClient()
        self.base = f'/api/rooms/{self.room.pk}'
    def as_user(self, user):
        self.client.force_authenticate(user)
    def test_student_cannot_create_room_invite_or_promote(self):
        self.as_user(self.student)
        for path, data in [('/api/rooms', {'title':'hack'}), (self.base+'/invite', {}), (self.base+f'/members/{self.admin.pk}', {'action':'promote'})]:
            self.assertEqual(self.client.post(path, data).status_code, 403)
    @patch('classrooms.services.livekit.sync_member', new_callable=AsyncMock)
    def test_only_owner_can_assign_admin_and_owner_is_protected(self, sync):
        self.as_user(self.admin)
        path=self.base+f'/members/{self.student.pk}'
        self.assertEqual(self.client.post(path, {'action':'promote'}).status_code,403)
        self.as_user(self.teacher)
        self.assertEqual(self.client.post(path, {'action':'promote'}).status_code,200)
        self.member.refresh_from_db()
        self.assertEqual(self.member.role,'admin')
        self.assertEqual(self.client.post(self.base+f'/members/{self.teacher.pk}', {'action':'kick'}).status_code,403)
        self.assertEqual(self.client.post(path, {'action':'demote'}).status_code,200)
        self.member.refresh_from_db()
        self.assertFalse(self.member.can_mic)
    def test_key_expiry_and_kicked_user(self):
        self.member.delete()
        invite=RoomInvite.objects.create(room=self.room,key_hash=make_password('secret'),expires_at=timezone.now()+timedelta(hours=1))
        self.as_user(self.student)
        self.assertEqual(self.client.post('/api/join',{'token':invite.token,'key':'bad'}).status_code,400)
        self.assertEqual(self.client.post('/api/join',{'token':invite.token,'key':'secret'}).status_code,200)
        self.member=RoomMembership.objects.get(room=self.room,user=self.student)
        self.member.kicked=True;self.member.save()
        self.assertEqual(self.client.post('/api/join',{'token':invite.token,'key':'secret'}).status_code,403)
        self.assertEqual(self.client.post(self.base+'/token').status_code,403)
        invite.expires_at=timezone.now()-timedelta(seconds=1);invite.save()
        self.member.delete()
        self.assertEqual(self.client.post('/api/join',{'token':invite.token,'key':'secret'}).status_code,404)
    def test_tokens_explicitly_deny_student_publishing_and_data(self):
        claims=jwt.decode(token(self.member), settings.LIVEKIT_API_SECRET, algorithms=['HS256'], options={'verify_aud':False})
        self.assertFalse(claims['video']['canPublish'])
        self.assertFalse(claims['video']['canPublishData'])
        self.assertEqual(claims['video']['canPublishSources'],[])
        self.assertLessEqual(claims['exp']-claims['nbf'],60)
    def signed_init(self, age=0):
        fields={'auth_date':str(int(time.time())-age),'user':json.dumps({'id':9,'first_name':'Test'})}
        secret=hmac.new(b'WebAppData',settings.BOT_TOKEN.encode(),hashlib.sha256).digest()
        fields['hash']=hmac.new(secret,'\n'.join(f'{k}={v}' for k,v in sorted(fields.items())).encode(),hashlib.sha256).hexdigest()
        return urlencode(fields)
    def test_telegram_signature_and_expiration(self):
        self.assertEqual(self.client.post('/api/auth/telegram',{'init_data':self.signed_init()}).status_code,200)
        self.assertIn(self.client.post('/api/auth/telegram',{'init_data':self.signed_init(7200)}).status_code,(401,403))
        self.assertIn(self.client.post('/api/auth/telegram',{'init_data':self.signed_init()+'x'}).status_code,(401,403))
    def test_desktop_code_is_single_use(self):
        response=self.client.post('/api/internal/identity',{'id':15,'first_name':'Desktop'},HTTP_X_BOT_SECRET='internal-testing')
        code=response.data['login_code']
        self.assertEqual(self.client.post('/api/auth/desktop',{'code':code}).status_code,200)
        self.assertEqual(self.client.post('/api/auth/desktop',{'code':code}).status_code,400)
    @patch('classrooms.services.telegram.deliver', new_callable=AsyncMock, return_value='telegram-file')
    def test_upload_restricted_and_temporary_file_removed(self, deliver):
        self.as_user(self.student)
        self.assertEqual(self.client.post(self.base+'/upload',{'file':SimpleUploadedFile('a.txt',b'hello')},format='multipart').status_code,403)
        self.as_user(self.teacher)
        r=self.client.post(self.base+'/upload',{'file':SimpleUploadedFile('a.txt',b'hello')},format='multipart')
        self.assertEqual(r.status_code,200)
        from pathlib import Path
        self.assertFalse(Path(deliver.call_args.args[0]).exists())
    @patch('classrooms.services.telegram.deliver', new_callable=AsyncMock, side_effect=RuntimeError('network'))
    def test_failed_delivery_also_cleans_temporary_file(self, deliver):
        self.as_user(self.teacher)
        r=self.client.post(self.base+'/upload',{'file':SimpleUploadedFile('a.txt',b'hello')},format='multipart')
        self.assertEqual(r.status_code,502)
        from pathlib import Path
        self.assertFalse(Path(deliver.call_args.args[0]).exists())
        self.assertFalse(cache.get('upload-slot'))

    @patch('classrooms.services.roles.sync_member', new_callable=AsyncMock)
    def test_teacher_assigns_registered_nonmember_admin(self, sync):
        user = get_user_model().objects.create(username='outside', telegram_id=50, display_name='Outside')
        self.as_user(self.teacher)
        path = self.base + '/admins'
        self.assertEqual(self.client.post(path, {'telegram_id':50, 'enabled':True}).status_code,200)
        self.assertEqual(RoomMembership.objects.get(room=self.room,user=user).role,'admin')
        self.as_user(self.admin)
        self.assertEqual(self.client.post(path, {'telegram_id':50,'enabled':False}).status_code,403)
        self.as_user(self.teacher)
        self.assertEqual(self.client.post(path, {'telegram_id':50,'enabled':False}).status_code,200)
        self.assertEqual(RoomMembership.objects.get(room=self.room,user=user).role,'student')

    @patch('classrooms.services.telegram.deliver', new_callable=AsyncMock)
    def test_local_demo_account_cannot_send_real_telegram_messages(self, deliver):
        self.teacher.telegram_id = -900000001
        self.teacher.save(update_fields=['telegram_id'])
        self.as_user(self.teacher)
        response = self.client.post(self.base + '/upload', {'file':SimpleUploadedFile('demo.txt',b'demo')}, format='multipart')
        self.assertEqual(response.status_code,400)
        deliver.assert_not_called()

    @override_settings(LOCAL_DEMO_ENABLED=False)
    def test_old_demo_session_is_rejected_in_tunnel_mode(self):
        from django.core import signing
        self.teacher.telegram_id = -900000001
        self.teacher.save(update_fields=['telegram_id'])
        value=signing.dumps({'uid':self.teacher.pk},salt='session')
        self.client.credentials(HTTP_AUTHORIZATION='Bearer '+value)
        self.assertIn(self.client.get('/api/rooms').status_code,(401,403))

    @override_settings(LOCAL_DEMO_ENABLED=False)
    def test_demo_identity_and_desktop_code_are_disabled(self):
        response=self.client.post('/api/internal/identity',{'id':-900000001,'first_name':'Demo'},HTTP_X_BOT_SECRET='internal-testing')
        self.assertEqual(response.status_code,400)
        self.teacher.telegram_id=-900000001
        self.teacher.save(update_fields=['telegram_id'])
        cache.set('desktop:demo-code',self.teacher.pk,90)
        self.assertEqual(self.client.post('/api/auth/desktop',{'code':'demo-code'}).status_code,400)

    @override_settings(TUNNEL_ENABLED=True,LIVEKIT_PUBLIC_URL='ws://127.0.0.1:7880')
    def test_public_https_does_not_return_unreachable_local_media_url(self):
        self.as_user(self.teacher)
        response=self.client.post(self.base+'/token',HTTP_X_FORWARDED_PROTO='https')
        self.assertEqual(response.status_code,503)

    @override_settings(LIVEKIT_PUBLIC_URL='ws://127.0.0.1:7880')
    def test_public_room_management_remains_available_without_media(self):
        self.as_user(self.teacher)
        response=self.client.get(self.base,HTTP_X_FORWARDED_PROTO='https')
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.data['role'],'teacher')
        self.assertFalse(response.data['media']['available'])
        self.assertEqual(response.data['media']['code'],'media_not_configured')
        response=self.client.post(self.base+'/invite',{'require_key':True},HTTP_X_FORWARDED_PROTO='https')
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.data['token'])
        self.assertTrue(response.data['key'])

    @patch('classrooms.services.livekit.close',new_callable=AsyncMock)
    def test_ended_room_can_be_opened_for_materials_without_media_token(self, close):
        self.as_user(self.teacher)
        response=self.client.post(self.base+'/end',HTTP_X_FORWARDED_PROTO='https')
        self.assertEqual(response.status_code,200)
        response=self.client.get(self.base,HTTP_X_FORWARDED_PROTO='https')
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.data['ended'])
        self.assertEqual(response.data['media']['code'],'lesson_ended')
        self.assertFalse(response.data['media']['available'])

    def test_student_cannot_restore_and_manager_restore_does_not_grant_publishing(self):
        self.member.kicked=True;self.member.can_mic=True;self.member.can_screen=True;self.member.save()
        self.as_user(self.student)
        self.assertEqual(self.client.post(self.base+f'/members/{self.student.pk}',{'action':'restore'}).status_code,403)
        self.as_user(self.teacher)
        response=self.client.get(self.base)
        self.assertEqual(response.data['removed_members'][0]['id'],self.student.pk)
        self.assertEqual(self.client.post(self.base+f'/members/{self.student.pk}',{'action':'restore'}).status_code,200)
        self.member.refresh_from_db()
        self.assertFalse(self.member.kicked);self.assertFalse(self.member.can_mic);self.assertFalse(self.member.can_screen)
        self.assertEqual(self.member.role,'student')
        self.assertEqual(self.client.post(self.base+f'/members/{self.teacher.pk}',{'action':'restore'}).status_code,403)

    def test_removed_member_list_is_only_visible_to_managers(self):
        self.member.kicked=True;self.member.save()
        self.as_user(self.admin)
        self.assertEqual(len(self.client.get(self.base).data['removed_members']),1)
        user=get_user_model().objects.create(username='reader',telegram_id=70,display_name='Reader')
        RoomMembership.objects.create(room=self.room,user=user)
        self.as_user(user)
        self.assertEqual(self.client.get(self.base).data['removed_members'],[])

    @patch('classrooms.services.livekit.sync_member', new_callable=AsyncMock)
    def test_admin_cannot_manage_other_admin_and_restore_resets_admin_role(self, sync):
        other_admin = get_user_model().objects.create(username='admin2', telegram_id=30, display_name='Admin 2')
        other_membership = RoomMembership.objects.create(
            room=self.room, user=other_admin, role='admin', can_mic=True, can_screen=True, can_camera=True
        )
        self.as_user(self.admin)
        for action in ('kick', 'mute', 'revoke_screen'):
            self.assertEqual(self.client.post(self.base + f'/members/{other_admin.pk}', {'action': action}).status_code, 403)
        self.as_user(self.teacher)
        self.assertEqual(self.client.post(self.base + f'/members/{other_admin.pk}', {'action': 'kick'}).status_code, 200)
        other_membership.refresh_from_db()
        self.assertTrue(other_membership.kicked)
        self.as_user(self.admin)
        self.assertEqual(self.client.post(self.base + f'/members/{other_admin.pk}', {'action': 'restore'}).status_code, 403)
        self.as_user(self.teacher)
        self.assertEqual(self.client.post(self.base + f'/members/{other_admin.pk}', {'action': 'restore'}).status_code, 200)
        other_membership.refresh_from_db()
        self.assertFalse(other_membership.kicked)
        self.assertEqual(other_membership.role, 'student')
        self.assertFalse(other_membership.can_mic)
        self.assertFalse(other_membership.can_screen)
        self.assertFalse(other_membership.can_camera)

    def test_internal_identity_and_livekit_webhook_are_not_anon_throttled_and_handle_invalid_room(self):
        for i in range(32):
            res = self.client.post('/api/internal/identity', {'id': 900 + i, 'first_name': f'U{i}'}, HTTP_X_BOT_SECRET='internal-testing')
            self.assertEqual(res.status_code, 200)
        fake_event = type('Event', (), {
            'event': 'participant_joined',
            'room': type('Room', (), {'name': 'not-a-uuid'})(),
            'participant': type('Participant', (), {'identity': str(self.student.pk)})(),
        })()
        with patch('classrooms.webhooks.api.WebhookReceiver.receive', return_value=fake_event):
            for _ in range(32):
                res = self.client.post('/api/livekit/webhook', b'{}', content_type='application/json')
                self.assertEqual(res.status_code, 200)

    def test_postgres_integer_bounds_and_nul_bytes_are_rejected_cleanly(self):
        huge = 2**63
        self.as_user(self.teacher)
        self.assertEqual(self.client.post(self.base + f'/members/{huge}', {'action': 'mute'}).status_code, 404)
        self.assertEqual(self.client.post(self.base + '/queue', {'action': 'dismiss', 'user_id': huge}).status_code, 400)
        self.assertEqual(self.client.post(self.base + '/chat/read', {'through_id': huge}).status_code, 400)
        self.assertEqual(self.client.post(self.base + '/admins', {'telegram_id': huge, 'enabled': True}).status_code, 400)
        self.assertEqual(self.client.post(self.base + '/bind', {'chat_id': -huge - 1}).status_code, 400)
        with override_settings(TEACHER_IDS={self.teacher.telegram_id}):
            self.assertEqual(self.client.post('/api/rooms', {'title': 'Bad\x00Title'}).status_code, 400)
        self.assertEqual(self.client.post('/api/join', {'token': 'bad\x00token'}).status_code, 400)
        res = self.client.post('/api/internal/identity', {'id': huge, 'first_name': 'Huge'}, HTTP_X_BOT_SECRET='internal-testing')
        self.assertEqual(res.status_code, 400)
        clean = self.client.post('/api/internal/identity', {'id': 955, 'first_name': 'Ali\x00'}, HTTP_X_BOT_SECRET='internal-testing')
        self.assertEqual(clean.status_code, 200)
        self.assertEqual(get_user_model().objects.get(telegram_id=955).display_name, 'Ali')

    def test_token_and_join_queries_never_combine_outer_join_with_select_for_update(self):
        from django.db import connections
        from django.test.utils import CaptureQueriesContext
        conn = connections['default']
        invite = RoomInvite.objects.create(room=self.room, expires_at=timezone.now() + timedelta(hours=1))
        self.as_user(self.student)
        with CaptureQueriesContext(conn) as queries:
            self.assertEqual(self.client.post('/api/join', {'token': invite.token}).status_code, 200)
            self.assertEqual(self.client.post(self.base + '/token').status_code, 200)
        # Ensure neither view builds LessonRoom.select_related(...).select_for_update().
        import inspect
        from classrooms import views as classroom_views
        from classrooms.services import invites as invite_services
        self.assertNotIn("select_related('group').select_for_update", inspect.getsource(classroom_views.TokenView.post))
        self.assertNotIn("select_related('group').select_for_update", inspect.getsource(invite_services.join))
        self.assertGreater(len(queries), 0)
