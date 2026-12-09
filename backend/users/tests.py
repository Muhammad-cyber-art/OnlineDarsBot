from datetime import timedelta
from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from .models import User, BrowserLogin

@override_settings(BOT_USERNAME='browser_test_bot',BOT_INTERNAL_SECRET='bridge-secret',ALLOWED_HOSTS=['testserver'],TEACHER_IDS={200})
class BrowserLoginTests(TestCase):
    def setUp(self):
        cache.clear()
        self.teacher=User.objects.create(username='browser-teacher',telegram_id=200,display_name='Teacher',is_teacher=True)
        self.student=User.objects.create(username='browser-student',telegram_id=201,display_name='Student')
        self.client=APIClient()
    def create(self):
        response=self.client.post('/api/auth/browser',{},format='json')
        self.assertEqual(response.status_code,201)
        return response.data
    def bridge(self,value,user=None,action='approve'):
        user=user or self.teacher
        return self.client.post('/api/internal/browser-login/'+value['id'],{'action':action},format='json',
            HTTP_X_BOT_SECRET='bridge-secret',HTTP_X_TELEGRAM_ID=str(user.telegram_id))
    def complete(self,value,**extra):
        return self.client.post('/api/auth/browser/complete',{'id':value['id'],'verifier':value['verifier'],**extra},format='json')
    def test_browser_holds_secret_but_telegram_only_gets_challenge_id(self):
        value=self.create()
        self.assertEqual(len(value['verifier']),43)
        self.assertLessEqual(len('login_'+value['id']),64)
        self.assertNotIn(value['verifier'],value['deep_link'])
        self.assertNotEqual(BrowserLogin.objects.get(pk=value['id']).verifier_hash,value['verifier'])
        response=self.client.get('/api/internal/browser-login/'+value['id'],HTTP_X_BOT_SECRET='bridge-secret',HTTP_X_TELEGRAM_ID='200')
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.data['display_code'],value['display_code'])
        self.assertNotIn('verifier',response.data)
    def test_confirmation_required_and_only_original_browser_can_redeem_once(self):
        value=self.create()
        self.assertEqual(self.complete(value).status_code,202)
        self.assertEqual(self.bridge(value).status_code,200)
        self.assertIn(self.complete(value,verifier='z'*43).status_code,(401,403))
        response=self.complete(value)
        self.assertEqual(response.status_code,200)
        self.assertEqual(signing.loads(response.data['token'],salt='session')['uid'],self.teacher.pk)
        self.assertTrue(response.data['user']['is_teacher'])
        self.assertEqual(response['Cache-Control'],'no-store')
        self.assertEqual(self.complete(value).status_code,410)
    def test_public_bearer_cannot_approve_without_bot_secret(self):
        value=self.create()
        self.client.credentials(HTTP_AUTHORIZATION='Bearer '+signing.dumps({'uid':self.teacher.pk},salt='session'))
        response=self.client.post('/api/internal/browser-login/'+value['id'],{'action':'approve'},format='json')
        self.assertEqual(response.status_code,403)
        self.assertEqual(BrowserLogin.objects.get(pk=value['id']).status,'pending')
    def test_unknown_or_wrong_bot_secret_cannot_confirm(self):
        value=self.create()
        response=self.client.post('/api/internal/browser-login/'+value['id'],{'action':'approve'},format='json',
            HTTP_X_BOT_SECRET='wrong',HTTP_X_TELEGRAM_ID='200')
        self.assertIn(response.status_code,(401,403))
    def test_student_login_never_becomes_teacher(self):
        value=self.create();self.bridge(value,self.student)
        response=self.complete(value)
        self.assertEqual(response.data['user']['id'],self.student.pk)
        self.assertFalse(response.data['user']['is_teacher'])
    def test_denied_challenge_cannot_be_redeemed(self):
        value=self.create();self.bridge(value,action='deny')
        self.assertEqual(self.complete(value).status_code,403)
    def test_expired_challenge_cannot_be_confirmed_or_redeemed(self):
        value=self.create()
        BrowserLogin.objects.filter(pk=value['id']).update(expires_at=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.bridge(value).status_code,400)
        self.assertEqual(self.complete(value).status_code,410)
    def test_second_telegram_user_cannot_replace_approved_account(self):
        value=self.create();self.bridge(value,self.teacher)
        self.assertEqual(self.bridge(value,self.student).status_code,400)
        response=self.complete(value)
        self.assertEqual(response.data['user']['id'],self.teacher.pk)
    def test_disabled_user_cannot_redeem_previously_approved_challenge(self):
        value=self.create();self.bridge(value)
        self.teacher.is_active=False;self.teacher.save(update_fields=['is_active'])
        self.assertEqual(self.complete(value).status_code,403)
    def test_old_records_are_cleaned_without_deleting_active_challenges(self):
        old=self.create()
        BrowserLogin.objects.filter(pk=old['id']).update(expires_at=timezone.now()-timedelta(days=2))
        fresh=self.create()
        self.assertFalse(BrowserLogin.objects.filter(pk=old['id']).exists())
        self.assertTrue(BrowserLogin.objects.filter(pk=fresh['id']).exists())
    def test_login_creation_is_rate_limited(self):
        for _ in range(5):self.assertEqual(self.client.post('/api/auth/browser',{},format='json').status_code,201)
        self.assertEqual(self.client.post('/api/auth/browser',{},format='json').status_code,429)
    def test_refreshing_approval_does_not_mint_another_session(self):
        value=self.create()
        self.assertEqual(self.bridge(value).status_code,200)
        self.assertEqual(self.bridge(value).status_code,200)
        self.assertEqual(self.complete(value).status_code,200)
        self.assertEqual(self.bridge(value).status_code,400)
