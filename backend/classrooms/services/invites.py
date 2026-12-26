"""Reusable invitations with a compact, signed entry credential; no plaintext keys stored."""
import base64
import re
import secrets
from datetime import timedelta
from django.conf import settings
from django.contrib.auth.hashers import check_password,make_password
from django.core.cache import cache
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.crypto import salted_hmac,constant_time_compare
from rest_framework.exceptions import APIException,PermissionDenied,ValidationError,NotFound
from ..models import LessonRoom,RoomInvite,RoomMembership
from ..permissions import membership
from users.views import current_bot_username

SMART=re.compile(r'^join_1_([A-Za-z0-9_-]{32,40})_([A-Za-z0-9_-]{16})$')
LEGACY=re.compile(r'^join_([A-Za-z0-9_-]{1,40})$')

def parse_payload(payload):
    match=SMART.fullmatch(payload)
    if match:return {'token':match[1],'proof':match[2]}
    match=LEGACY.fullmatch(payload)
    if match:return {'token':match[1],'proof':''}
    raise ValidationError('Taklif havolasi noto‘g‘ri yoki to‘liq nusxalanmagan.')

def proof_for(invite):
    value=f'{invite.room_id}|{invite.token}|{invite.key_hash}'
    digest=salted_hmac('classrooms.invite.v1',value,secret=settings.SECRET_KEY,algorithm='sha256').digest()[:12]
    return base64.urlsafe_b64encode(digest).decode('ascii')

def serialize(invite,room,key=None):
    payload=f'join_1_{invite.token}_{proof_for(invite)}'
    bot_name=current_bot_username()
    if not bot_name:
        error=APIException('Telegram bot username sozlanmagan. BOT_USERNAME ni tekshiring.')
        error.status_code=503
        raise error
    result={'token':invite.token,'join_payload':payload,'key_required':bool(invite.key_hash),
            'deep_link':f'https://t.me/{bot_name}?start={payload}',
            'manual_link':f'https://t.me/{bot_name}?start=join_{invite.token}',
            'expires_at':invite.expires_at,'room_id':str(room.pk),'room_title':room.title}
    if key is not None:result['key']=key
    return result

def current(room):
    if room.ended_at:return None
    invite=room.invites.filter(active=True,expires_at__gt=timezone.now()).only('token','key_hash','expires_at','room_id').order_by('-expires_at').first()
    return serialize(invite,room) if invite else None

@transaction.atomic
def create(room_id,actor,require_key=True,hours=24):
    room=get_object_or_404(LessonRoom.objects.select_for_update(),pk=room_id)
    membership(room,actor,manage=True)
    if room.ended_at:raise ValidationError('Dars tugagan.')
    key=secrets.token_urlsafe(9) if require_key else ''
    room.invites.update(active=False)
    invite=RoomInvite.objects.create(room=room,key_hash=make_password(key) if key else '',expires_at=timezone.now()+timedelta(hours=hours))
    return serialize(invite,room,key)

def room_response(room,member,existing):
    return {'id':str(room.pk),'title':room.title,'ended':bool(room.ended_at),'role':member.role,'already_member':existing}

@transaction.atomic
def join(actor,data):
    from .groups import verify_group_membership
    invite=get_object_or_404(RoomInvite,token=data['token'])
    room=LessonRoom.objects.select_for_update().get(pk=invite.room_id)
    member=RoomMembership.objects.filter(room=room,user=actor).first()
    if member:
        if member.kicked:raise PermissionDenied('Siz bu xonadan chiqarilgansiz.')
        if not room.ended_at:
            verify_group_membership(room,actor)
        # Revoking an invitation does not revoke an already admitted membership.
        return room_response(room,member,True)
    invite.refresh_from_db()
    if not invite.active or invite.expires_at<=timezone.now():
        raise NotFound('Taklif muddati tugagan yoki yangilangan. Yangi havolani so‘rang.')
    if room.ended_at:raise ValidationError('Dars tugagan.')
    if data.get('proof'):
        if not constant_time_compare(proof_for(invite),data['proof']):
            raise ValidationError({'proof':'Taklif haqiqiy emas yoki yangilangan. Yangi havolani oching.'})
    elif invite.key_hash:
        attempt=f'join:{actor.pk}:{invite.pk}'
        count=cache.get(attempt,0)
        if count>=5:raise PermissionDenied('Urinishlar ko‘p. 10 daqiqadan keyin qayta urinib ko‘ring yoki to‘liq taklif havolasini oching.')
        if not check_password(data.get('key',''),invite.key_hash):
            cache.set(attempt,count+1,600)
            raise ValidationError({'key':'AccessKey kerak yoki noto‘g‘ri. To‘liq taklifni ham yuborishingiz mumkin.'})
        cache.delete(attempt)
    verify_group_membership(room,actor)
    member=RoomMembership.objects.create(room=room,user=actor)
    return room_response(room,member,False)

@transaction.atomic
def revoke(room_id,actor):
    room=get_object_or_404(LessonRoom.objects.select_for_update(),pk=room_id)
    membership(room,actor,manage=True)
    room.invites.filter(active=True).update(active=False)
