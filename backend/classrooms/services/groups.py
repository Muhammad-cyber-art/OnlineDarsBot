import logging
from asgiref.sync import async_to_sync
from django.core.cache import cache
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from ..models import LessonRoom, TelegramGroup
from ..permissions import membership
from . import invites
from .telegram import check_group_member, group_details, inspect_group, send_group_invite, leave_group

log = logging.getLogger(__name__)
ACTIVE_BOT_STATUSES = ('administrator', 'member', 'restricted')
GROUP_MEMBER_CACHE_TTL = 90
GROUP_MEMBER_NEGATIVE_CACHE_TTL = 15


def member_cache_key(chat_id, telegram_id):
    return f'tg-group-member:{chat_id}:{telegram_id}'


class GroupMembershipRequired(PermissionDenied):
    def __init__(self, group_title, invite_link=''):
        message = f"Bu dars faqat «{group_title}» Telegram guruhi a’zolari uchun mo‘ljallangan. Avval guruhga qo‘shiling, so‘ng qayta urinib ko‘ring."
        super().__init__({
            'detail': message,
            'code': 'group_membership_required',
            'group_title': group_title,
            'invite_link': invite_link,
        })


def enforced_group(room):
    if not getattr(room, 'require_group_membership', True):
        return None
    if not room.group_id:
        return None
    group = room.group
    if not group or not group.is_active:
        return None
    return group.chat_id, (group.title or room.telegram_chat_title or 'Telegram guruh'), (group.invite_link or '')


def verify_group_membership(room, actor):
    target = enforced_group(room)
    if not target:
        return
    if actor.pk == room.teacher_id:
        return
    chat_id, group_title, invite_link = target
    if actor.telegram_id <= 0:
        raise GroupMembershipRequired(group_title, invite_link)
    key = member_cache_key(chat_id, actor.telegram_id)
    cached = cache.get(key)
    if cached is True:
        return
    if cached is False:
        raise GroupMembershipRequired(group_title, invite_link)
    try:
        allowed = async_to_sync(check_group_member)(chat_id, actor.telegram_id)
    except Exception as exc:
        log.warning('Telegram group membership check failed for chat %s (%s)', chat_id, type(exc).__name__)
        error = APIException('Telegram guruhi a’zoligini tekshirib bo‘lmadi. Birozdan keyin qayta urinib ko‘ring.')
        error.status_code = 503
        raise error from None
    cache.set(key, bool(allowed), GROUP_MEMBER_CACHE_TTL if allowed else GROUP_MEMBER_NEGATIVE_CACHE_TTL)
    if not allowed:
        raise GroupMembershipRequired(group_title, invite_link)


def sync_from_bot(chat_id, title='', chat_type='group', bot_status='member', actor_telegram_id=None, member_count=None, invite_link=None):
    active = bot_status in ACTIVE_BOT_STATUSES
    clean_title = (title or 'Telegram guruh')[:255]
    with transaction.atomic():
        defaults = {
            'title': clean_title,
            'chat_type': chat_type if chat_type in ('group', 'supergroup') else 'group',
            'bot_status': bot_status[:20],
            'is_active': active,
        }
        existing = TelegramGroup.objects.filter(chat_id=chat_id).only('added_by_telegram_id').first()
        if actor_telegram_id and actor_telegram_id > 0 and (not existing or existing.added_by_telegram_id is None):
            defaults['added_by_telegram_id'] = actor_telegram_id
        if member_count is not None:
            defaults['member_count'] = member_count
        if invite_link is not None:
            defaults['invite_link'] = invite_link[:255]
        group, _ = TelegramGroup.objects.update_or_create(chat_id=chat_id, defaults=defaults)
        if not active:
            LessonRoom.objects.filter(telegram_chat_id=chat_id).update(group=None, telegram_chat_id=None, telegram_chat_title='')
        elif clean_title:
            LessonRoom.objects.filter(telegram_chat_id=chat_id).update(group=group, telegram_chat_title=clean_title)
    return group


