import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch
import httpx
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'bot'))
with patch.dict(os.environ,{'BOT_TOKEN':'123456:test-token','BOT_USERNAME':'test_bot','APP_URL':'https://test.example.com','BOT_INTERNAL_SECRET':'test','LOCAL_DEV':'1'}):
    import main as bot

TOKEN='a'*32
PAYLOAD='join_1_'+TOKEN+'_'+'b'*16
class EasyJoinHandlerTests(unittest.IsolatedAsyncioTestCase):
    def message(self,text):
        return SimpleNamespace(text=text,from_user=SimpleNamespace(id=42,first_name='Student'),answer=AsyncMock())
    async def test_smart_start_does_not_enter_accesskey_state(self):
        state=SimpleNamespace(clear=AsyncMock(),set_state=AsyncMock(),update_data=AsyncMock())
        message=self.message('/start '+PAYLOAD)
        with patch.object(bot,'register',new_callable=AsyncMock),patch.object(bot,'joined',new_callable=AsyncMock) as joined:
            await bot.start(message,state)
            self.assertEqual(joined.call_args.args[1],{'payload':PAYLOAD})
        state.set_state.assert_not_called()
    async def test_join_passes_payload_directly_and_returns_room_button(self):
        message=self.message('')
        result={'id':'room-id','title':'Lesson','ended':False,'already_member':False}
        with patch.object(bot,'call',new_callable=AsyncMock,return_value=result) as call,patch.object(bot,'register',new_callable=AsyncMock,return_value={'login_code':'private-login'}):
            await bot.joined(message,{'payload':PAYLOAD})
            self.assertEqual(call.call_args.args[3],{'payload':PAYLOAD})
        keyboard=message.answer.call_args.kwargs['reply_markup']
        self.assertEqual(keyboard.inline_keyboard[0][0].web_app.url,'https://test.example.com?room=room-id')
    async def test_forwarded_old_invitation_extracts_key_without_retyping(self):
        message=self.message('Lesson\nhttps://t.me/test_bot?start=join_'+TOKEN+'\nAccessKey: Saved_KEY')
        state=SimpleNamespace(get_data=AsyncMock(return_value={'invitation':{'payload':'join_'+TOKEN}}),clear=AsyncMock())
        with patch.object(bot,'joined',new_callable=AsyncMock) as joined:
            await bot.key_input(message,state)
            self.assertEqual(joined.call_args.args[1]['key'],'Saved_KEY')
        state.clear.assert_awaited_once()
    async def test_list_shaped_api_error_is_a_readable_value_error(self):
        response=httpx.Response(400,json=['Dars tugagan.'],request=httpx.Request('POST','http://backend/api/join'))
        with patch.object(bot.http,'request',new_callable=AsyncMock,return_value=response):
            with self.assertRaisesRegex(ValueError,'Dars tugagan'):
                await bot.call(SimpleNamespace(id=42),'POST','/join',{})

    async def test_bot_commands_reject_non_uuid_room_ids_before_internal_call(self):
        with patch.object(bot,'call',new_callable=AsyncMock) as call,patch.object(bot,'register',new_callable=AsyncMock):
            await bot.invite(self.message('/invite ../../internal/identity'))
            await bot.role(self.message('/promote ../internal/browser-login/x 42'))
            await bot.bind(SimpleNamespace(text='/bind ../internal/identity',chat=SimpleNamespace(id=-100),from_user=SimpleNamespace(id=42,first_name='Teacher'),answer=AsyncMock()))
            inline_query=SimpleNamespace(query='../internal/identity',from_user=SimpleNamespace(id=42),answer=AsyncMock())
            await bot.inline(inline_query)
            call.assert_not_called()
            self.assertEqual(inline_query.answer.call_args.args[0],[])

    async def test_pick_start_rejects_malformed_token_before_internal_call(self):
        state=SimpleNamespace(clear=AsyncMock(),set_state=AsyncMock(),update_data=AsyncMock())
        message=self.message('/start pick_../../internal/identity')
        with patch.object(bot,'register',new_callable=AsyncMock),patch.object(bot,'call',new_callable=AsyncMock) as call:
            await bot.start(message,state)
            call.assert_not_called()

    async def test_my_chat_member_syncs_group_status_to_backend(self):
        event=SimpleNamespace(
            chat=SimpleNamespace(id=-100999888,title='Biologiya guruhi',type='supergroup'),
            new_chat_member=SimpleNamespace(status='administrator'),
            from_user=SimpleNamespace(id=42),
            bot=SimpleNamespace(send_message=AsyncMock()),
        )
        with patch.object(bot.http,'post',new_callable=AsyncMock) as post:
            await bot.group_status(event)
            post.assert_awaited_once()
            self.assertTrue(post.call_args.args[0].endswith('/internal/groups/sync'))
            self.assertEqual(post.call_args.kwargs['json']['bot_status'],'administrator')
            self.assertEqual(post.call_args.kwargs['json']['chat_id'],-100999888)
        event.bot.send_message.assert_awaited_once()

    async def test_group_membership_required_shows_group_button_and_preserves_key_state(self):
        state=SimpleNamespace(clear=AsyncMock(),set_state=AsyncMock(),update_data=AsyncMock(),get_data=AsyncMock(return_value={'invitation':{'payload':'join_'+TOKEN}}))
        message=self.message('/start '+PAYLOAD)
        err=ValueError('Bu dars faqat «11-B» guruhi a’zolari uchun.')
        err.data={'code':'group_membership_required','group_title':'11-B','invite_link':'https://t.me/+JoinGroup'}
        with patch.object(bot,'register',new_callable=AsyncMock),patch.object(bot,'joined',new_callable=AsyncMock,side_effect=err):
            await bot.start(message,state)
        markup=message.answer.call_args.kwargs['reply_markup']
        self.assertEqual(markup.inline_keyboard[0][0].url,'https://t.me/+JoinGroup')

        key_state=SimpleNamespace(clear=AsyncMock(),get_data=AsyncMock(return_value={'invitation':{'payload':'join_'+TOKEN}}))
        key_msg=self.message('Saved_KEY')
        with patch.object(bot,'joined',new_callable=AsyncMock,side_effect=err):
            await bot.key_input(key_msg,key_state)
        key_state.clear.assert_not_awaited()
        self.assertEqual(key_msg.answer.call_args.kwargs['reply_markup'].inline_keyboard[0][0].url,'https://t.me/+JoinGroup')

    async def test_call_wraps_http_errors_and_rooms_batches_into_single_message(self):
        request=httpx.Request('GET','http://backend/api/rooms')
        with patch.object(bot.http,'request',new_callable=AsyncMock,side_effect=httpx.ConnectError('down',request=request)):
            with self.assertRaisesRegex(ValueError,'Server bilan bog‘lanishda xato'):
                await bot.call(SimpleNamespace(id=42),'GET','/rooms')

        msg=self.message('/rooms')
        rooms_data=[{'id':f'id-{i}','title':f'Lesson {i}','ended':False} for i in range(25)]
        with patch.object(bot,'register',new_callable=AsyncMock),patch.object(bot,'call',new_callable=AsyncMock,return_value=rooms_data):
            await bot.rooms(msg)
        msg.answer.assert_awaited_once()
        self.assertEqual(len(msg.answer.call_args.kwargs['reply_markup'].inline_keyboard),20)

    async def test_my_chat_member_ignores_send_errors_and_duplicate_admin_updates(self):
        event=SimpleNamespace(
            chat=SimpleNamespace(id=-100999888,title='Biologiya guruhi',type='supergroup'),
            old_chat_member=SimpleNamespace(status='member'),
            new_chat_member=SimpleNamespace(status='administrator'),
            from_user=SimpleNamespace(id=42),
            bot=SimpleNamespace(send_message=AsyncMock()),
        )
        with patch.object(bot.http,'post',new_callable=AsyncMock):
            await bot.group_status(event)
        event.bot.send_message.assert_not_awaited()

        fresh_event=SimpleNamespace(
            chat=SimpleNamespace(id=-100999888,title='Biologiya guruhi',type='supergroup'),
            old_chat_member=SimpleNamespace(status='left'),
            new_chat_member=SimpleNamespace(status='member'),
            from_user=SimpleNamespace(id=42),
            bot=SimpleNamespace(send_message=AsyncMock(side_effect=RuntimeError('no send rights'))),
        )
        with patch.object(bot.http,'post',new_callable=AsyncMock):
            await bot.group_status(fresh_event)

    async def test_resolve_tunnel_ip_retries_transient_dns_failure(self):
        import socket
        with patch.object(bot.socket,'gethostbyname',side_effect=[socket.gaierror(11001,'temporary'),'104.16.230.132']):
            ip=await bot.resolve_tunnel_ip('demo.trycloudflare.com',attempts=3,delay=0)
        self.assertEqual(ip,'104.16.230.132')

    async def test_joined_registers_before_join_and_includes_last_name(self):
        events=[]
        user=SimpleNamespace(id=42,first_name='Ali',last_name='Valiyev')
        message=SimpleNamespace(text='',from_user=user,answer=AsyncMock())
        async def fake_call(u,method,path,data=None):
            events.append(path)
            if path=='/internal/identity':
                self.assertEqual(data,{'id':42,'first_name':'Ali','last_name':'Valiyev'})
                return {'id':1,'login_code':'code-1'}
            return {'id':'room-1','title':'Lesson','ended':False,'already_member':False}
        with patch.object(bot,'call',new_callable=AsyncMock,side_effect=fake_call):
            await bot.joined(message,{'payload':PAYLOAD})
        self.assertEqual(events,['/internal/identity','/join'])

    async def test_empty_rooms_and_new_user_start_show_registration_contact(self):
        state=SimpleNamespace(clear=AsyncMock(),set_state=AsyncMock(),update_data=AsyncMock())
        start_msg=self.message('/start')
        with patch.object(bot,'register',new_callable=AsyncMock,return_value={'login_code':'code-1'}),patch.object(bot,'call',new_callable=AsyncMock,return_value=[]):
            await bot.start(start_msg,state)
        self.assertEqual(start_msg.answer.call_args.args[0],bot.NO_ROOMS_TEXT)

        rooms_msg=self.message('/rooms')
        with patch.object(bot,'register',new_callable=AsyncMock),patch.object(bot,'call',new_callable=AsyncMock,return_value=[]):
            await bot.rooms(rooms_msg)
        self.assertEqual(rooms_msg.answer.call_args.args[0],bot.NO_ROOMS_TEXT)

    async def test_delete_room_command_validates_uuid_and_calls_backend(self):
        bad_msg=self.message('/delete ../bad')
        with patch.object(bot,'register',new_callable=AsyncMock) as register,patch.object(bot,'call',new_callable=AsyncMock) as call:
            await bot.delete_room(bad_msg)
            register.assert_not_called()
            call.assert_not_called()

        room_id='11111111-1111-1111-1111-111111111111'
        ok_msg=self.message('/delete '+room_id)
        with patch.object(bot,'register',new_callable=AsyncMock),patch.object(bot,'call',new_callable=AsyncMock,return_value={'ok':True}) as call:
            await bot.delete_room(ok_msg)
            call.assert_awaited_once_with(ok_msg.from_user,'DELETE',f'/rooms/{room_id}')
        self.assertEqual(ok_msg.answer.call_args.args[0],'Xona o‘chirildi.')

    async def test_sync_bot_info_pushes_live_username_to_backend(self):
        fake_bot=SimpleNamespace(get_me=AsyncMock(return_value=SimpleNamespace(username='Jamshidaudiochatbot')))
        ok_resp=httpx.Response(200,json={'ok':True},request=httpx.Request('POST','http://backend/api/internal/bot-info'))
        with patch.object(bot.http,'post',new_callable=AsyncMock,return_value=ok_resp) as post:
            await bot.sync_bot_info(fake_bot,attempts=2,delay=0)
        post.assert_awaited_once()
        self.assertTrue(post.call_args.args[0].endswith('/internal/bot-info'))
        self.assertEqual(post.call_args.kwargs['json'],{'username':'Jamshidaudiochatbot'})
