import logging
from urllib.parse import urlsplit
from asgiref.sync import async_to_sync
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied, ValidationError, APIException
from .models import LessonRoom, RoomMembership
from .permissions import membership, IsTeacher
from .serializers import CreateRoomSerializer, InviteSerializer, JoinSerializer, ActionSerializer, BindSerializer
from .services import livekit, telegram, selections, invites, activity, groups
from .services.groups import bind_group

log = logging.getLogger(__name__)
def validated(cls, data):
    value = cls(data=data)
    value.is_valid(raise_exception=True)
    return value.validated_data
def room_data(room):
    return {'id': str(room.pk), 'title': room.title, 'ended': bool(room.ended_at)}
def media_status(request, room):
    if room.ended_at:
        return {'available':False,'code':'lesson_ended','message':'Dars tugagan. Materiallar va yozuvlar bilan ishlashingiz mumkin.'}
    if not settings.LIVEKIT_API_KEY or not settings.LIVEKIT_API_SECRET:
        return {'available':False,'code':'media_not_configured','message':'Jonli ovoz va ekran hali ulanmagan. Xonani boshqarish, taklif yaratish va material yuborish ishlaydi.'}
    address = urlsplit(settings.LIVEKIT_PUBLIC_URL)
    loopback = {'localhost', '127.0.0.1', '::1'}
    local_socket = (settings.LOCAL_DEV and not request.is_secure() and
                    urlsplit('http://' + request.get_host()).hostname in loopback and
                    address.scheme == 'ws' and address.hostname in loopback)
    public_socket = (address.scheme == 'wss' and bool(address.hostname) and address.hostname not in loopback)
    if not (local_socket or public_socket) or address.username or address.password:
        return {'available':False,'code':'media_not_configured','message':'Jonli ovoz va ekran hali ulanmagan. Xonani boshqarish, taklif yaratish va material yuborish ishlaydi.'}
    return {'available':True,'code':'ready','message':'','scope':'hotspot' if settings.HOTSPOT_ENABLED else 'standard'}

def active(room):
    if room.ended_at:
        raise ValidationError('Lesson has ended')

class RoomsView(APIView):
    def get(self, request):
        rooms = LessonRoom.objects.filter(memberships__user=request.user, memberships__kicked=False).only('id', 'title', 'ended_at', 'teacher_id').order_by('-created_at')[:100]
        return Response([{**room_data(room), 'is_owner': room.teacher_id == request.user.pk} for room in rooms])
    def post(self, request):
        if not IsTeacher().has_permission(request, self):
            raise PermissionDenied('Only configured teachers create rooms')
        data = validated(CreateRoomSerializer, request.data)
        with transaction.atomic():
            room = LessonRoom.objects.create(teacher=request.user, **data)
            RoomMembership.objects.create(room=room, user=request.user, role='teacher', can_mic=True, can_screen=True, can_camera=True)
        return Response(room_data(room), status=201)

class RoomView(APIView):
    def get(self, request, room_id):
        room = get_object_or_404(LessonRoom.objects.select_related('group'), pk=room_id)
        me = membership(room, request.user)
        if not room.ended_at:
            groups.verify_group_membership(room, request.user)
        members = RoomMembership.objects.filter(room=room, kicked=False).select_related('user')
        return Response({**room_data(room), 'media':media_status(request,room), 'group_linked':bool(room.telegram_chat_id), 'require_group_membership':room.require_group_membership, 'group_membership_enforced':bool(groups.enforced_group(room)), 'telegram_chat_title':room.telegram_chat_title, 'selection':selections.latest(room.pk,request.user), 'invite':invites.current(room) if me.role in ('teacher','admin') else None, 'telegram_chat_id':room.telegram_chat_id if me.role in ('teacher','admin') else None, 'role': me.role, 'can_mic': me.can_mic, 'can_screen': me.can_screen, 'can_camera': livekit.camera_allowed(me), 'removed_members':[{'id':m.user_id,'telegram_id':m.user.telegram_id,'name':m.user.display_name,'role':m.role} for m in RoomMembership.objects.filter(room=room,kicked=True).select_related('user')] if me.role in ('teacher','admin') else [], 'members': [
            {'id': m.user_id, 'telegram_id': m.user.telegram_id, 'name': m.user.display_name, 'role': m.role, 'can_mic': m.can_mic, 'can_screen': m.can_screen, 'can_camera': livekit.camera_allowed(m)} for m in members
        ]})
    def delete(self, request, room_id):
        from .services.rooms import delete_room
        return Response(delete_room(room_id, request.user))

class InviteView(APIView):
    def get(self,request,room_id):
        room=get_object_or_404(LessonRoom,pk=room_id)
        membership(room,request.user,manage=True)
        return Response({'invite':invites.current(room)})
    def post(self, request, room_id):
        data=validated(InviteSerializer,request.data)
        return Response(invites.create(room_id,request.user,**data))

class RevokeInviteView(APIView):
    def post(self,request,room_id):
        invites.revoke(room_id,request.user)
        return Response({'ok':True})

class JoinView(APIView):
    def post(self,request):
        return Response(invites.join(request.user,validated(JoinSerializer,request.data)))

