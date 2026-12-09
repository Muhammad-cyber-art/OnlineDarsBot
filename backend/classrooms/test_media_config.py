from io import StringIO
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings

@override_settings(LOCAL_DEV=False,LOCAL_DEMO_ENABLED=False,DEBUG=False,
    APP_URL='https://lessons.school.test',LIVEKIT_PUBLIC_URL='wss://rtc.school.test',
    ALLOWED_HOSTS=['lessons.school.test'],LIVEKIT_API_KEY='lessonkey',LIVEKIT_API_SECRET='s'*40,
    DATABASES={'default':{'ENGINE':'django.db.backends.postgresql'}},
    CACHES={'default':{'BACKEND':'django.core.cache.backends.redis.RedisCache','LOCATION':'redis://redis:6379/1'}})
class ProductionMediaPreflightTests(SimpleTestCase):
    def test_public_configuration_passes_without_contacting_database_or_redis(self):
        output=StringIO()
        call_command('check_media_config',stdout=output)
        self.assertIn('passed',output.getvalue())

    @override_settings(LOCAL_DEV=True,LOCAL_DEMO_ENABLED=True)
    def test_demo_settings_cannot_pass_production_preflight(self):
        with self.assertRaisesMessage(CommandError,'LOCAL_DEV'):
            call_command('check_media_config',stdout=StringIO())

    @override_settings(LIVEKIT_PUBLIC_URL='ws://127.0.0.1:7880')
    def test_loopback_socket_cannot_pass_production_preflight(self):
        with self.assertRaisesMessage(CommandError,'LIVEKIT_PUBLIC_URL'):
            call_command('check_media_config',stdout=StringIO())
