"""Check the running public tunnel without sending any Telegram messages."""
import json
import time
import httpx
from env_config import read_config, webhook_status

values=read_config()
url=values['APP_URL'].rstrip('/')
with httpx.Client(timeout=30,follow_redirects=False) as client:
    response=client.get(url+'/healthz')
    assert response.status_code == 200, 'Tunnel health endpoint failed'
    assert response.json()['mode'] == 'telegram-test'
    response=client.get(url+'/')
    assert response.status_code == 200 and 'Online Dars' in response.text
    print('PASS: public HTTPS health and frontend')
    for path in ('/.env','/src/main.jsx','/api/internal/identity','/api/livekit/webhook'):
        assert client.get(url+path).status_code == 404, 'Private route exposed: '+path
    response=client.get(url+'/api/rooms',headers={'X-Bot-Secret':values['BOT_INTERNAL_SECRET'],'X-Telegram-ID':values.get('LOCAL_DEMO_TEACHER_ID','-900000001')})
    assert response.status_code in (401,403), 'Internal identity headers were not stripped'
    response=client.post(url+'/api/auth/telegram',json={'init_data':'invalid'})
    assert response.status_code in (400,401,403), 'Telegram auth payload was not forwarded correctly'
    print('PASS: private routes blocked and forged internal headers rejected')
    response=client.post(url+'/telegram/webhook',json={'update_id':0})
    assert response.status_code in (401,403), 'Unsigned Telegram webhook was accepted'
    response=client.post(url+'/telegram/webhook',json={'update_id':int(time.time())},headers={'X-Telegram-Bot-Api-Secret-Token':values['BOT_WEBHOOK_SECRET']})
    assert response.status_code == 200, 'Signed empty Telegram update was not accepted'
    print('PASS: unsigned webhook rejected and signed empty update accepted (no messages sent)')
webhook_status()
print('Mini App:',url)
