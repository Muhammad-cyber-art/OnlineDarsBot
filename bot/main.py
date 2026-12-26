import asyncio
import os
import re
import socket
import ipaddress
import uuid
from pathlib import Path
from dotenv import load_dotenv
from urllib.parse import quote, urlencode, urlsplit
import httpx
from selection_ui import picker_keyboard
from browser_login_ui import login_id_from_payload, login_keyboard, login_text
from invitations import parse_invitation,extract_access_key,share_text
from aiohttp import web
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiogram import Bot, Dispatcher, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo, InlineQuery, InlineQueryResultArticle, InputTextMessageContent, ChatMemberUpdated, MenuButtonWebApp, ReplyKeyboardRemove

load_dotenv(Path(__file__).resolve().parent.parent / '.env', override=False, interpolate=False, encoding='utf-8-sig')
TOKEN = os.environ['BOT_TOKEN']
APP = os.environ['APP_URL'].rstrip('/')
API = os.getenv('BACKEND_URL', 'http://backend:8000/api')
SECRET = os.environ['BOT_INTERNAL_SECRET']
storage = MemoryStorage() if os.getenv('LOCAL_DEV') == '1' else RedisStorage.from_url(os.getenv('BOT_REDIS_URL', 'redis://redis:6379/2'))
dp = Dispatcher(storage=storage)
http = httpx.AsyncClient(timeout=30)
NO_ROOMS_TEXT = "Hozircha sizda darslar yo'q, darslarga yozilish uchun ro'yxatdan o'ting: @Jamshid_Ozodboyevich, tel: 99 775 10 13"

class Select(StatesGroup):
    waiting = State()

class Join(StatesGroup):
    key = State()

async def call(user, method, path, data=None):
    try:
        response = await http.request(method, API + path, json=data, headers={'X-Bot-Secret': SECRET, 'X-Telegram-ID': str(user.id)})
    except httpx.HTTPError:
        raise ValueError('Server bilan bog‘lanishda xato. Birozdan keyin qayta urinib ko‘ring.') from None
    if response.is_error:
        try:
            problem=response.json()
        except ValueError:
            problem={'detail':'Server bilan bog‘lanishda xato.'}
        if isinstance(problem,dict):
            detail=problem.get('detail') or ' '.join(str(item) for values in problem.values() for item in (values if isinstance(values,list) else [values]))
        elif isinstance(problem,list):
            detail=' '.join(map(str,problem));problem={'detail':detail}
        else:
            detail=str(problem);problem={'detail':detail}
        error=ValueError(detail)
        error.data=problem
        raise error
    return response.json()

async def register(user):
    payload = {'id': user.id, 'first_name': user.first_name}
    last_name = getattr(user, 'last_name', None)
    if last_name:
        payload['last_name'] = last_name
    return await call(user, 'POST', '/internal/identity', payload)

def parse_room_id(value):
    return str(uuid.UUID(str(value).strip()))

def open_keyboard(room_id=None, code=None):
    url=APP+('?room='+room_id if room_id else '')
    rows=[[InlineKeyboardButton(text='Darsni ochish' if room_id else 'Darslarim',web_app=WebAppInfo(url=url))]]
    if code:
        suffix='?'+urlencode({k:v for k,v in {'room':room_id,'login':code}.items() if v})
        rows.append([InlineKeyboardButton(text='Desktop brauzerda ochish (90 soniya)',url=APP+suffix)])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def group_gate_keyboard(error):
    data = getattr(error, 'data', {}) or {}
    link = str(data.get('invite_link') or '')
    if not link.startswith('https://t.me/'):
        return None
    title = str(data.get('group_title') or 'Guruh')[:40]
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=f'{title} — guruhga kirish', url=link)]])

async def joined(message, invitation, key=''):
    data=dict(invitation) if isinstance(invitation,dict) else parse_invitation(invitation)
    if key:data['key']=key
    info=await register(message.from_user)
    room=await call(message.from_user,'POST','/join',data)
    text='Dars tugagan. Saqlangan materiallarni ochishingiz mumkin.' if room['ended'] else ('Xush kelibsiz! Darsingiz tayyor.' if room['already_member'] else 'Darsga qo‘shildingiz. AccessKey yozish talab qilinmaydi.')
    await message.answer(room['title']+'\n'+text,reply_markup=open_keyboard(room['id'],info['login_code']))
    return room

