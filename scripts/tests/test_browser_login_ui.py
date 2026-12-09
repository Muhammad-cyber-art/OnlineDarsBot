import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'bot'))
from browser_login_ui import login_id_from_payload,login_keyboard,login_text

class BrowserLoginBotUiTests(unittest.TestCase):
    def test_deeplink_and_callbacks_fit_telegram_limits(self):
        token='a'*32
        self.assertEqual(login_id_from_payload('login_'+token),token)
        for row in login_keyboard(token).inline_keyboard:
            for button in row:
                self.assertLessEqual(len(button.callback_data.encode()),64)
                self.assertNotIn('verifier',button.callback_data)
    def test_bad_payloads_are_rejected(self):
        for value in ('login_bad','login_'+'x'*80,'pick_'+'x'*32):
            with self.assertRaises(ValueError):login_id_from_payload(value)
    def test_confirmation_text_identifies_the_request_being_approved(self):
        self.assertIn('123456',login_text('123456'))
        with self.assertRaises(ValueError):login_text('<html>')
