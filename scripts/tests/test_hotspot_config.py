import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from env_config import local_config, set_tunnel_url

class HotspotConfigTests(TestCase):
    def config(self):
        return {'LOCAL_DEV':'1','DJANGO_SECRET_KEY':'x'*40,'BOT_INTERNAL_SECRET':'b'*40,
                'LIVEKIT_API_KEY':'test','LIVEKIT_API_SECRET':'s'*40,
                'LIVEKIT_URL':'http://127.0.0.1:7880','LIVEKIT_PUBLIC_URL':'wss://one.trycloudflare.com',
                'APP_URL':'https://one.trycloudflare.com','HOTSPOT_ENABLED':'1','TUNNEL_ENABLED':'1',
                'LOCAL_DEMO_ENABLED':'0','DEBUG':'0'}
    def test_hotspot_requires_matching_public_wss_and_closed_demo(self):
        values=self.config()
        with patch('env_config.read_config',return_value=values):
            self.assertEqual(local_config()['SQLITE_TEST'],'0')
            values['LIVEKIT_PUBLIC_URL']='wss://other.trycloudflare.com'
            with self.assertRaises(ValueError):local_config()
            values['LIVEKIT_PUBLIC_URL']='wss://one.trycloudflare.com'
            values['LOCAL_DEMO_ENABLED']='1'
            with self.assertRaises(ValueError):local_config()
    def test_tunnel_rotation_updates_media_url_in_same_operation(self):
        with patch('env_config.read_config',return_value=self.config()),patch('env_config.set_key') as write,patch('builtins.print'):
            set_tunnel_url('https://two.trycloudflare.com')
        pairs=[(call.args[1],call.args[2]) for call in write.call_args_list]
        self.assertIn(('APP_URL','https://two.trycloudflare.com'),pairs)
        self.assertIn(('LIVEKIT_PUBLIC_URL','wss://two.trycloudflare.com'),pairs)
    def test_single_computer_mode_still_accepts_only_loopback_socket(self):
        values=self.config();values['HOTSPOT_ENABLED']='0';values['LIVEKIT_PUBLIC_URL']='ws://127.0.0.1:7880'
        with patch('env_config.read_config',return_value=values):
            local_config()
            values['LIVEKIT_PUBLIC_URL']='ws://192.168.1.2:7880'
            with self.assertRaises(ValueError):local_config()