@dp.message(Command('id'), F.chat.type == 'private')
async def show_id(message: Message):
    await message.answer(f"Telegram user ID: {message.from_user.id}\nTeacher access is assigned by the project operator through TEACHER_IDS.")

@dp.message(CommandStart(), F.chat.type == 'private')
async def start(message: Message, state: FSMContext):
    await state.clear()
    info = await register(message.from_user)
    arg = (message.text or '').split(maxsplit=1)
    if len(arg)>1 and arg[1].startswith('login_'):
        try:
            login_id=login_id_from_payload(arg[1])
            context=await call(message.from_user,'GET','/internal/browser-login/'+login_id)
            if context['status']!='pending':
                await message.answer('Bu kirish so‘rovi yakunlangan. Avvalgi brauzer oynasiga qayting.')
                return
            await message.answer(login_text(context['display_code']),reply_markup=login_keyboard(login_id))
        except ValueError as error:
            await message.answer(str(error))
        return
    if len(arg)>1 and arg[1].startswith('pick_'):
        token=arg[1][5:]
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',token):
            await message.answer('Tanlov havolasi noto‘g‘ri.',reply_markup=ReplyKeyboardRemove())
            return
        try:
            context=await call(message.from_user,'GET',f'/internal/selections/{token}')
            if context['status']!='pending':
                await message.answer('Bu tanlov yakunlangan. Xonaga qayting.',reply_markup=open_keyboard(context['room']))
                return
            await state.set_state(Select.waiting)
            await state.update_data(selection_token=token,request_id=context['request_id'],kind=context['kind'],room_id=context['room'])
            action='administratorni' if context['kind']=='admin' else 'guruhni'
            await message.answer(f"{context['room_title']} uchun {action} Telegram ro‘yxatidan tanlang.",reply_markup=picker_keyboard(context['kind'],context['request_id']))
        except ValueError as error:
            await message.answer(str(error),reply_markup=ReplyKeyboardRemove())
        return
    if len(arg)>1 and arg[1].startswith('join_'):
        try:
            invitation=parse_invitation(arg[1])
            await joined(message,invitation)
        except ValueError as error:
            if 'key' in getattr(error,'data',{}):
                await state.set_state(Join.key)
                await state.update_data(invitation=invitation)
                await message.answer('Bu alohida kalitli havola. AccessKey’ni yoki butun taklif xabarini yuboring. Bekor qilish: /cancel')
            else:
                await message.answer(str(error),reply_markup=group_gate_keyboard(error))
    else:
        try:
            user_rooms = await call(message.from_user, 'GET', '/rooms')
        except ValueError:
            user_rooms = None
        intro = NO_ROOMS_TEXT if user_rooms == [] else 'Darslar platformasi. /help - buyruqlar. Desktop havolasi shaxsiy va bir martalik.'
        await message.answer(intro, reply_markup=open_keyboard(code=info['login_code']))

@dp.callback_query(F.data.startswith('browser_login:'))
async def browser_login_confirmation(query):
    if not query.message or query.message.chat.type!='private':
        await query.answer('Shaxsiy chatda tasdiqlang.',show_alert=True)
        return
    try:
        _,action,login_id=query.data.split(':')
        login_id_from_payload('login_'+login_id)
        result=await call(query.from_user,'POST','/internal/browser-login/'+login_id,{'action':action})
        text='Kirish tasdiqlandi. Kirishni boshlagan brauzer oynasiga qayting; u yerda kirish avtomatik yakunlanadi.' if result['status']=='approved' else 'Kirish rad etildi. Brauzer sessiyasi ochilmadi.'
        await query.answer('Tasdiqlandi' if result['status']=='approved' else 'Rad etildi')
        try:
            await query.message.edit_text(text,reply_markup=None)
        except TelegramBadRequest as error:
            if 'message is not modified' not in str(error):raise
    except ValueError as error:
        await query.answer(str(error)[:180],show_alert=True)

@dp.message(Command('cancel'))
async def cancel(message: Message, state: FSMContext):
    data=await state.get_data()
    if data.get('selection_token'):
        try:
            await call(message.from_user,'POST',f"/internal/selections/{data['selection_token']}",{'request_id':data['request_id'],'cancel':True})
        except ValueError:
            pass
    await state.clear()
    await message.answer('Bekor qilindi.',reply_markup=ReplyKeyboardRemove())

@dp.message(Select.waiting,F.chat.type=='private',F.text=='Bekor qilish')
async def cancel_selection(message: Message,state: FSMContext):
    await cancel(message,state)

