from unittest.mock import AsyncMock,patch
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase,override_settings
from rest_framework.test import APIClient
from .models import LessonRoom,RoomMembership
from .services import selections

@override_settings(BOT_TOKEN='123:test',BOT_USERNAME='test_bot',BOT_INTERNAL_SECRET='test-internal',ALLOWED_HOSTS=['testserver'])
class NativeSelectionTests(TestCase):
    def setUp(self):
        cache.clear()
        User=get_user_model()
        self.owner=User.objects.create(username='owner',telegram_id=11,display_name='Owner',is_teacher=True)
        self.admin=User.objects.create(username='admin',telegram_id=12,display_name='Admin')
        self.student=User.objects.create(username='student',telegram_id=13,display_name='Student')
        self.room=LessonRoom.objects.create(title='Native picker lesson',teacher=self.owner)
        for user,role in ((self.owner,'teacher'),(self.admin,'admin'),(self.student,'student')):
            RoomMembership.objects.create(room=self.room,user=user,role=role)
        self.client=APIClient()
        self.url=f'/api/rooms/{self.room.pk}/selection'
    def start(self,kind='admin',actor=None):
        self.client.force_authenticate(actor or self.owner)
        response=self.client.post(self.url,{'kind':kind})
        self.assertEqual(response.status_code,201)
        token=response.data['token']
        context=cache.get(selections.key(token))
        return token,context
    def as_bot(self,user=None):
        self.client=APIClient()
        self.client.credentials(HTTP_X_BOT_SECRET='test-internal',HTTP_X_TELEGRAM_ID=str((user or self.owner).telegram_id))
    def bridge(self,token):
        return '/api/internal/selections/'+token
    def test_only_teacher_requests_admin_and_students_cannot_request_group(self):
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.post(self.url,{'kind':'admin'}).status_code,403)
        self.assertEqual(self.client.post(self.url,{'kind':'group'}).status_code,201)
        self.client.force_authenticate(self.student)
        self.assertEqual(self.client.post(self.url,{'kind':'group'}).status_code,403)
    def test_request_is_bound_to_actor_and_bridge_requires_bot_credentials(self):
        token,context=self.start()
        self.assertEqual(self.client.get(self.bridge(token)).status_code,403)
        self.as_bot(self.admin)
        self.assertEqual(self.client.get(self.bridge(token)).status_code,403)
        self.as_bot()
        self.assertEqual(self.client.get(self.bridge(token)).status_code,200)
    @patch('classrooms.services.roles.sync_member',new_callable=AsyncMock)
    def test_selected_unregistered_user_becomes_admin_and_request_cannot_replay(self,sync):
        token,context=self.start()
        self.as_bot()
        payload={'request_id':context['request_id'],'user_id':99,'first_name':'Selected','last_name':'Person'}
        response=self.client.post(self.bridge(token),payload)
        self.assertEqual(response.status_code,200,response.data)
        user=get_user_model().objects.get(telegram_id=99)
        self.assertEqual(user.display_name,'Selected Person')
        self.assertEqual(RoomMembership.objects.get(room=self.room,user=user).role,'admin')
        self.assertEqual(self.client.post(self.bridge(token),{**payload,'user_id':100}).status_code,400)
        self.assertFalse(get_user_model().objects.filter(telegram_id=100).exists())
    def test_wrong_request_id_or_kind_does_not_assign_any_role(self):
        token,context=self.start()
        self.as_bot()
        self.assertEqual(self.client.post(self.bridge(token),{'request_id':context['request_id']+1,'user_id':99}).status_code,400)
        self.assertEqual(self.client.post(self.bridge(token),{'request_id':context['request_id'],'chat_id':-10099}).status_code,400)
        self.assertFalse(get_user_model().objects.filter(telegram_id=99).exists())
    @patch('classrooms.services.groups.group_details',new_callable=AsyncMock,return_value=None)
    def test_group_rights_are_rechecked_and_failed_request_can_retry(self,details):
        token,context=self.start('group')
        self.as_bot()
        response=self.client.post(self.bridge(token),{'request_id':context['request_id'],'chat_id':-10099})
        self.assertEqual(response.status_code,403)
        self.room.refresh_from_db()
        self.assertIsNone(self.room.telegram_chat_id)
        self.assertEqual(cache.get(selections.key(token))['status'],'pending')
    @patch('classrooms.services.groups.group_details',new_callable=AsyncMock,return_value={'id':-10099,'title':'Our lesson group'})
    def test_selected_group_title_is_saved_and_visible_in_room(self,details):
        token,context=self.start('group')
        self.as_bot()
        response=self.client.post(self.bridge(token),{'request_id':context['request_id'],'chat_id':-10099})
        self.assertEqual(response.status_code,200,response.data)
        self.room.refresh_from_db()
        self.assertEqual(self.room.telegram_chat_id,-10099)
        self.assertEqual(self.room.telegram_chat_title,'Our lesson group')
        self.client.credentials()
        self.client.force_authenticate(self.owner)
        response=self.client.get(f'/api/rooms/{self.room.pk}')
        self.assertEqual(response.data['selection']['status'],'completed')
        self.assertEqual(response.data['telegram_chat_title'],'Our lesson group')
    def test_expired_request_and_revoked_permissions_are_rejected(self):
        token,context=self.start()
        cache.delete(selections.key(token))
        self.as_bot()
        self.assertEqual(self.client.get(self.bridge(token)).status_code,400)
        self.client.credentials()
        token,context=self.start()
        RoomMembership.objects.filter(room=self.room,user=self.owner).update(role='student')
        self.as_bot()
        self.assertEqual(self.client.post(self.bridge(token),{'request_id':context['request_id'],'user_id':99}).status_code,403)
    def test_teacher_cannot_be_replaced_and_cancel_is_final(self):
        token,context=self.start()
        self.as_bot()
        self.assertEqual(self.client.post(self.bridge(token),{'request_id':context['request_id'],'user_id':self.owner.telegram_id}).status_code,403)
        response=self.client.post(self.bridge(token),{'request_id':context['request_id'],'cancel':True})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.data['status'],'cancelled')
        self.assertEqual(self.client.post(self.bridge(token),{'request_id':context['request_id'],'user_id':99}).status_code,400)
    def test_new_selection_invalidates_previous_keyboard_and_public_status_is_actor_scoped(self):
        token,context=self.start()
        newer,_=self.start('group')
        self.assertIsNone(cache.get(selections.key(token)))
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.get(self.url+'/'+newer).status_code,403)