def bind_group(room_id, actor, chat_id, require_group_membership=None):
    if actor.telegram_id <= 0:
        raise ValidationError('Lokal demo hisobi haqiqiy Telegram guruhini bog‘lay olmaydi.')
    room = get_object_or_404(LessonRoom, pk=room_id)
    membership(room, actor, manage=True)
    details = async_to_sync(group_details)(chat_id, actor.telegram_id)
    if not details:
        raise PermissionDenied('Guruh bog‘lanmadi. Siz va bot shu guruhda administrator bo‘lishingiz kerak.')
    title = details['title'][:255]
    with transaction.atomic():
        room = LessonRoom.objects.select_for_update().get(pk=room_id)
        membership(room, actor, manage=True)
        group, _ = TelegramGroup.objects.update_or_create(
            chat_id=chat_id,
            defaults={
                'title': title,
                'chat_type': details.get('chat_type', 'supergroup' if str(chat_id).startswith('-100') else 'group'),
                'bot_status': 'administrator',
                'is_active': True,
                'invite_link': details.get('invite_link', '')[:255],
                'added_by_telegram_id': actor.telegram_id,
            },
        )
        room.group = group
        room.telegram_chat_id = chat_id
        room.telegram_chat_title = title
        update_fields = ['group', 'telegram_chat_id', 'telegram_chat_title']
        if require_group_membership is not None:
            room.require_group_membership = bool(require_group_membership)
            update_fields.append('require_group_membership')
        room.save(update_fields=update_fields)
    return {'chat_id': chat_id, 'title': room.telegram_chat_title, 'require_group_membership': room.require_group_membership}


def unbind_group(room_id, actor, chat_id=None):
    with transaction.atomic():
        room = get_object_or_404(LessonRoom.objects.select_for_update(), pk=room_id)
        membership(room, actor, manage=True)
        if chat_id is not None and room.telegram_chat_id != chat_id and (not room.group_id or room.group.chat_id != chat_id):
            raise ValidationError('Bu xona tanlangan guruhga bog‘lanmagan.')
        room.group = None
        room.telegram_chat_id = None
        room.telegram_chat_title = ''
        room.save(update_fields=['group', 'telegram_chat_id', 'telegram_chat_title'])
    return {'ok': True}


def refresh_group(chat_id, actor):
    if actor.telegram_id <= 0:
        raise ValidationError('Lokal demo hisobi Telegram guruhlarini tekshira olmaydi.')
    group = get_object_or_404(TelegramGroup, chat_id=chat_id)
    info = async_to_sync(inspect_group)(chat_id, actor.telegram_id)
    if not info:
        raise ValidationError('Faqat Telegram guruhlari qo‘llab-quvvatlanadi.')
    if not info['is_active']:
        sync_from_bot(chat_id, title=group.title, chat_type=group.chat_type, bot_status=info['bot_status'])
        return {'group': TelegramGroup.objects.get(chat_id=chat_id), 'actor_is_admin': False}
    if not info['actor_is_admin']:
        raise PermissionDenied('Bu guruh holatini tekshirish uchun unda administrator bo‘lishingiz kerak.')
    updated = sync_from_bot(
        chat_id,
        title=info['title'],
        chat_type=info['chat_type'],
        bot_status=info['bot_status'],
        member_count=info['member_count'],
        invite_link=info.get('invite_link'),
    )
    return {'group': updated, 'actor_is_admin': True}


def send_invite_to_group(chat_id, room_id, actor):
    if actor.telegram_id <= 0:
        raise ValidationError('Lokal demo hisobi Telegram guruhiga xabar yubora olmaydi.')
    room = get_object_or_404(LessonRoom, pk=room_id)
    membership(room, actor, manage=True)
    if room.ended_at:
        raise ValidationError('Yakunlangan dars uchun taklif yuborib bo‘lmaydi.')
    details = async_to_sync(group_details)(chat_id, actor.telegram_id)
    if not details:
        raise PermissionDenied('Guruhga taklif yuborish uchun siz va bot guruhda administrator bo‘lishingiz kerak.')
    invite = invites.current(room) or invites.create(room.pk, actor, require_key=True)
    text = f"{invite['room_title']}\nDarsga qo‘shilish — tugmani bosing:\n{invite['deep_link']}"
    async_to_sync(send_group_invite)(chat_id, text, invite['deep_link'])
    sync_from_bot(
        chat_id,
        title=details['title'],
        chat_type=details.get('chat_type', 'group'),
        bot_status='administrator',
    )
    return {'ok': True, 'room_id': str(room.pk), 'room_title': room.title}


def remove_bot_from_group(chat_id, actor):
    if actor.telegram_id <= 0:
        raise ValidationError('Lokal demo hisobi guruhdan botni chiqara olmaydi.')
    group = get_object_or_404(TelegramGroup, chat_id=chat_id)
    info = async_to_sync(inspect_group)(chat_id, actor.telegram_id)
    if info and info['is_active'] and not info['actor_is_admin']:
        raise PermissionDenied('Botni guruhdan chiqarish uchun shu guruh administratori bo‘lishingiz kerak.')
    if info and info['is_active']:
        async_to_sync(leave_group)(chat_id)
    sync_from_bot(chat_id, title=group.title, chat_type=group.chat_type, bot_status='left')
    return {'ok': True}