async def finish_selection(message,state,payload):
    data=await state.get_data()
    try:
        result=await call(message.from_user,'POST',f"/internal/selections/{data['selection_token']}",payload)
    except ValueError as error:
        await message.answer(str(error)+' Tanlash tugmasidan qayta foydalanishingiz yoki /cancel yuborishingiz mumkin.')
        return
    await state.clear()
    label=result.get('result',{}).get('name') or result.get('result',{}).get('title') or ''
    await message.answer(result['result']['message']+(' '+label if label else ''),reply_markup=ReplyKeyboardRemove())
    await message.answer('Yangilangan xonaga qayting:',reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='Xonaga qaytish',web_app=WebAppInfo(url=APP+'?room='+result['room_id']))]]))

@dp.message(Select.waiting,F.chat.type=='private',F.users_shared)
async def selected_user(message: Message,state: FSMContext):
    data=await state.get_data()
    shared=message.users_shared
    if data.get('kind')!='admin' or shared.request_id!=data.get('request_id') or len(shared.users or [])!=1:
        await message.answer('Tanlov mos kelmadi. Hozirgi Administrator tanlash tugmasidan foydalaning.')
        return
    user=shared.users[0]
    await finish_selection(message,state,{'request_id':shared.request_id,'user_id':user.user_id,'first_name':user.first_name or '', 'last_name':user.last_name or ''})

@dp.message(Select.waiting,F.chat.type=='private',F.chat_shared)
async def selected_group(message: Message,state: FSMContext):
    data=await state.get_data()
    shared=message.chat_shared
    if data.get('kind')!='group' or shared.request_id!=data.get('request_id'):
        await message.answer('Tanlov mos kelmadi. Hozirgi Guruh tanlash tugmasidan foydalaning.')
        return
    await finish_selection(message,state,{'request_id':shared.request_id,'chat_id':shared.chat_id})

@dp.message(Command('help'))
async def help_message(message: Message):
    await message.answer('/id - Telegram user ID\n/create Dars nomi\n/rooms\n/delete ROOM_ID\n/invite ROOM_ID\n/promote ROOM_ID TELEGRAM_ID\n/demote ROOM_ID TELEGRAM_ID\n/bind ROOM_ID (guruhda)\nGuruhga botni administrator qilib qo‘shing. /start - yangi desktop kirish havolasi.')

@dp.message(Join.key,F.chat.type=='private',F.text)
async def key_input(message: Message,state: FSMContext):
    pending=await state.get_data()
    text=message.text.strip()
    try:
        if 'start=join_' in text or text.startswith('join_'):
            data=parse_invitation(text)
        else:
            data={**pending['invitation'],'key':extract_access_key(text) or text}
        await joined(message,data)
        await state.clear()
    except ValueError as error:
        markup=group_gate_keyboard(error)
        suffix=' Guruhga qo‘shilgach, kod yoki taklifni qayta yuboring. Bekor qilish: /cancel' if markup or (getattr(error,'data',{}) or {}).get('code')=='group_membership_required' else ' Bekor qilish: /cancel'
        await message.answer(str(error)+suffix,reply_markup=markup)

@dp.message(F.chat.type=='private',F.text.contains('start=join_'))
async def received_invitation(message: Message,state: FSMContext):
    try:
        invitation=parse_invitation(message.text)
        await register(message.from_user)
        await joined(message,invitation)
        await state.clear()
    except ValueError as error:
        if 'key' in getattr(error,'data',{}):
            await state.set_state(Join.key)
            await state.update_data(invitation=invitation)
            await message.answer('AccessKey alohida yuborilgan bo‘lsa, o‘sha xabarni ham shu yerga yuboring. Yoki o‘qituvchidan tayyor taklif havolasini so‘rang.')
        else:
            await message.answer(str(error),reply_markup=group_gate_keyboard(error))

@dp.message(Command('create'), F.chat.type == 'private')
async def create(message: Message):
    try:
        await register(message.from_user)
        title = message.text.split(maxsplit=1)[1]
        room = await call(message.from_user, 'POST', '/rooms', {'title': title})
        await message.answer(room['title']+' — dars xonasi yaratildi.', reply_markup=open_keyboard(room['id']))
    except (ValueError, IndexError):
        await message.answer('Faqat teacher yaratadi. Format: /create Dars nomi')

