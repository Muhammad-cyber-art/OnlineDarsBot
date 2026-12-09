"""Parse shared invitations or whole forwarded messages without manual key copying."""
import re
from urllib.parse import urlsplit,parse_qs

LINK=re.compile(r'https?://(?:www\.)?t\.me/[A-Za-z0-9_]+\?[^\s<>]+')
SMART=re.compile(r'^join_1_([A-Za-z0-9_-]{32,40})_([A-Za-z0-9_-]{16})$')
LEGACY=re.compile(r'^join_([A-Za-z0-9_-]{1,40})$')

def extract_access_key(text):
    match=re.search(r'AccessKey\s*[:=]\s*([A-Za-z0-9_-]{1,128})',text,re.IGNORECASE)
    return match[1] if match else ''

def parse_invitation(value):
    text=value.strip()
    match=LINK.search(text)
    payload=parse_qs(urlsplit(match[0].rstrip('.,;)')).query).get('start',[''])[0] if match else text
    if SMART.fullmatch(payload) or LEGACY.fullmatch(payload):
        data={'payload':payload}
    elif re.fullmatch(r'[A-Za-z0-9_-]{1,40}',payload):
        data={'token':payload}
    else:
        raise ValueError('Taklif havolasi to‘liq emas. Havolani yoki to‘liq taklif xabarini yuboring.')
    key=extract_access_key(text)
    if key:data['key']=key
    return data

def share_text(invite):
    return f"{invite['room_title']}\nDarsga qo‘shilish — kalit yozish shart emas:\n{invite['deep_link']}"
