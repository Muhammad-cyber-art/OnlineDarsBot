"""Telegram browser login confirmation controls; contains no browser verifier."""
import re
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

def login_id_from_payload(payload):
    match=re.fullmatch(r'login_([A-Za-z0-9_-]{32})',payload)
    if not match:raise ValueError('Kirish havolasi noto‘g‘ri. Brauzerda yangisini boshlang.')
    return match[1]

def login_keyboard(login_id):
    login_id_from_payload('login_'+login_id)
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text='Kirishni tasdiqlash',callback_data='browser_login:approve:'+login_id)],
        [InlineKeyboardButton(text='Rad etish',callback_data='browser_login:deny:'+login_id)]
    ])

def login_text(code):
    if not re.fullmatch(r'\d{6}',code):raise ValueError('Kirish so‘rovi noto‘g‘ri.')
    return ('Brauzerga kirishni tasdiqlash\n\nRaqam: '+code+
            '\n\nBrauzerdagi raqam bilan solishtiring. Faqat o‘zingiz ochgan brauzer so‘rovini tasdiqlang. Tasdiqlasangiz, o‘sha brauzer Telegram hisobingiz nomidan platformaga kiradi.')
