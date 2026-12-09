"""Prepare two demo memberships on the dedicated loopback backend. Never send Telegram messages."""
import json
import sys
import httpx
from env_config import read_config

BASE='http://127.0.0.1:8001/api'

def prepare(role):
    if role not in ('teacher','student'):
        raise ValueError('Unknown demo role')
    values=read_config()
    with httpx.Client(base_url=BASE,timeout=20,trust_env=False) as client:
        def login(user_id,name):
            response=client.post('/internal/identity',headers={'X-Bot-Secret':values['BOT_INTERNAL_SECRET']},
                                 json={'id':user_id,'first_name':name})
            response.raise_for_status()
            code=response.json()['login_code']
            response=client.post('/auth/desktop',json={'code':code})
            response.raise_for_status()
            return {'Authorization':'Bearer '+response.json()['token']}
        teacher=login(-900000001,'Local Teacher')
        student=login(-900000002,'Local Student')
        response=client.get('/rooms',headers=teacher);response.raise_for_status()
        room=next((r for r in response.json() if r['title']=='Lokal media sinovi' and not r['ended']),None)
        if not room:
            response=client.post('/rooms',headers=teacher,json={'title':'Lokal media sinovi'})
            response.raise_for_status();room=response.json()
        response=client.get('/rooms/'+room['id']+'/invite',headers=teacher);response.raise_for_status()
        invitation=response.json()['invite']
        # The public invitation API wraps the current invitation.
        if not invitation:
            response=client.post('/rooms/'+room['id']+'/invite',headers=teacher,json={'require_key':False,'hours':24})
            response.raise_for_status();invitation=response.json()
        response=client.post('/join',headers=student,json={'payload':invitation['join_payload']})
        response.raise_for_status()
        uid=-900000001 if role=='teacher' else -900000002
        name='Local Teacher' if role=='teacher' else 'Local Student'
        response=client.post('/internal/identity',headers={'X-Bot-Secret':values['BOT_INTERNAL_SECRET']},json={'id':uid,'first_name':name})
        response.raise_for_status()
        return {'login_code':response.json()['login_code'],'room_id':room['id']}

if __name__=='__main__':
    try:
        print(json.dumps(prepare(sys.argv[1])))
    except Exception:
        # HTTP exceptions may include secret-bearing data: emit a generic diagnostic only.
        print('Could not prepare isolated demo room; check media-backend logs.',file=sys.stderr)
        raise SystemExit(1)
