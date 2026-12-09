import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'bot'))
with patch.dict(os.environ,{'BOT_TOKEN':'123456:test-token','BOT_USERNAME':'test_bot','APP_URL':'https://test.example.com','BOT_INTERNAL_SECRET':'test','LOCAL_DEV':'1'}):
    import main as picker_bot

class PickerUpdateTests(unittest.IsolatedAsyncioTestCase):
    async def test_old_keyboard_update_cannot_complete_a_new_request(self):
        message=SimpleNamespace(users_shared=SimpleNamespace(request_id=10,users=[SimpleNamespace(user_id=42,first_name='Chosen',last_name=None)]),answer=AsyncMock())
        state=SimpleNamespace(get_data=AsyncMock(return_value={'kind':'admin','request_id':11}),clear=AsyncMock())
        with patch.object(picker_bot,'call',new_callable=AsyncMock) as call:
            await picker_bot.selected_user(message,state)
            call.assert_not_called()
        state.clear.assert_not_called()
    async def test_valid_user_selection_uses_bound_token_and_clears_keyboard(self):
        message=SimpleNamespace(from_user=SimpleNamespace(id=1),users_shared=SimpleNamespace(request_id=11,users=[SimpleNamespace(user_id=42,first_name='Chosen',last_name=None)]),answer=AsyncMock())
        state=SimpleNamespace(get_data=AsyncMock(return_value={'kind':'admin','request_id':11,'selection_token':'bound-token'}),clear=AsyncMock())
        result={'room_id':'room-id','result':{'message':'Administrator tayinlandi.','name':'Chosen'}}
        with patch.object(picker_bot,'call',new_callable=AsyncMock,return_value=result) as call:
            await picker_bot.selected_user(message,state)
            self.assertEqual(call.call_args.args[2],'/internal/selections/bound-token')
            self.assertEqual(call.call_args.args[3]['request_id'],11)
            self.assertEqual(call.call_args.args[3]['user_id'],42)
        state.clear.assert_awaited_once()
        self.assertEqual(message.answer.await_count,2)
