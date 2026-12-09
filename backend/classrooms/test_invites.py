from datetime import timedelta
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.test import TestCase,override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from .models import LessonRoom,RoomMembership,RoomInvite
from .services import invites

@override_settings(BOT_USERNAME='test_bot',ALLOWED_HOSTS=['testserver'])
class OneTapInviteTests(TestCase):
    def setUp(self):
        cache.clear()
        User=get_user_model()
        self.owner=User.objects.create(username='owner',telegram_id=21,display_name='Owner',is_teacher=True)
        self.student=User.objects.create(username='student',telegram_id=22,display_name='Student')
        self.room=LessonRoom.objects.create(title='Easy entry lesson',teacher=self.owner)
        RoomMembership.objects.create(room=self.room,user=self.owner,role='teacher',can_mic=True,can_screen=True)
        self.invite=RoomInvite.objects.create(room=self.room,key_hash=make_password('Backup_KEY'),expires_at=timezone.now()+timedelta(hours=1))
        self.client=APIClient()
        self.client.force_authenticate(self.student)
    def smart(self,invite=None):
        return invites.serialize(invite or self.invite,self.room)['join_payload']
    def test_smart_invite_joins_without_plaintext_key_as_student(self):
        data=invites.serialize(self.invite,self.room)
        self.assertNotIn('Backup_KEY',data['deep_link'])
        self.assertLessEqual(len(data['join_payload']),64)
        response=self.client.post('/api/join',{'payload':data['join_payload']})
        self.assertEqual(response.status_code,200,response.data)
        self.assertFalse(response.data['already_member'])
        member=RoomMembership.objects.get(room=self.room,user=self.student)
        self.assertEqual(member.role,'student')
        self.assertFalse(member.can_mic)
        self.assertFalse(member.can_screen)
    def test_legacy_link_requires_key_only_for_first_admission(self):
        payload='join_'+self.invite.token
        self.assertEqual(self.client.post('/api/join',{'payload':payload}).status_code,400)
        self.assertEqual(self.client.post('/api/join',{'payload':payload,'key':'Backup_KEY'}).status_code,200)
        result=self.client.post('/api/join',{'payload':payload})
        self.assertEqual(result.status_code,200)
        self.assertTrue(result.data['already_member'])
    def test_forged_proof_is_rejected(self):
        proof=invites.proof_for(self.invite)
        forged=proof[:-1]+('A' if proof[-1]!='A' else 'B')
        response=self.client.post('/api/join',{'token':self.invite.token,'proof':forged})
        self.assertEqual(response.status_code,400)
        self.assertFalse(RoomMembership.objects.filter(room=self.room,user=self.student).exists())
    def test_key_change_invalidates_previous_smart_link(self):
        old=self.smart()
        self.invite.key_hash=make_password('New_KEY');self.invite.save()
        self.assertEqual(self.client.post('/api/join',{'payload':old}).status_code,400)
        self.assertEqual(self.client.post('/api/join',{'payload':self.smart()}).status_code,200)
    def test_expired_and_revoked_invites_cannot_admit_new_users(self):
        payload=self.smart()
        self.invite.expires_at=timezone.now()-timedelta(seconds=1);self.invite.save()
        self.assertEqual(self.client.post('/api/join',{'payload':payload}).status_code,404)
        self.invite.expires_at=timezone.now()+timedelta(hours=1);self.invite.active=False;self.invite.save()
        self.assertEqual(self.client.post('/api/join',{'payload':payload}).status_code,404)
    def test_kicked_member_cannot_reenter_with_valid_smart_or_manual_link(self):
        RoomMembership.objects.create(room=self.room,user=self.student,kicked=True)
        for data in ({'payload':self.smart()},{'token':self.invite.token,'key':'Backup_KEY'}):
            self.assertEqual(self.client.post('/api/join',data).status_code,403)
    def test_existing_admin_reopens_after_invite_rotation_without_role_changes(self):
        member=RoomMembership.objects.create(room=self.room,user=self.student,role='admin',can_mic=True,can_screen=True)
        self.invite.active=False;self.invite.save()
        response=self.client.post('/api/join',{'token':self.invite.token})
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.data['already_member'])
        member.refresh_from_db()
        self.assertEqual(member.role,'admin')
    def test_ended_lesson_blocks_new_admission_but_allows_existing_material_access(self):
        payload=self.smart()
        self.room.ended_at=timezone.now();self.room.save()
        self.assertEqual(self.client.post('/api/join',{'payload':payload}).status_code,400)
        RoomMembership.objects.create(room=self.room,user=self.student)
        response=self.client.post('/api/join',{'payload':payload})
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.data['ended'])
    def test_current_invitation_is_reusable_and_plaintext_key_is_not_recovered(self):
        self.client.force_authenticate(self.owner)
        path=f'/api/rooms/{self.room.pk}/invite'
        first=self.client.get(path).data['invite']
        second=self.client.get(path).data['invite']
        self.assertEqual(first['deep_link'],second['deep_link'])
        self.assertEqual(first['token'],self.invite.token)
        self.assertNotIn('key',first)
        self.invite.refresh_from_db();self.assertTrue(self.invite.active)
    def test_student_cannot_read_shared_admission_credential_from_room_details(self):
        RoomMembership.objects.create(room=self.room,user=self.student)
        self.assertEqual(self.client.get(f'/api/rooms/{self.room.pk}/invite').status_code,403)
        self.assertIsNone(self.client.get(f'/api/rooms/{self.room.pk}').data['invite'])
    def test_maximum_token_still_fits_telegram_payload_limit(self):
        self.invite.token='a'*40
        payload=self.smart()
        self.assertEqual(len(payload),64)
        self.assertEqual(invites.parse_payload(payload)['token'],'a'*40)
    def test_valid_smart_link_recovers_after_manual_key_attempt_limit(self):
        for _ in range(5):
            self.assertEqual(self.client.post('/api/join',{'token':self.invite.token,'key':'bad'}).status_code,400)
        self.assertEqual(self.client.post('/api/join',{'token':self.invite.token,'key':'Backup_KEY'}).status_code,403)
        self.assertEqual(self.client.post('/api/join',{'payload':self.smart()}).status_code,200)

    def test_proof_cannot_be_transplanted_to_another_invitation(self):
        other=RoomInvite.objects.create(room=self.room,key_hash=self.invite.key_hash,expires_at=self.invite.expires_at)
        response=self.client.post('/api/join',{'token':other.token,'proof':invites.proof_for(self.invite)})
        self.assertEqual(response.status_code,400)

    def test_manager_can_close_invite_without_removing_existing_members(self):
        payload=self.smart()
        self.assertEqual(self.client.post('/api/join',{'payload':payload}).status_code,200)
        path=f'/api/rooms/{self.room.pk}/invite/revoke'
        self.assertEqual(self.client.post(path).status_code,403)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.post(path).status_code,200)
        self.invite.refresh_from_db();self.assertFalse(self.invite.active)
        self.client.force_authenticate(self.student)
        self.assertEqual(self.client.post('/api/join',{'payload':payload}).status_code,200)
        outsider=get_user_model().objects.create(username='outside',telegram_id=81,display_name='Outside')
        self.client.force_authenticate(outsider)
        self.assertEqual(self.client.post('/api/join',{'payload':payload}).status_code,404)

    def test_invite_duration_preset_is_applied_and_overlong_duration_rejected(self):
        self.client.force_authenticate(self.owner)
        path=f'/api/rooms/{self.room.pk}/invite'
        response=self.client.post(path,{'hours':1,'require_key':True})
        self.assertEqual(response.status_code,200)
        duration=response.data['expires_at']-timezone.now()
        self.assertTrue(timedelta(minutes=59)<duration<timedelta(minutes=61))
        self.assertEqual(self.client.post(path,{'hours':169}).status_code,400)
