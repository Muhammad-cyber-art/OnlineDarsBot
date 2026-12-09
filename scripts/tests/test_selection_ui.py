import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'bot'))
from selection_ui import picker_keyboard

class TelegramPickerTests(unittest.TestCase):
    def test_admin_picker_requests_one_human_with_name(self):
        keyboard=picker_keyboard('admin',123)
        request=keyboard.keyboard[0][0].request_users
        self.assertEqual(request.request_id,123)
        self.assertFalse(request.user_is_bot)
        self.assertTrue(request.request_name)
        self.assertEqual(request.max_quantity,1)
    def test_group_picker_requests_admin_rights_and_group_title(self):
        request=picker_keyboard('group',124).keyboard[0][0].request_chat
        self.assertEqual(request.request_id,124)
        self.assertFalse(request.chat_is_channel)
        self.assertTrue(request.request_title)
        self.assertTrue(request.user_administrator_rights.can_manage_chat)
        self.assertTrue(request.bot_administrator_rights.can_manage_chat)
        self.assertFalse(request.bot_administrator_rights.can_delete_messages)