@dp.message(Command('rooms'), F.chat.type == 'private')
async def rooms(message: Message):
    try:
        await register(message.from_user)
        data = await call(message.from_user, 'GET', '/rooms')
    except ValueError as error:
        await message.answer(str(error))
        return
    if not data:
        await message.answer(NO_ROOMS_TEXT)
        return
    buttons = [
        [InlineKeyboardButton(text=room['title'][:48] + (' (tugagan)' if room['ended'] else ''), web_app=WebAppInfo(url=APP + '?room=' + room['id']))]
        for room in data[:20]
    ]
    note = f"\n\nOxirgi 20 ta xona ko‘rsatildi (jami: {len(data)})." if len(data) > 20 else ''
    await message.answer('Dars xonalaringiz:' + note, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))

@dp.message(Command('delete'), F.chat.type == 'private')
async def delete_room(message: Message):
    parts = (message.text or '').split()
    if len(parts) != 2:
        await message.answer('Format: /delete ROOM_ID')
        return
    try:
        room_id = parse_room_id(parts[1])
    except ValueError:
        await message.answer('Room ID noto‘g‘ri. Format: /delete ROOM_ID')
        return
    try:
        await register(message.from_user)
        await call(message.from_user, 'DELETE', f'/rooms/{room_id}')
        await message.answer('Xona o‘chirildi.')
    except ValueError as error:
        await message.answer(str(error) or 'Xonani o‘chirib bo‘lmadi.')

@dp.message(Command('invite'),F.chat.type=='private')
async def invite(message: Message):
    try:
        room_id=parse_room_id(message.text.split()[1])
        current=await call(message.from_user,'GET',f'/rooms/{room_id}/invite')
        result=current['invite'] or await call(message.from_user,'POST',f'/rooms/{room_id}/invite',{'require_key':True})
        keyboard=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text='Darsga kirish',url=result['deep_link'])],
            [InlineKeyboardButton(text='Taklifni ulashish',url='https://t.me/share/url?'+urlencode({'url':result['deep_link'],'text':result['room_title']+' — darsga qo‘shiling'}))],
            [InlineKeyboardButton(text='Chat tanlash',switch_inline_query=room_id)]])
        await message.answer(share_text(result),reply_markup=keyboard)
    except (IndexError,ValueError):
        await message.answer('Taklifni Mini App’dagi Darsga taklif bo‘limidan ulashing. Buyruq: /invite ROOM_ID. Teacher/admin ruxsati zarur.')

@dp.inline_query()
async def inline(query: InlineQuery):
    results=[]
    try:
        room_id=parse_room_id(query.query.split()[0])
        result=(await call(query.from_user,'GET',f'/rooms/{room_id}/invite'))['invite']
        if result:
            results=[InlineQueryResultArticle(id=result['token'],title=result['room_title'],
                description='Tugmani bosib, AccessKey yozmasdan qo‘shiling.',
                input_message_content=InputTextMessageContent(message_text=share_text(result)),
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='Darsga kirish',url=result['deep_link'])]]))]
    except (ValueError,KeyError,IndexError):
        pass
    await query.answer(results,cache_time=0,is_personal=True)

@dp.message(Command('promote', 'demote'), F.chat.type == 'private')
async def role(message: Message):
    try:
        command, raw_room_id, telegram_id = message.text.split()
        room_id = parse_room_id(raw_room_id)
        uid = int(telegram_id)
        if uid <= 0:
            raise ValueError('Invalid Telegram ID')
        action = command.split('@')[0][1:]
        await call(message.from_user, 'POST', f'/rooms/{room_id}/admins', {'telegram_id':uid, 'enabled':action == 'promote'})
        await message.answer('Rol yangilandi.')
    except (ValueError, StopIteration):
        await message.answer('Faqat teacher. Format: /promote ROOM_ID TELEGRAM_ID. Foydalanuvchi avval botni /start qilishi kerak.')

@dp.message(Command('bind'), F.chat.type.in_({'group', 'supergroup'}))
async def bind(message: Message):
    try:
        await register(message.from_user)
        room_id = parse_room_id(message.text.split()[1])
        await call(message.from_user, 'POST', f'/rooms/{room_id}/bind', {'chat_id': message.chat.id})
        await message.answer('Guruh xonaga bog‘landi. Yozuvlarni shu guruhga yuborish mumkin.')
    except (ValueError, IndexError):
        await message.answer('Format: /bind ROOM_ID. Siz xona boshqaruvchisi va guruh administratori bo‘lishingiz, bot ham administrator bo‘lishi kerak.')

