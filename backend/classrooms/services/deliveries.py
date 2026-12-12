"""Bounded Telegram fan-out; only metadata/file_id are cached, never binary files."""
import asyncio
import time
import uuid
from datetime import datetime,timezone
from asgiref.sync import async_to_sync,sync_to_async
from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError,TelegramBadRequest,TelegramRetryAfter,TelegramNetworkError
from django.conf import settings
from django.core.cache import cache
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError,PermissionDenied
from ..models import LessonRoom,RoomMembership
from ..permissions import membership
from . import telegram

TTL=24*3600
SLOT='upload-slot'
def slot_key(room_id=None):return f'{SLOT}:{room_id}' if room_id else SLOT
def report_key(room_id,identifier):return f'file-delivery:{room_id}:{identifier}'
def index_key(room_id):return f'file-delivery-index:{room_id}'
def save(report):
    cache.set(report_key(report['room'],report['id']),report,TTL)

def targets(room,actor,target):
    if target=='group':
        if not room.telegram_chat_id:raise ValidationError('Avval Telegram guruhini bog‘lang.')
        return [{'chat_id':room.telegram_chat_id,'user_id':None,'name':room.telegram_chat_title or 'Bog‘langan guruh','status':'pending','message':''}]
    members=RoomMembership.objects.filter(room=room,kicked=False,user__is_active=True,user__telegram_id__gt=0).select_related('user')
    if target=='self':
        members=members.filter(user=actor)
    elif target!='all':
        try:
            target_id=int(target)
            if not 1<=target_id<=2**63-1:raise ValueError
            members=members.filter(user_id=target_id)
        except (TypeError,ValueError):raise ValidationError('Qabul qiluvchini ro‘yxatdan tanlang.')
    result=[{'chat_id':m.user.telegram_id,'user_id':m.user_id,'name':m.user.display_name,'status':'pending','message':''} for m in members]
    if not result:raise ValidationError('Yuborish uchun ruxsatli qabul qiluvchi topilmadi.')
    result.sort(key=lambda item:(item['user_id']!=actor.pk,item['user_id']))
    return result

def new_report(room,actor,upload,target,note,identifier):
    report={'id':identifier,'room':str(room.pk),'sender':actor.pk,'name':upload.name,'size':upload.size,'target':target,'note':note,
            'created':datetime.now(timezone.utc).isoformat(),'file_id':'','processing':False,'recipients':targets(room,actor,target)}
    save(report)
    index=cache.get(index_key(room.pk),[])
    identifiers=[identifier]+[value for value in index if value!=identifier]
    for old in identifiers[10:]:cache.delete(report_key(room.pk,old))
    cache.set(index_key(room.pk),identifiers[:10],TTL)
    return report

def get_report(room,identifier):
    report=cache.get(report_key(room.pk,identifier))
    if not report:raise ValidationError('Yuborish hisoboti eskirgan. Lokal faylni qayta tanlang.')
    if report.get('processing') and cache.get(slot_key(room.pk))!=report.get('lock'):
        report['processing']=False
        for recipient in report['recipients']:
            if recipient['status']=='sending':
                recipient.update(status='unknown',message='Natija aniqlanmadi. Telegram’da qabul qilinganini tekshiring.')
        save(report)
    return report

def public(report):
    counts={name:sum(item['status']==name for item in report['recipients']) for name in ('sent','failed','pending','skipped','unknown','sending')}
    complete=bool(report['file_id']) and all(item['status'] in ('sent','skipped') for item in report['recipients'])
    return {'id':report['id'],'name':report['name'],'size':report['size'],'target':report['target'],'created':report['created'],
            'total':len(report['recipients']),'delivered':counts['sent'],'failed':counts['failed'],'pending':counts['pending'],
            'skipped':counts['skipped'],'unknown':counts['unknown']+(0 if report['processing'] else counts['sending']),'complete':complete,'processing':report['processing'],
            'file_available':bool(report['file_id']),'can_retry':bool(report['file_id']) and not report['processing'] and bool(counts['pending']+counts['failed']),
            'recipients':[{'name':item['name'],'status':item['status'],'message':item['message']} for item in report['recipients']]}

def allowed(room_id,actor,recipient):
    if not RoomMembership.objects.filter(room_id=room_id,user=actor,kicked=False,role__in=('teacher','admin')).exists():
        return 'actor'
    if recipient['user_id'] is None:
        return 'ok' if LessonRoom.objects.filter(pk=room_id,telegram_chat_id=recipient['chat_id']).exists() else 'recipient'
    return 'ok' if RoomMembership.objects.filter(room_id=room_id,user_id=recipient['user_id'],kicked=False,user__is_active=True,user__telegram_id=recipient['chat_id']).exists() else 'recipient'

async def dispatch(report,room,actor,path=None,deadline=None):
    deadline=deadline or time.monotonic()+150
    caption=(room.title+'\n'+report['name']+('\n'+report['note'] if report['note'] else ''))[:1024]
    async with Bot(settings.BOT_TOKEN) as bot:
        for recipient in report['recipients']:
            if recipient['status'] not in ('pending','failed'):continue
            if time.monotonic()+3>=deadline:break
            access=await sync_to_async(allowed,thread_sensitive=True)(room.pk,actor,recipient)
            if access!='ok':
                recipient.update(status='skipped',message='Xonadagi ruxsat yoki guruh bog‘lanishi o‘zgargan.')
                save(report)
                continue
            recipient.update(status='sending',message='')
            save(report)
            try:
                async def send():
                    timeout=max(2,min(90,deadline-time.monotonic()))
                    if not report['file_id']:
                        if not path:raise ValueError('Local file is required')
                        report['file_id']=await asyncio.wait_for(telegram.deliver(path,recipient['chat_id'],caption,filename=report['name'],bot=bot),timeout)
                    else:
                        await bot.send_document(recipient['chat_id'],report['file_id'],caption=caption,request_timeout=min(20,timeout))
                try:
                    await send()
                except TelegramRetryAfter as error:
                    wait=error.retry_after
                    if wait>5 or time.monotonic()+wait+5>=deadline:
                        recipient.update(status='pending',message='Telegram kutishni so‘radi. Keyinroq qayta yuboring.')
                        save(report)
                        break
                    await asyncio.sleep(wait+0.2)
                    await send()
                recipient.update(status='sent',message='Yetkazildi.')
            except (TelegramForbiddenError,TelegramBadRequest):
                recipient.update(status='failed',message='Botga /start yuborish yoki bot blokini ochish kerak bo‘lishi mumkin.')
            except (TelegramNetworkError,TimeoutError,asyncio.TimeoutError):
                recipient.update(status='unknown',message='Tarmoq uzildi. Telegram’da qabul qilinganini tekshiring; avtomatik takror yuborilmaydi.')
            except Exception:
                recipient.update(status='failed',message='Yuborilmadi. Keyinroq qayta urinib ko‘ring.')
            save(report)
            await asyncio.sleep(0.08)
    return report

def acquire(room_id=None):
    token=uuid.uuid4().hex
    if not cache.add(slot_key(room_id),token,300):raise ValidationError('Boshqa fayl yuborilmoqda. Birozdan keyin qayta urinib ko‘ring.')
    return token

def release(token,room_id=None):
    key=slot_key(room_id)
    if cache.get(key)==token:cache.delete(key)

def run(report,room,actor,lock,path=None,deadline=None):
    report.update(processing=True,lock=lock);save(report)
    try:return async_to_sync(dispatch)(report,room,actor,path,deadline)
    finally:
        report['processing']=False;save(report)
