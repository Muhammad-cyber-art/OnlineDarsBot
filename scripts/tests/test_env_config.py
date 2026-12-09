import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from env_config import read_config, verify_bot

class EnvironmentTests(unittest.TestCase):
    def test_quotes_comments_empty_values_and_literal_expansion(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / '.env'
            file.write_text("TOKEN='secret#with spaces'\nTEACHER_IDS=\nLITERAL=\u0024{DO_NOT_EXPAND}\n", encoding='utf-8')
            values = read_config(file)
            self.assertEqual(values['TOKEN'], 'secret#with spaces')
            self.assertEqual(values['TEACHER_IDS'], '')
            self.assertEqual(values['LITERAL'], '\u0024{DO_NOT_EXPAND}')
    def test_missing_environment_has_clear_error(self):
        with self.assertRaisesRegex(ValueError, 'missing'):
            read_config(Path('does-not-exist.env'))
    @patch('env_config.read_config', return_value={'BOT_TOKEN': '123:private'})
    @patch('env_config.httpx.Client')
    def test_invalid_token_does_not_rewrite_configuration(self, client, config):
        client.return_value.__enter__.return_value.post.return_value.status_code = 401
        with patch('env_config.set_key') as write, patch('builtins.print') as output:
            self.assertEqual(verify_bot(), 1)
            write.assert_not_called()
            self.assertNotIn('123:private', str(output.call_args_list))
    @patch('env_config.read_config', return_value={'BOT_TOKEN':'123:private','TEACHER_IDS':''})
    @patch('env_config.httpx.Client')
    def test_getme_saves_username_without_sending_messages(self, client, config):
        response = client.return_value.__enter__.return_value.post.return_value
        response.status_code = 200
        response.is_success = True
        response.json.return_value = {'ok':True,'result':{'is_bot':True,'username':'test_bot'}}
        with patch('env_config.set_key') as write, patch('builtins.print') as output:
            self.assertEqual(verify_bot(),0)
            self.assertEqual(write.call_args.args[1:3],('BOT_USERNAME','test_bot'))
            self.assertNotIn('123:private', str(output.call_args_list))
        self.assertEqual(client.return_value.__enter__.return_value.post.call_count, 1)

class WebhookStatusTests(unittest.TestCase):
    @patch('env_config.read_config',return_value={'APP_URL':'https://test.trycloudflare.com'})
    @patch('env_config.telegram_request')
    def test_telegram_canonical_trailing_slash_is_accepted(self,request,config):
        from env_config import webhook_status
        request.side_effect=[{'url':'https://test.trycloudflare.com/telegram/webhook'}, {'web_app':{'url':'https://test.trycloudflare.com/'}}]
        with patch('builtins.print'):
            webhook_status()

if __name__ == '__main__':
    unittest.main()
