"""Local API/token smoke test. Existing participants are never connected/disconnected."""
import sys
import httpx
import jwt
from media_session import prepare
from env_config import read_config

def main():
    values=read_config()
    with httpx.Client(timeout=20,trust_env=False) as client:
        for role in ('teacher','student'):
            session=prepare(role)
            auth=client.post('http://127.0.0.1:8001/api/auth/desktop',json={'code':session['login_code']})
            auth.raise_for_status()
            token=auth.json()['token'];headers={'Authorization':'Bearer '+token}
            room_url='http://127.0.0.1:8001/api/rooms/'+session['room_id']
            detail=client.get(room_url,headers=headers);detail.raise_for_status()
            data=detail.json()
            assert data['media']['available']
            result=client.post(room_url+'/token',headers=headers);result.raise_for_status()
            grants=jwt.decode(result.json()['token'],values['LIVEKIT_API_SECRET'],algorithms=['HS256'])['video']
            assert grants['canSubscribe']
            assert grants['canPublish']==bool(data['can_mic'] or data['can_screen'])
            rejected=client.get('http://127.0.0.1:8000/api/rooms',headers=headers)
            assert rejected.status_code in (401,403)
            print('PASS: '+role+' local login, room access, signed media permissions and isolated session')
        assert client.get('http://127.0.0.1:5174/').status_code==200
        print('PASS: local UI; no active participant was connected/disconnected; no messages sent')
        print('Actual ICE/DTLS/audio probe: python scripts/check_rtc.py')

if __name__=='__main__':
    try:main()
    except Exception as error:
        print('Media check failed ('+type(error).__name__+'); credentials omitted.',file=sys.stderr)
        raise SystemExit(1)