@dp.my_chat_member()
async def group_status(event: ChatMemberUpdated):
    if event.chat.type not in ('group', 'supergroup'):
        return
    status = event.new_chat_member.status
    try:
        await http.post(
            API + '/internal/groups/sync',
            json={
                'chat_id': event.chat.id,
                'title': event.chat.title or 'Telegram guruh',
                'chat_type': event.chat.type,
                'bot_status': status,
                'actor_telegram_id': event.from_user.id if event.from_user and event.from_user.id > 0 else None,
                'invite_link': f'https://t.me/{event.chat.username}' if getattr(event.chat, 'username', None) else None,
            },
            headers={'X-Bot-Secret': SECRET},
        )
    except Exception:
        pass
    old_status = event.old_chat_member.status if getattr(event, 'old_chat_member', None) else ''
    if status in ('member', 'administrator') and old_status not in ('member', 'administrator'):
        try:
            await event.bot.send_message(event.chat.id, 'Dars xonasini bog‘lash: /bind ROOM_ID. Botga administrator huquqini bering.')
        except Exception as error:
            print(f'Group status sync failed for chat {event.chat.id} ({type(error).__name__}).', flush=True)

async def resolve_tunnel_ip(tunnel_host, attempts=15, delay=1.0):
    last_error = None
    for attempt in range(attempts):
        try:
            tunnel_ip = await asyncio.to_thread(socket.gethostbyname, tunnel_host)
            if not ipaddress.ip_address(tunnel_ip).is_global:
                raise ValueError('Tunnel webhook must resolve to a public IP')
            return tunnel_ip
        except socket.gaierror as error:
            last_error = error
            if attempt + 1 < attempts:
                await asyncio.sleep(delay)
    raise last_error


async def sync_bot_info(bot, attempts=5, delay=1.0):
    try:
        me = await bot.get_me()
    except Exception as error:
        print(f'Bot username sync failed at get_me ({type(error).__name__}).', flush=True)
        return
    username = (getattr(me, 'username', None) or '').strip().lstrip('@')
    if not username:
        return
    for attempt in range(attempts):
        try:
            response = await http.post(API + '/internal/bot-info', json={'username': username}, headers={'X-Bot-Secret': SECRET})
            if not response.is_error:
                return
            print(f'Bot username sync HTTP {response.status_code} (attempt {attempt + 1}/{attempts}).', flush=True)
        except httpx.HTTPError as error:
            print(f'Bot username sync failed ({type(error).__name__}, attempt {attempt + 1}/{attempts}).', flush=True)
        if attempt + 1 < attempts:
            await asyncio.sleep(delay)


async def main():
    if not APP.startswith('https://'):
        raise SystemExit('Bot webhook requires a public HTTPS APP_URL. Local web demo works without the bot; configure the HTTPS tunnel next.')
    async with Bot(TOKEN) as bot:
        async def shutdown():
            await http.aclose()
            await storage.close()
        app = web.Application(client_max_size=1024 * 1024)
        async def health(request):
            return web.json_response({'status':'ok'})
        app.router.add_get('/healthz',health)
        SimpleRequestHandler(dispatcher=dp, bot=bot, secret_token=os.environ['BOT_WEBHOOK_SECRET']).register(app, path='/telegram/webhook')
        setup_application(app, dp, bot=bot)
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        host = '127.0.0.1' if os.getenv('LOCAL_DEV') == '1' else '0.0.0.0'
        await web.TCPSite(runner, host, 8080).start()
        try:
            await sync_bot_info(bot)
            await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text='Darslar',web_app=WebAppInfo(url=APP)))
            webhook_options = {}
            tunnel_host = urlsplit(APP).hostname or ''
            if (os.getenv('LOCAL_DEV') == '1' and os.getenv('TUNNEL_ENABLED') == '1'
                    and tunnel_host.endswith('.trycloudflare.com')):
                # Quick Tunnel DNS may not yet resolve at Telegram's resolver.
                # Resolve afresh on every startup; HTTPS hostname/certificate checks remain enabled.
                webhook_options['ip_address'] = await resolve_tunnel_ip(tunnel_host)
            await bot.set_webhook(APP + '/telegram/webhook', secret_token=os.environ['BOT_WEBHOOK_SECRET'], allowed_updates=dp.resolve_used_update_types(), **webhook_options)
            print('Telegram webhook and Mini App menu ready.',flush=True)
            await asyncio.Event().wait()
        finally:
            await runner.cleanup()
            await shutdown()

if __name__ == '__main__':
    asyncio.run(main())
