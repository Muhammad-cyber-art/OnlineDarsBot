"""Browser-held verifier plus explicit Telegram confirmation; no background polling."""
import hashlib
import secrets
from datetime import timedelta
from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.exceptions import AuthenticationFailed, ValidationError, PermissionDenied
from rest_framework.throttling import ScopedRateThrottle
from .models import BrowserLogin, User
from .views import current_bot_username, session

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def context(login):
    if login.expires_at<=timezone.now():
        raise ValidationError('Kirish so‘rovining muddati tugagan. Brauzerda yangisini boshlang.')
    return {'id':login.pk,'status':login.status,'display_code':login.display_code,'expires_at':login.expires_at}

class BrowserLoginStartView(APIView):
    permission_classes=[AllowAny]
    authentication_classes=[]
    throttle_classes=[ScopedRateThrottle]
    throttle_scope='browser_create'
    def post(self,request):
        bot_name=current_bot_username()
        if not bot_name:
            return Response({'detail':'Telegram bot hali sozlanmagan.'},status=503)
        # Bounded opportunistic cleanup, without an extra worker.
        old=list(BrowserLogin.objects.filter(expires_at__lt=timezone.now()-timedelta(days=1)).values_list('pk',flat=True)[:200])
        if old:BrowserLogin.objects.filter(pk__in=old).delete()
        verifier=secrets.token_urlsafe(32)
        login=BrowserLogin.objects.create(verifier_hash=digest(verifier),display_code=f'{secrets.randbelow(1000000):06d}')
        response=Response({**context(login),'verifier':verifier,
            'deep_link':f'https://t.me/{bot_name}?start=login_{login.pk}'},status=201)
        response['Cache-Control']='no-store'
        return response

class BrowserLoginCompleteView(APIView):
    permission_classes=[AllowAny]
    authentication_classes=[]
    throttle_classes=[ScopedRateThrottle]
    throttle_scope='browser_complete'
    def post(self,request):
        verifier=request.data.get('verifier')
        login_id=str(request.data.get('id',''))[:64]
        if not isinstance(verifier,str) or len(verifier)!=43 or '\x00' in login_id:
            raise AuthenticationFailed('Kirish so‘rovi haqiqiy emas.')
        with transaction.atomic():
            login=get_object_or_404(BrowserLogin.objects.select_for_update(),pk=login_id)
            if login.status=='consumed':
                return Response({'detail':'Bu kirish so‘rovi ishlatilgan. Yangisini boshlang.'},status=410)
            if not secrets.compare_digest(login.verifier_hash,digest(verifier)):
                raise AuthenticationFailed('Kirish so‘rovi shu brauzerga tegishli emas.')
            if login.expires_at<=timezone.now():
                return Response({'detail':'Kirish muddati tugagan. Qayta urinib ko‘ring.'},status=410)
            if login.status=='pending':
                return Response({'status':'pending'},status=202)
            if login.status=='denied':
                raise PermissionDenied('Telegram’da kirish rad etildi.')
            user=User.objects.filter(pk=login.confirmed_by_id,is_active=True,telegram_id__gt=0).first()
            if not user:
                raise PermissionDenied('Bu hisob bilan kirib bo‘lmaydi.')
            changed=BrowserLogin.objects.filter(pk=login.pk,status='approved',verifier_hash=login.verifier_hash).update(status='consumed',verifier_hash='')
            if changed!=1:
                return Response({'detail':'Kirish so‘rovi allaqachon yakunlangan.'},status=410)
            response=Response(session(user))
            response['Cache-Control']='no-store'
            return response

class BrowserLoginBridgeView(APIView):
    def check_bot(self,request):
        if (not settings.BOT_INTERNAL_SECRET or not secrets.compare_digest(request.headers.get('X-Bot-Secret',''),settings.BOT_INTERNAL_SECRET)
                or request.user.telegram_id<=0 or not request.user.is_active):
            raise PermissionDenied('Faqat Telegram bot tasdiqlashi mumkin.')
    def get(self,request,login_id):
        self.check_bot(request)
        login=get_object_or_404(BrowserLogin,pk=login_id)
        if login.confirmed_by_id and login.confirmed_by_id!=request.user.pk:
            raise PermissionDenied('Bu so‘rov boshqa hisobda yakunlangan.')
        return Response(context(login))
    def post(self,request,login_id):
        self.check_bot(request)
        action=request.data.get('action')
        if action not in ('approve','deny'):
            raise ValidationError('Tasdiqlash yoki rad etishni tanlang.')
        with transaction.atomic():
            login=get_object_or_404(BrowserLogin.objects.select_for_update(),pk=login_id)
            context(login)
            if login.status!='pending':
                if login.status=='approved' and login.confirmed_by_id==request.user.pk and action=='approve':
                    return Response({'status':'approved'})
                raise ValidationError('Kirish so‘rovi allaqachon yakunlangan.')
            state='approved' if action=='approve' else 'denied'
            changed=BrowserLogin.objects.filter(pk=login.pk,status='pending').update(status=state,confirmed_by=request.user)
            if changed!=1:raise ValidationError('Kirish so‘rovi allaqachon yakunlangan.')
            return Response({'status':state})