class TokenView(APIView):
    def post(self, request, room_id):
        with transaction.atomic():
            room = get_object_or_404(LessonRoom.objects.select_for_update(), pk=room_id)
            active(room)
            me = membership(room, request.user)
            groups.verify_group_membership(room, request.user)
            status = media_status(request, room)
            if not status['available']:
                return Response({'detail':status['message'],'code':status['code']},status=503)
            return Response({'token': livekit.token(me), 'url': settings.LIVEKIT_PUBLIC_URL})

class MemberView(APIView):
    def post(self, request, room_id, user_id):
        if user_id < 1 or user_id > 2**63 - 1:
            raise Http404
        action = validated(ActionSerializer, request.data)['action']
        with transaction.atomic():
            room = get_object_or_404(LessonRoom.objects.select_for_update(), pk=room_id)
            active(room)
            actor = membership(room, request.user, manage=True)
            target = get_object_or_404(RoomMembership.objects.select_related('room', 'user'), room=room, user_id=user_id)
            if target.role == 'teacher':
                raise PermissionDenied('Teacher is protected')
            if target.role == 'admin' and actor.role != 'teacher':
                raise PermissionDenied('Only the teacher manages administrators')
            if action == 'restore':
                if not target.kicked:return Response({'ok':True})
                target.kicked=False
                target.role='student'
                target.can_mic=target.can_screen=target.can_camera=False
                target.save(update_fields=['role','kicked','can_mic','can_screen','can_camera'])
                activity.member_changed(room, target, 'restore')
                return Response({'ok':True})
            if target.kicked:
                raise PermissionDenied('Member removed')
            if action in ('promote', 'demote'):
                if actor.role != 'teacher':
                    raise PermissionDenied('Only teacher assigns administrators')
                target.role = 'admin' if action == 'promote' else 'student'
                target.can_mic = target.can_screen = target.can_camera = action == 'promote'
            elif action in ('grant_camera','revoke_camera'):
                if actor.role != 'teacher' or target.role != 'admin':
                    raise PermissionDenied('Only the teacher manages administrator camera permissions')
                target.can_camera = action == 'grant_camera'
            elif action == 'kick':
                target.kicked = True
            elif action in ('mute', 'grant_mic'):
                target.can_mic = action == 'grant_mic'
            else:
                target.can_screen = action == 'grant_screen'
            # SFU failure rolls back DB. Offline members are updated on their next token/join.
            async_to_sync(livekit.sync_member)(target, kick=target.kicked)
            target.save(update_fields=['role', 'can_mic', 'can_screen', 'can_camera', 'kicked'])
            activity.member_changed(room, target, action)
        return Response({'ok': True})

class MuteAllView(APIView):
    def post(self, request, room_id):
        with transaction.atomic():
            room = get_object_or_404(LessonRoom.objects.select_for_update(), pk=room_id)
            active(room)
            membership(room, request.user, manage=True)
            targets = list(RoomMembership.objects.select_related('room', 'user').filter(
                room=room, role='student', kicked=False, can_mic=True
            ))
            if targets:
                for target in targets:
                    target.can_mic = False
                async_to_sync(livekit.sync_members)(targets)
                RoomMembership.objects.filter(pk__in=[target.pk for target in targets]).update(
                    can_mic=False, on_floor=False, floor_granted_mic=False
                )
                if room.floor_user_id and any(target.user_id == room.floor_user_id for target in targets):
                    room.floor_user = None
                    room.floor_granted_mic = False
                    room.save(update_fields=['floor_user', 'floor_granted_mic'])
                    activity.sync_legacy_floor(room)
                activity.changed(room)
        return Response({'ok': True, 'muted': len(targets)})

class EndView(APIView):
    def post(self, request, room_id):
        with transaction.atomic():
            room = get_object_or_404(LessonRoom.objects.select_for_update(), pk=room_id)
            membership(room, request.user, manage=True)
            if room.ended_at is None:
                room.ended_at = timezone.now()
                room.save(update_fields=['ended_at'])
            room.invites.update(active=False)
            activity.end(room)
            # Keep the room lock through cleanup so a concurrent reopen cannot
            # have its new media session deleted by this end request.
            media_closed = True
            try:
                async_to_sync(livekit.close)(room)
            except Exception as exc:
                # An external-service failure must not roll back the lesson end.
                # A repeated end request can retry cleanup. Avoid logging secrets
                # that an upstream exception message might contain.
                media_closed = False
                log.warning('LiveKit cleanup failed for ended room %s (%s)', room.pk, type(exc).__name__)
        return Response({'ok': True, 'media_closed': media_closed})

class ReopenView(APIView):
    def post(self,request,room_id):
        from .services.rooms import reopen
        room,changed=reopen(room_id,request.user)
        return Response({'ok':True,**room_data(room),'reopened':changed})

class BindView(APIView):
    def post(self, request, room_id):
        room = get_object_or_404(LessonRoom, pk=room_id)
        membership(room, request.user, manage=True)
        data = validated(BindSerializer, request.data)
        result = bind_group(room.pk, request.user, data['chat_id'], require_group_membership=data['require_group_membership'])
        return Response({'ok': True, **result})
