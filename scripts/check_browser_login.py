"""Public browser auth smoke test with a temporary account; sends no Telegram messages."""
import os
from pathlib import Path
import sys
import uuid
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'backend'),str(Path(__file__).resolve().parent)]
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django
django.setup()
import httpx
from users.models import User, BrowserLogin
from env_config import read_config

def main():
    values=read_config();challenge=None
    account=User.objects.create(username='login-probe-'+uuid.uuid4().hex,
        telegram_id=9000000000000000+int(uuid.uuid4().hex[:8],16),display_name='Login probe')
    try:
        with httpx.Client(timeout=25) as client:
            public=values['APP_URL']+'/api'
            response=client.post(public+'/auth/browser',json={});response.raise_for_status()
            challenge=response.json()
            assert challenge['verifier'] not in challenge['deep_link']
            payload={'id':challenge['id'],'verifier':challenge['verifier']}
            assert client.post(public+'/auth/browser/complete',json=payload).status_code==202
            headers={'X-Bot-Secret':values['BOT_INTERNAL_SECRET'],'X-Telegram-ID':str(account.telegram_id)}
            bridge='/internal/browser-login/'+challenge['id']
            assert client.post(public+bridge,headers=headers,json={'action':'approve'}).status_code==404
            context=client.get('http://127.0.0.1:8000/api'+bridge,headers=headers)
            context.raise_for_status()
            assert context.json()['display_code']==challenge['display_code']
            approved=client.post('http://127.0.0.1:8000/api'+bridge,headers=headers,json={'action':'approve'})
            approved.raise_for_status()
            wrong=client.post(public+'/auth/browser/complete',json={**payload,'verifier':'z'*43})
            assert wrong.status_code in (401,403)
            response=client.post(public+'/auth/browser/complete',json=payload);response.raise_for_status()
            auth=response.json()
            assert auth['user']['id']==account.pk and not auth['user']['is_teacher']
            assert client.get(public+'/rooms',headers={'Authorization':'Bearer '+auth['token']}).status_code==200
            assert client.post(public+'/auth/browser/complete',json=payload).status_code==410
        print('PASS: public browser login, private Telegram confirmation bridge, browser-bound redemption, replay rejection')
        print('No Telegram messages sent. Temporary account and login request removed.')
    finally:
        if challenge:BrowserLogin.objects.filter(pk=challenge['id']).delete()
        account.delete()

if __name__=='__main__':
    try:main()
    except Exception as error:
        print('Browser login check failed ('+type(error).__name__+'); credentials omitted.',file=sys.stderr)
        raise SystemExit(1)
