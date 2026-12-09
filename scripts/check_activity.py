"""Exercise actual HTTP interaction endpoints in an isolated temporary room.

Uses the local database and local gateway only. Does not send Telegram messages,
capture audio/video, create a media room or modify existing classroom data.
"""
import os
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings'
os.environ['LOCAL_DEV'] = '1'
os.environ['LOCAL_DEMO_ENABLED'] = '0'
os.environ['SQLITE_TEST'] = '0'

import django
django.setup()
import httpx
from django.core import signing
from users.models import User
from classrooms.models import LessonRoom, RoomMembership


def main():
    room = None
    users = []
    try:
        for i in range(2):
            suffix = uuid.uuid4().hex
            users.append(User.objects.create(username='activity-check-' + suffix,
                telegram_id=8000000000000000 + int(suffix[:10], 16), display_name='Activity check ' + str(i)))
        teacher, student = users
        room = LessonRoom.objects.create(teacher=teacher, title='Isolated interaction check')
        RoomMembership.objects.create(room=room, user=teacher, role='teacher', can_mic=True)
        member = RoomMembership.objects.create(room=room, user=student)
        base = f'http://127.0.0.1:8090/api/rooms/{room.pk}'

        def headers(user):
            return {'Authorization': 'Bearer ' + signing.dumps({'uid': user.pk}, salt='session')}

        with httpx.Client(timeout=20) as client:
            def request(user, path, data=None):
                response = client.get(base + path, headers=headers(user)) if data is None else client.post(base + path, headers=headers(user), json=data)
                if not response.is_success:
                    raise RuntimeError(f'{path}: HTTP {response.status_code}')
                return response.json()

            assert request(student, '/activity')['queue'] == []
            assert request(student, '/hand', {'raised': True})['my_position'] == 1
            assert request(student, '/hand', {'raised': True})['my_position'] == 1
            assert len(request(teacher, '/activity')['queue']) == 1
            identifier = str(uuid.uuid4())
            message = {'text': 'Isolated chat check', 'client_id': identifier}
            first = request(student, '/chat', message)['message']['id']
            assert request(student, '/chat', message)['message']['id'] == first
            assert request(teacher, '/activity')['unread_count'] == 1
            request(teacher, '/chat/read', {'through_id': first})
            assert request(teacher, '/activity')['unread_count'] == 0
            floor = request(teacher, '/queue', {'action': 'next'})['floor']
            assert floor['user_id'] == student.pk
            member.refresh_from_db()
            assert member.can_mic
            request(teacher, '/queue', {'action': 'finish', 'user_id': student.pk})
            member.refresh_from_db()
            assert not member.can_mic
            request(student, '/hand', {'raised': True})
            request(student, '/hand', {'raised': False})
            assert request(teacher, '/activity')['queue'] == []
        print('PASS: local gateway, authenticated chat, idempotent send, unread/read cursor, hand raise/lower, FIFO and temporary microphone permission.')
    finally:
        if room:
            room.delete()
        for user in reversed(users):
            user.delete()
        print('Temporary room and accounts removed. No Telegram messages or media capture.')


if __name__ == '__main__':
    main()
