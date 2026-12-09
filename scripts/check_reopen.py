"""End/reopen smoke test on a temporary room; does not touch existing classes."""
import os
from pathlib import Path
import sys
import uuid
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'backend'),str(Path(__file__).resolve().parent)]
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django
django.setup()
from django.core import signing
from users.models import User
from classrooms.models import LessonRoom,RoomMembership
from env_config import read_config
import httpx

def main():
    values=read_config()
    if values.get('LOCAL_DEV')!='1':raise ValueError('This fixture probe is for the local test environment.')
    tag=uuid.uuid4().hex;accounts=[];room=None
    try:
        for index in range(3):
            accounts.append(User.objects.create(username='reopen-probe-'+tag+str(index),
                telegram_id=8000000000000000+int(tag[:8],16)*10+index,display_name='Reopen probe',is_teacher=index==0))
        teacher,student,removed=accounts
        room=LessonRoom.objects.create(title='Temporary reopen probe',teacher=teacher)
        RoomMembership.objects.create(room=room,user=teacher,role='teacher',can_mic=True,can_screen=True)
        RoomMembership.objects.create(room=room,user=student,can_mic=True)
        RoomMembership.objects.create(room=room,user=removed,kicked=True)
        before=list(room.memberships.order_by('pk').values('id','user_id','role','can_mic','can_screen','kicked'))
        headers=lambda user:{'Authorization':'Bearer '+signing.dumps({'uid':user.pk},salt='session')}
        base=values['APP_URL']+'/api/rooms/'+str(room.pk)
        with httpx.Client(timeout=25) as client:
            closed=client.post(base+'/end',headers=headers(teacher),json={});closed.raise_for_status()
            assert client.post(base+'/reopen',headers=headers(student),json={}).status_code==403
            opened=client.post(base+'/reopen',headers=headers(teacher),json={});opened.raise_for_status()
            assert opened.json()['id']==str(room.pk) and opened.json()['reopened']
            assert client.post(base+'/reopen',headers=headers(teacher),json={}).json()['reopened'] is False
            assert client.get(base,headers=headers(student)).status_code==200
            assert client.post(base+'/token',headers=headers(student),json={}).status_code==200
            assert client.post(base+'/token',headers=headers(removed),json={}).status_code==403
            assert before==list(room.memberships.order_by('pk').values('id','user_id','role','can_mic','can_screen','kicked'))
        print('PASS: public HTTPS end/reopen; existing student gets media token without a new invite')
        print('Memberships and roles retained; removed member stays blocked; temporary fixtures removed.')
    finally:
        if room:room.delete()
        for account in accounts:account.delete()

if __name__=='__main__':
    try:main()
    except Exception as error:
        print('Reopen check failed ('+type(error).__name__+'); credentials omitted.',file=sys.stderr)
        raise SystemExit(1)
