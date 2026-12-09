from types import SimpleNamespace
import jwt
from django.test import SimpleTestCase, override_settings
from .services.livekit import token, sources

@override_settings(LIVEKIT_API_KEY='test-key',LIVEKIT_API_SECRET='s'*40)
class SourcePermissionTests(SimpleTestCase):
    def member(self,role,can_mic,can_screen):
        return SimpleNamespace(role=role,can_mic=can_mic,can_screen=can_screen,
            user_id=1,user=SimpleNamespace(display_name='Test user'),
            room=SimpleNamespace(livekit_name='isolated-test-room'))
    def test_screen_only_admin_keeps_microphone_restriction_in_jwt(self):
        member=self.member('admin',False,True)
        grants=jwt.decode(token(member),'s'*40,algorithms=['HS256'])['video']
        self.assertTrue(grants['canPublish'])
        self.assertEqual(grants['canPublishSources'],['screen_share','screen_share_audio'])
        self.assertFalse(grants['canPublishData'])
    def test_role_does_not_bypass_explicit_source_permissions(self):
        for role in ['admin','student']:
            self.assertEqual(sources(self.member(role,False,True)),['screen_share','screen_share_audio'])
            self.assertEqual(sources(self.member(role,True,False)),['microphone'])
            self.assertEqual(sources(self.member(role,False,False)),[])
