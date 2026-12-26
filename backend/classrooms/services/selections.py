"""Short-lived, actor-bound selection requests; only signed bot updates complete them."""
import secrets
from django.conf import settings
from django.core.cache import cache
from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from ..models import LessonRoom
from ..permissions import membership
from .groups import bind_group
from .roles import assign_admin
from users.views import current_bot_username

TTL=600
def key(token):return 'room-selection:'+token
def latest_key(room_id,user_id):return f'room-selection-latest:{room_id}:{user_id}'

def authorize(room,actor,kind):
    me=membership(room,actor,manage=True)
    if kind=='admin':
        if me.role!='teacher':raise PermissionDenied('Administratorni faqat o‘qituvchi tayinlaydi.')
        if room.ended_at:raise ValidationError('Dars tugagan.')
    return me

def create(room,actor,kind):
    authorize(room,actor,kind)
    bot_name=current_bot_username()
    if not bot_name:
        error=APIException('Telegram bot username sozlanmagan. BOT_USERNAME ni tekshiring.')
        error.status_code=503
        raise error
    token=secrets.token_urlsafe(24)
    context={'actor':actor.pk,'room':str(room.pk),'kind':kind,'request_id':secrets.randbelow(2**31-1)+1,'status':'pending'}
    previous=cache.get(latest_key(room.pk,actor.pk))
    if previous:cache.delete(key(previous))
    cache.set(key(token),context,TTL)
    cache.set(latest_key(room.pk,actor.pk),token,TTL)
    return {'token':token,'deep_link':f'https://t.me/{bot_name}?start=pick_{token}','expires_in':TTL,**public(context)}

def context_for(token,actor,room_id=None):
    context=cache.get(key(token))
    if not context:raise ValidationError('Tanlov eskirgan. Xonada tanlash tugmasini qayta bosing.')
    if context['actor']!=actor.pk:raise PermissionDenied('Bu tanlov boshqa foydalanuvchiga tegishli.')
    if room_id is not None and context['room']!=str(room_id):raise PermissionDenied('Tanlov boshqa xonaga tegishli.')
    room=get_object_or_404(LessonRoom,pk=context['room'])
    authorize(room,actor,context['kind'])
    return context,room

def public(context):
    return {name:context[name] for name in ('kind','status','result') if name in context}

def latest(room_id,actor):
    token=cache.get(latest_key(room_id,actor.pk))
    data=cache.get(key(token)) if token else None
    return {'token':token,**public(data)} if data else None

def complete(token,actor,data):
    context,room=context_for(token,actor)
    if context['status']!='pending':raise ValidationError('Bu tanlov allaqachon yakunlangan.')
    if data.get('request_id')!=context['request_id']:raise ValidationError('Tanlov so‘rovi mos kelmadi.')
    lock='room-selection-lock:'+token
    if not cache.add(lock,True,120):raise ValidationError('Tanlov bajarilmoqda. Qayta urinib ko‘ring.')
    try:
        context,room=context_for(token,actor)
        if context['status']!='pending':raise ValidationError('Bu tanlov allaqachon yakunlangan.')
        if data.get('cancel'):
            context['status']='cancelled'
            context['result']={'message':'Tanlov bekor qilindi.'}
        elif context['kind']=='admin':
            telegram_id=data.get('user_id')
            if not telegram_id or telegram_id<=0 or data.get('chat_id'):
                raise ValidationError('Foydalanuvchini Telegram ro‘yxatidan tanlang.')
            # Selection came through the authenticated bot's users_shared update.
            # A previously unseen user may be assigned a role, but cannot be messaged
            # until they have started the bot themselves.
            with transaction.atomic():
                user,_=get_user_model().objects.get_or_create(telegram_id=telegram_id,defaults={
                    'username':f'tg_{telegram_id}',
                    'display_name':(' '.join(filter(None,[data.get('first_name'),data.get('last_name')])) or 'Telegram foydalanuvchisi')[:150],
                    'is_teacher':telegram_id in settings.TEACHER_IDS,
                })
                member=assign_admin(room.pk,actor,telegram_id,True)
            context['status']='completed'
            context['result']={'message':'Administrator tayinlandi.','name':member.user.display_name}
        else:
            chat_id=data.get('chat_id')
            if not chat_id or chat_id>=0 or data.get('user_id'):
                raise ValidationError('Telegram guruhini tanlang.')
            result=bind_group(room.pk,actor,chat_id)
            context['status']='completed'
            context['result']={'message':'Guruh bog‘landi.',**result}
        cache.set(key(token),context,TTL)
        return {'room_id':str(room.pk),**public(context)}
    finally:
        cache.delete(lock)
