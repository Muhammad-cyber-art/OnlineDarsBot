"""Exercise the real local Django and LiveKit services without browser/media access."""
import asyncio
import json
from pathlib import Path
import httpx
import jwt
from livekit import api
from env_config import local_config

ROOT = Path(__file__).resolve().parent.parent
config = local_config()
base = 'http://127.0.0.1:8000/api'
client = httpx.Client(timeout=15)
def account(telegram_id, name):
    result = client.post(base + '/internal/identity', headers={'X-Bot-Secret': config['BOT_INTERNAL_SECRET']}, json={'id': telegram_id, 'first_name': name})
    result.raise_for_status()
    login = client.post(base + '/auth/desktop', json={'code': result.json()['login_code']})
    login.raise_for_status()
    value = login.json()
    return value['user'], {'Authorization': 'Bearer ' + value['token']}

teacher, teacher_headers = account(int(config['LOCAL_DEMO_TEACHER_ID']), 'Local Teacher')
student, student_headers = account(int(config['LOCAL_DEMO_STUDENT_ID']), 'Local Student')
assert teacher['is_teacher'] and not student['is_teacher']
result = client.get(base + '/rooms', headers=teacher_headers)
result.raise_for_status()
room = next((r for r in result.json() if r['title'] == 'Lokal sinov darsi' and not r['ended']), None)
if room is None:
    result = client.post(base + '/rooms', headers=teacher_headers, json={'title': 'Lokal sinov darsi'})
    result.raise_for_status()
    room = result.json()
path = base + '/rooms/' + room['id']
result = client.post(path + '/invite', headers=teacher_headers, json={'require_key': True})
result.raise_for_status()
invite = result.json()
assert client.post(base + '/join', headers=student_headers, json={'token': invite['token'], 'key': 'incorrect'}).status_code == 400
result = client.post(base + '/join', headers=student_headers, json={'token': invite['token'], 'key': invite['key']})
result.raise_for_status()
assert client.post(path + '/invite', headers=student_headers, json={}).status_code == 403
result = client.post(path + '/token', headers=student_headers)
result.raise_for_status()
claims = jwt.decode(result.json()['token'], config['LIVEKIT_API_SECRET'], algorithms=['HS256'], options={'verify_aud': False})
assert claims['video']['canPublish'] is False
assert claims['video']['canPublishData'] is False

async def verify_livekit():
    async with api.LiveKitAPI(config['LIVEKIT_URL'], config['LIVEKIT_API_KEY'], config['LIVEKIT_API_SECRET']) as lk:
        value = await lk.room.create_room(api.CreateRoomRequest(name='lesson-' + room['id']))
        assert value.name == 'lesson-' + room['id']
        values = await lk.room.list_rooms(api.ListRoomsRequest(names=[value.name]))
        assert any(r.name == value.name for r in values.rooms)
asyncio.run(verify_livekit())
for action in ('grant_mic', 'mute', 'grant_screen', 'revoke_screen', 'promote', 'demote'):
    response = client.post(path + '/members/' + str(student['id']), headers=teacher_headers, json={'action': action})
    response.raise_for_status()
result = client.get('http://127.0.0.1:5173/')
result.raise_for_status()
assert 'Online Dars' in result.text
result = client.get('http://127.0.0.1:5173/api/rooms', headers=teacher_headers)
result.raise_for_status()
(ROOT / '.local/demo.json').write_text(json.dumps({'room_id':room['id'],'title':room['title']}), encoding='utf-8')
print('PASS: frontend HTTP and Vite API proxy')
print('PASS: teacher/student login and role boundaries')
print('PASS: AccessKey validation and LiveKit JWT permissions')
print('PASS: real LiveKit room API, mic/screen permissions, admin promotion/demotion')
print('Demo room:', room['id'])
client.close()
