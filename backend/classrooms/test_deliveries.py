from pathlib import Path
from unittest.mock import AsyncMock,MagicMock,patch
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase,override_settings
from rest_framework.test import APIClient
from aiogram.exceptions import TelegramForbiddenError,TelegramNetworkError
from aiogram.methods import SendDocument
from .models import LessonRoom,RoomMembership
from .services import deliveries
import uuid

@override_settings(BOT_TOKEN='123456:test',ALLOWED_HOSTS=['testserver'])
class FileDeliveryTests(TestCase):
    def setUp(self):
        cache.clear()
        User=get_user_model()
        self.owner=User.objects.create(username='owner',telegram_id=11,display_name='Owner',is_teacher=True)
        self.student=User.objects.create(username='student',telegram_id=12,display_name='Student')
        self.other=User.objects.create(username='other',telegram_id=13,display_name='Other')
        self.removed=User.objects.create(username='removed',telegram_id=14,display_name='Removed')
        self.room=LessonRoom.objects.create(title='Files lesson',teacher=self.owner)
        for user,role,kicked in ((self.owner,'teacher',False),(self.student,'student',False),(self.other,'student',False),(self.removed,'student',True)):
            RoomMembership.objects.create(room=self.room,user=user,role=role,kicked=kicked)
        self.client=APIClient();self.client.force_authenticate(self.owner)
        self.url=f'/api/rooms/{self.room.pk}'
    def upload(self,target='all',identifier=None):
        data={'file':SimpleUploadedFile('lesson.pdf',b'test-document'),'target':target,'upload_id':identifier or str(uuid.uuid4())}
        return self.client.post(self.url+'/upload',data,format='multipart')
    def fake_bot(self,send):
        bot=MagicMock();bot.__aenter__=AsyncMock(return_value=bot);bot.__aexit__=AsyncMock(return_value=False);bot.send_document=send
        return bot
    @patch('classrooms.services.telegram.deliver',new_callable=AsyncMock,return_value='cached-file')
    def test_all_uploads_binary_once_and_reuses_file_id_for_other_permitted_members(self,first):
        send=AsyncMock()
        with patch('classrooms.services.deliveries.Bot',return_value=self.fake_bot(send)):
            response=self.upload()
        self.assertEqual(response.status_code,200,response.data)
        report=response.data['delivery']
        self.assertEqual(report['total'],3)
        self.assertEqual(report['delivered'],3)
        self.assertTrue(report['complete'])
        self.assertEqual(first.await_count,1)
        self.assertEqual(send.await_count,2)
        self.assertEqual({call.args[0] for call in send.call_args_list},{12,13})
        self.assertTrue(all(call.args[1]=='cached-file' for call in send.call_args_list))
        self.assertFalse(Path(first.call_args.args[0]).exists())
        self.assertIsNone(cache.get(deliveries.SLOT))
    @patch('classrooms.services.telegram.deliver',new_callable=AsyncMock,return_value='cached-file')
    def test_retry_only_revisits_failed_recipient_and_never_sent_recipients(self,first):
        blocked=TelegramForbiddenError(method=SendDocument(chat_id=12,document='cached-file'),message='blocked')
        async def initial(chat_id,*args,**kwargs):
            if chat_id==12:raise blocked
        with patch('classrooms.services.deliveries.Bot',return_value=self.fake_bot(AsyncMock(side_effect=initial))):
            response=self.upload()
        report=response.data['delivery']
        self.assertEqual(report['delivered'],2);self.assertEqual(report['failed'],1);self.assertTrue(report['can_retry'])
        send=AsyncMock()
        with patch('classrooms.services.deliveries.Bot',return_value=self.fake_bot(send)):
            response=self.client.post(self.url+'/deliveries/'+report['id']+'/retry')
        self.assertTrue(response.data['delivery']['complete'])
        self.assertEqual(send.await_count,1);self.assertEqual(send.call_args.args[0],12)
        self.assertEqual(first.await_count,1)
    @patch('classrooms.services.telegram.deliver',new_callable=AsyncMock,return_value='cached-file')
    def test_retry_does_not_send_to_a_member_kicked_since_upload(self,first):
        blocked=TelegramForbiddenError(method=SendDocument(chat_id=12,document='cached-file'),message='blocked')
        async def initial(chat_id,*args,**kwargs):
            if chat_id==12:raise blocked
        with patch('classrooms.services.deliveries.Bot',return_value=self.fake_bot(AsyncMock(side_effect=initial))):
            report=self.upload().data['delivery']
        RoomMembership.objects.filter(room=self.room,user=self.student).update(kicked=True)
        send=AsyncMock()
        with patch('classrooms.services.deliveries.Bot',return_value=self.fake_bot(send)):
            response=self.client.post(self.url+'/deliveries/'+report['id']+'/retry')
        send.assert_not_awaited()
        self.assertEqual(response.data['delivery']['skipped'],1)
    @patch('classrooms.services.telegram.deliver',new_callable=AsyncMock,return_value='cached-file')
    def test_upload_id_prevents_duplicate_sending_on_repeated_upload(self,first):
        identifier=str(uuid.uuid4())
        with patch('classrooms.services.deliveries.Bot',return_value=self.fake_bot(AsyncMock())):
            first_response=self.upload('self',identifier)
            second_response=self.upload('self',identifier)
        self.assertEqual(first.await_count,1)
        self.assertEqual(first_response.data['delivery']['id'],second_response.data['delivery']['id'])
    def test_student_cannot_upload_read_reports_or_retry(self):
        self.client.force_authenticate(self.student)
        self.assertEqual(self.upload().status_code,403)
        self.assertEqual(self.client.get(self.url+'/deliveries').status_code,403)
        self.assertEqual(self.client.post(self.url+'/deliveries/'+str(uuid.uuid4())+'/retry').status_code,403)
    @patch('classrooms.services.telegram.deliver',new_callable=AsyncMock,return_value='cached-file')
    def test_unknown_network_outcome_is_not_automatically_retried(self,first):
        async def initial(chat_id,*args,**kwargs):
            if chat_id==12:raise TelegramNetworkError(method=SendDocument(chat_id=12,document='cached-file'),message='connection lost')
        with patch('classrooms.services.deliveries.Bot',return_value=self.fake_bot(AsyncMock(side_effect=initial))):
            report=self.upload().data['delivery']
        self.assertEqual(report['unknown'],1);self.assertFalse(report['can_retry'])
        send=AsyncMock()
        with patch('classrooms.services.deliveries.Bot',return_value=self.fake_bot(send)):
            self.client.post(self.url+'/deliveries/'+report['id']+'/retry')
        send.assert_not_awaited()
    @patch('classrooms.services.telegram.deliver',new_callable=AsyncMock,side_effect=RuntimeError('offline'))
    def test_total_failure_cleans_temporary_file_and_keeps_reupload_option(self,first):
        response=self.upload('self')
        self.assertEqual(response.status_code,502)
        self.assertFalse(response.data['delivery']['file_available'])
        self.assertFalse(Path(first.call_args.args[0]).exists())
        self.assertIsNone(cache.get(deliveries.SLOT))

    @patch('classrooms.services.telegram.deliver',new_callable=AsyncMock,return_value='cached-file')
    def test_same_upload_id_cannot_silently_change_recipient_scope(self,first):
        identifier=str(uuid.uuid4())
        with patch('classrooms.services.deliveries.Bot',return_value=self.fake_bot(AsyncMock())):
            self.assertEqual(self.upload('self',identifier).status_code,200)
            self.assertEqual(self.upload('all',identifier).status_code,400)
        self.assertEqual(first.await_count,1)

    def test_revoked_sender_permission_stops_remaining_broadcast_recipients(self):
        from asgiref.sync import sync_to_async
        async def first_send(*args,**kwargs):
            await sync_to_async(lambda:RoomMembership.objects.filter(room=self.room,user=self.owner).update(role='student'),thread_sensitive=True)()
            return 'cached-file'
        send=AsyncMock()
        with patch('classrooms.services.telegram.deliver',new_callable=AsyncMock,side_effect=first_send),patch('classrooms.services.deliveries.Bot',return_value=self.fake_bot(send)):
            response=self.upload('all')
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.data['delivery']['delivered'],1)
        self.assertEqual(response.data['delivery']['skipped'],2)
        send.assert_not_awaited()

    def test_upload_lock_is_isolated_per_room(self):
        other_room=LessonRoom.objects.create(title='Second room',teacher=self.owner)
        first_lock=deliveries.acquire(self.room.pk)
        try:
            second_lock=deliveries.acquire(other_room.pk)
            try:
                with self.assertRaises(Exception):
                    deliveries.acquire(self.room.pk)
            finally:
                deliveries.release(second_lock,other_room.pk)
        finally:
            deliveries.release(first_lock,self.room.pk)
        self.assertIsNone(cache.get(deliveries.slot_key(self.room.pk)))
        self.assertIsNone(cache.get(deliveries.slot_key(other_room.pk)))
