"""Telegram-native user/group picker keyboards (private chats only)."""
from aiogram.types import KeyboardButton, KeyboardButtonRequestUsers, KeyboardButtonRequestChat, ChatAdministratorRights, ReplyKeyboardMarkup

def picker_keyboard(kind,request_id):
    if kind=='admin':
        button=KeyboardButton(text='Administrator tanlash',request_users=KeyboardButtonRequestUsers(
            request_id=request_id,user_is_bot=False,max_quantity=1,request_name=True))
    else:
        rights={name:False for name,field in ChatAdministratorRights.model_fields.items() if field.annotation is bool}
        rights.update(is_anonymous=False,can_manage_chat=True)
        bot_rights=ChatAdministratorRights(**rights)
        user_rights=ChatAdministratorRights(**rights)
        button=KeyboardButton(text='Guruh tanlash',request_chat=KeyboardButtonRequestChat(
            request_id=request_id,chat_is_channel=False,
            user_administrator_rights=user_rights,bot_administrator_rights=bot_rights,request_title=True))
    return ReplyKeyboardMarkup(keyboard=[[button],[KeyboardButton(text='Bekor qilish')]],resize_keyboard=True,one_time_keyboard=True)
