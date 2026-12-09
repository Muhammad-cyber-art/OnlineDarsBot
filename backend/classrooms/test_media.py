from django.test import TestCase, override_settings
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from .models import LessonRoom, RoomMembership

@override_settings(ALLOWED_HOSTS=['testserver','127.0.0.1'], LIVEKIT_API_KEY='key', LIVEKIT_API_SECRET='x'*40)
class MediaConfigurationTests(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create(username='media-teacher',telegram_id=908,is_teacher=True)
        self.room=LessonRoom.objects.create(teacher=self.user,title='Media')
        RoomMembership.objects.create(room=self.room,user=self.user,role='teacher',can_mic=True,can_screen=True)
        self.client=APIClient()
        self.client.force_authenticate(self.user)
        self.url=f'/api/rooms/{self.room.pk}/token'

    @override_settings(LOCAL_DEV=True,LIVEKIT_PUBLIC_URL='ws://127.0.0.1:7880')
    def test_only_loopback_http_accepts_local_websocket(self):
        result=self.client.post(self.url,HTTP_HOST='127.0.0.1:5174')
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.data['url'],'ws://127.0.0.1:7880')
        self.assertEqual(self.client.post(self.url,secure=True,HTTP_HOST='127.0.0.1:5174').status_code,503)
        self.assertEqual(self.client.post(self.url).status_code,503)

    @override_settings(LOCAL_DEV=False,LIVEKIT_PUBLIC_URL='ws://127.0.0.1:7880')
    def test_production_rejects_insecure_websocket_even_over_http(self):
        self.assertEqual(self.client.post(self.url).status_code,503)

    @override_settings(LOCAL_DEV=False,LIVEKIT_PUBLIC_URL='wss://rtc.school.example')
    def test_production_returns_configured_wss(self):
        result=self.client.post(self.url,secure=True)
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.data['url'],'wss://rtc.school.example')

    @override_settings(LOCAL_DEV=False,LIVEKIT_PUBLIC_URL='wss://localhost:7880')
    def test_public_wss_cannot_point_to_client_loopback(self):
        self.assertEqual(self.client.post(self.url,secure=True).status_code,503)
