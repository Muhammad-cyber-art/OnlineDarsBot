from aiogram import Bot
from aiogram.types import FSInputFile
from django.conf import settings
async def _bot_id(bot):
    if getattr(bot, 'id', None):
        return bot.id
    return (await bot.get_me(request_timeout=15)).id


async def send_personal_recording(
    path,
    telegram_id,
    caption,
    filename,
    kind='document',
    duration=None,
    title=None,
    width=None,
    height=None,
):
    input_file = FSInputFile(path, filename=filename)
    clean_caption = (caption or '')[:1024]
    async with Bot(settings.BOT_TOKEN) as bot:
        if kind == 'audio':
            await bot.send_audio(
                telegram_id,
                input_file,
                caption=clean_caption,
                title=(title or '')[:64] or None,
                duration=int(duration) if duration else None,
                request_timeout=180,
            )
        elif kind == 'video':
            await bot.send_video(
                telegram_id,
                input_file,
                caption=clean_caption,
                duration=int(duration) if duration else None,
                width=int(width) if width else None,
                height=int(height) if height else None,
                supports_streaming=True,
                request_timeout=180,
            )
        else:
            await bot.send_document(
                telegram_id,
                input_file,
                caption=clean_caption,
                request_timeout=180,
            )
async def verify_group(chat_id, telegram_id):
    async with Bot(settings.BOT_TOKEN) as bot:
        member = await bot.get_chat_member(chat_id, telegram_id)
        own = await bot.get_chat_member(chat_id, await _bot_id(bot))
        return member.status in ('creator', 'administrator') and own.status == 'administrator'

def _chat_invite_link(chat):
    link = getattr(chat, 'invite_link', '') or ''
    if not link and getattr(chat, 'username', None):
        link = f'https://t.me/{chat.username}'
    return link[:255] if link.startswith('https://t.me/') else ''


async def group_details(chat_id,telegram_id):
    import asyncio
    from aiogram.exceptions import TelegramBadRequest,TelegramForbiddenError,TelegramNetworkError
    from rest_framework.exceptions import APIException
    async with Bot(settings.BOT_TOKEN) as bot:
        try:
            bot_id = await _bot_id(bot)
            member,own,chat=await asyncio.gather(bot.get_chat_member(chat_id,telegram_id,request_timeout=15),bot.get_chat_member(chat_id,bot_id,request_timeout=15),bot.get_chat(chat_id,request_timeout=15))
            if member.status in ('creator','administrator') and own.status=='administrator' and chat.type in ('group','supergroup'):
                return {'id':chat_id,'title':chat.title or 'Telegram guruh','chat_type':chat.type,'invite_link':_chat_invite_link(chat)}
            return None
        except (TelegramBadRequest,TelegramForbiddenError):
            return None
        except TelegramNetworkError:
            error=APIException('Telegram bilan bog‘lanib bo‘lmadi. Qayta urinib ko‘ring.')
            error.status_code=503
            raise error from None


async def inspect_group(chat_id, telegram_id):
    import asyncio
    from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramNetworkError
    from rest_framework.exceptions import APIException
    async with Bot(settings.BOT_TOKEN) as bot:
        try:
            bot_id = await _bot_id(bot)
            own, chat, member_count = await asyncio.gather(
                bot.get_chat_member(chat_id, bot_id, request_timeout=15),
                bot.get_chat(chat_id, request_timeout=15),
                bot.get_chat_member_count(chat_id, request_timeout=15),
            )
            if chat.type not in ('group', 'supergroup'):
                return None
            actor_admin = False
            if telegram_id and telegram_id > 0:
                try:
                    actor_member = await bot.get_chat_member(chat_id, telegram_id, request_timeout=15)
                    actor_admin = actor_member.status in ('creator', 'administrator')
                except (TelegramBadRequest, TelegramForbiddenError):
                    actor_admin = False
            return {
                'chat_id': chat_id,
                'title': chat.title or 'Telegram guruh',
                'chat_type': chat.type,
                'bot_status': own.status,
                'is_active': own.status in ('administrator', 'member', 'restricted'),
                'actor_is_admin': actor_admin,
                'member_count': member_count,
                'invite_link': _chat_invite_link(chat),
            }
        except (TelegramBadRequest, TelegramForbiddenError):
            return {'chat_id': chat_id, 'bot_status': 'left', 'is_active': False, 'actor_is_admin': False}
        except TelegramNetworkError:
            error = APIException('Telegram bilan bog‘lanib bo‘lmadi. Qayta urinib ko‘ring.')
            error.status_code = 503
            raise error from None


async def check_group_member(chat_id, telegram_id):
    from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramNetworkError
    if not settings.BOT_TOKEN:
        raise RuntimeError('BOT_TOKEN is not configured')
    async with Bot(settings.BOT_TOKEN) as bot:
        try:
            member = await bot.get_chat_member(chat_id, telegram_id, request_timeout=10)
        except TelegramBadRequest as exc:
            text = str(exc).lower()
            if 'user not found' in text or 'participant_id_invalid' in text:
                return False
            raise
        except (TelegramForbiddenError, TelegramNetworkError):
            raise
        status = getattr(member, 'status', '')
        if status in ('creator', 'administrator', 'member'):
            return True
        if status == 'restricted':
            return bool(getattr(member, 'is_member', False))
        return False


async def send_group_invite(chat_id, text, deep_link):
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
    from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramNetworkError
    from rest_framework.exceptions import APIException, ValidationError
    async with Bot(settings.BOT_TOKEN) as bot:
        try:
            markup = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='Darsga kirish', url=deep_link)]])
            await bot.send_message(chat_id, text, reply_markup=markup, request_timeout=15)
        except (TelegramBadRequest, TelegramForbiddenError):
            raise ValidationError('Guruhga xabar yuborib bo‘lmadi. Bot guruhda administrator ekanligini tekshiring.')
        except TelegramNetworkError:
            error = APIException('Telegram bilan bog‘lanib bo‘lmadi. Qayta urinib ko‘ring.')
            error.status_code = 503
            raise error from None


async def leave_group(chat_id):
    from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramNetworkError
    from rest_framework.exceptions import APIException
    async with Bot(settings.BOT_TOKEN) as bot:
        try:
            await bot.leave_chat(chat_id, request_timeout=15)
        except (TelegramBadRequest, TelegramForbiddenError):
            return False
        except TelegramNetworkError:
            error = APIException('Telegram bilan bog‘lanib bo‘lmadi. Qayta urinib ko‘ring.')
            error.status_code = 503
            raise error from None
        return True
