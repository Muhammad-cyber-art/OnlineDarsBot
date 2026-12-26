"""Authenticated chat, read cursors, hand raising and FIFO moderation."""
from asgiref.sync import async_to_sync
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, ValidationError, APIException
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from .models import LessonRoom, RoomMembership, SpeakingRequest, ChatMessage
from .permissions import membership
from .services import activity, groups, livekit

PAGE_SIZE = 50
MAX_MESSAGES = 1000
MAX_HANDS = 500


def active(room):
    if room.ended_at:
        raise ValidationError('Dars yakunlangan. Chat tarixi ochiq, yangi amallar yopilgan.')


def eligible(room):
    return RoomMembership.objects.filter(room=room, kicked=False, user__is_active=True).values('user_id')


def queue(room):
    return SpeakingRequest.objects.filter(room=room, user_id__in=eligible(room)).select_related('user').order_by('id')


def message_data(message):
    return {'id': message.pk, 'user_id': message.sender_id, 'name': message.sender_name,
            'text': message.text, 'created_at': message.created_at}


def page(room, before=None):
    messages = room.chat_messages.all()
    if before is not None:
        messages = messages.filter(pk__lt=before)
    items = list(messages.order_by('-id')[:PAGE_SIZE + 1])
    return {'messages': [message_data(item) for item in reversed(items[:PAGE_SIZE])], 'has_more': len(items) > PAGE_SIZE}


def _unread_summary(room, member):
    latest = room.chat_messages.order_by('-id').values_list('id', flat=True).first() or 0
    unread_count = (
        room.chat_messages.filter(id__gt=member.last_read_message_id).exclude(sender_id=member.user_id).count()
        if latest > member.last_read_message_id
        else 0
    )
    return latest, unread_count


def _active_floor_members(room):
    return list(
        RoomMembership.objects.filter(room=room, on_floor=True, kicked=False, user__is_active=True)
        .select_related('user')
        .order_by('id')
    )


def snapshot(room, member):
    hands = list(queue(room)[:MAX_HANDS])
    latest, unread_count = _unread_summary(room, member)
    speakers = _active_floor_members(room)
    floor = next((m for m in speakers if m.user_id == room.floor_user_id), None)
    if floor is None and room.floor_user_id:
        floor = (
            RoomMembership.objects.filter(room=room, user_id=room.floor_user_id, kicked=False, user__is_active=True)
            .select_related('user')
            .first()
        )
        if floor and not any(m.user_id == floor.user_id for m in speakers):
            speakers.insert(0, floor)
    if floor is None and speakers:
        floor = speakers[0]
    on_floor_ids = {m.user_id for m in speakers}
    return {'version': room.interaction_version, 'ended': bool(room.ended_at),
            'me': {'role': member.role, 'can_mic': member.can_mic, 'can_screen': member.can_screen, 'can_camera': member.can_camera},
            'queue': [{'user_id': hand.user_id, 'name': hand.user.display_name, 'raised_at': hand.created_at} for hand in hands],
            'floor': {'user_id': floor.user_id, 'name': floor.user.display_name} if floor else None,
            'speakers': [{'user_id': item.user_id, 'name': item.user.display_name, 'role': item.role} for item in speakers],
            'has_floor': member.user_id in on_floor_ids,
            'my_position': next((i + 1 for i, hand in enumerate(hands) if hand.user_id == member.user_id), None),
            'can_manage': member.role in ('teacher', 'admin'), 'can_raise': member.role != 'teacher' and not room.ended_at,
            'latest_id': latest, 'last_read_id': member.last_read_message_id,
            'unread_count': unread_count,
            **page(room)}


def validate(cls, data):
    value = cls(data=data)
    value.is_valid(raise_exception=True)
    return value.validated_data


class HandSerializer(serializers.Serializer):
    raised = serializers.BooleanField()


class QueueSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=['next', 'grant', 'finish', 'dismiss', 'clear'])
    user_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1, required=False)


class MessageSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=2000, trim_whitespace=True)
    client_id = serializers.UUIDField()

    def validate_text(self, value):
        if any(ord(char) < 32 and char not in '\n\t' for char in value):
            raise serializers.ValidationError('Xabarda ruxsatsiz belgilar bor.')
        return value


class CursorSerializer(serializers.Serializer):
    through_id = serializers.IntegerField(min_value=0, max_value=2**63 - 1)


class ActivityView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'activity_read'

    def get(self, request, room_id):
        room = get_object_or_404(LessonRoom.objects.select_related('group'), pk=room_id)
        member = membership(room, request.user)
        if not room.ended_at:
            groups.verify_group_membership(room, request.user)
        since = request.query_params.get('since_version')
        if since is not None:
            try:
                since_version = int(since)
            except (TypeError, ValueError):
                since_version = None
            if since_version == room.interaction_version:
                latest, unread_count = _unread_summary(room, member)
                payload = {
                    'unchanged': True,
                    'version': room.interaction_version,
                    'latest_id': latest,
                    'last_read_id': member.last_read_message_id,
                    'unread_count': unread_count,
                }
                response = Response(payload)
                response['Cache-Control'] = 'no-store'
                return response
        response = Response(snapshot(room, member))
        response['Cache-Control'] = 'no-store'
        return response


class HandView(APIView):
    def post(self, request, room_id):
        data = validate(HandSerializer, request.data)
        with transaction.atomic():
            room = get_object_or_404(LessonRoom.objects.select_for_update().select_related('group'), pk=room_id)
            member = membership(room, request.user)
            active(room)
            groups.verify_group_membership(room, request.user)
            if member.role == 'teacher':
                raise PermissionDenied('O‘qituvchi navbatni boshqaradi.')
            if data['raised']:
                if member.on_floor or room.floor_user_id == member.user_id:
                    raise ValidationError('Hozir so‘z sizda. Qayta navbatga turish shart emas.')
                if queue(room).count() >= MAX_HANDS and not SpeakingRequest.objects.filter(room=room, user=request.user).exists():
                    raise ValidationError('Navbat to‘lgan. Birozdan keyin urinib ko‘ring.')
                _, modified = SpeakingRequest.objects.get_or_create(room=room, user=request.user)
            else:
                modified = SpeakingRequest.objects.filter(room=room, user=request.user).delete()[0] > 0
            if modified:
                activity.changed(room)
            return Response(snapshot(room, member))


def sync(member):
    try:
        async_to_sync(livekit.sync_member)(member)
    except Exception:
        error = APIException('Media server bilan aloqa yo‘q. Ruxsat o‘zgarmadi; qayta urinib ko‘ring.')
        error.status_code = 503
        raise error


class QueueView(APIView):
    def post(self, request, room_id):
        data = validate(QueueSerializer, request.data)
        with transaction.atomic():
            room = get_object_or_404(LessonRoom.objects.select_for_update(), pk=room_id)
            member = membership(room, request.user, manage=True)
            active(room)
            action = data['action']
            if action == 'grant':
                if 'user_id' not in data:
                    raise ValidationError({'user_id': 'Qatnashchini tanlang.'})
                target = get_object_or_404(
                    RoomMembership.objects.select_related('room', 'user'),
                    room=room,
                    user_id=data['user_id'],
                    kicked=False,
                    user__is_active=True,
                )
                granted_temp = not target.can_mic and target.role == 'student'
                if not target.can_mic:
                    target.can_mic = True
                    sync(target)
                target.on_floor = True
                if granted_temp:
                    target.floor_granted_mic = True
                target.save(update_fields=['can_mic', 'on_floor', 'floor_granted_mic'])
                SpeakingRequest.objects.filter(room=room, user_id=target.user_id).delete()
                if not room.floor_user_id:
                    room.floor_user_id = target.user_id
                    room.floor_granted_mic = granted_temp
                    room.save(update_fields=['floor_user', 'floor_granted_mic'])
            elif action == 'next':
                if room.floor_user_id and RoomMembership.objects.filter(room=room, user_id=room.floor_user_id, kicked=False, user__is_active=True).exists():
                    raise ValidationError('Avval hozirgi qatnashchining so‘zini yakunlang.')
                hand = queue(room).first()
                if not hand:
                    raise ValidationError('Navbat hozir bo‘sh.')
                target = RoomMembership.objects.select_related('room', 'user').get(room=room, user_id=hand.user_id)
                granted_temp = not target.can_mic and target.role == 'student'
                room.floor_granted_mic = granted_temp
                if not target.can_mic:
                    target.can_mic = True
                    sync(target)
                target.on_floor = True
                target.floor_granted_mic = granted_temp
                target.save(update_fields=['can_mic', 'on_floor', 'floor_granted_mic'])
                room.floor_user_id = target.user_id
                room.save(update_fields=['floor_user', 'floor_granted_mic'])
                hand.delete()
            elif action == 'finish':
                target_id = data.get('user_id')
                if target_id is None:
                    raise ValidationError('So‘z navbati yangilangan. Ro‘yxatni tekshirib qayta urinib ko‘ring.')
                target = RoomMembership.objects.filter(room=room, user_id=target_id, kicked=False).select_related('room', 'user').first()
                is_legacy_match = room.floor_user_id == target_id
                if not target or (not target.on_floor and not is_legacy_match):
                    raise ValidationError('So‘z navbati yangilangan. Ro‘yxatni tekshirib qayta urinib ko‘ring.')
                revoke_mic = (target.floor_granted_mic or (is_legacy_match and room.floor_granted_mic)) and target.role == 'student'
                if revoke_mic:
                    target.can_mic = False
                    sync(target)
                target.on_floor = False
                target.floor_granted_mic = False
                target.save(update_fields=['can_mic', 'on_floor', 'floor_granted_mic'])
                if is_legacy_match:
                    room.floor_user = None
                    room.floor_granted_mic = False
                    room.save(update_fields=['floor_user', 'floor_granted_mic'])
                    activity.sync_legacy_floor(room)
            elif action == 'dismiss':
                if 'user_id' not in data:
                    raise ValidationError({'user_id': 'Qatnashchini tanlang.'})
                SpeakingRequest.objects.filter(room=room, user_id=data['user_id']).delete()
            else:
                SpeakingRequest.objects.filter(room=room).delete()
            activity.changed(room)
            return Response(snapshot(room, member))


class ChatView(APIView):
    throttle_classes = [ScopedRateThrottle]

    def get_throttles(self):
        self.throttle_scope = 'chat_send' if self.request.method == 'POST' else 'activity_read'
        return super().get_throttles()

    def get(self, request, room_id):
        room = get_object_or_404(LessonRoom.objects.select_related('group'), pk=room_id)
        membership(room, request.user)
        if not room.ended_at:
            groups.verify_group_membership(room, request.user)
        before = validate(CursorSerializer, {'through_id': request.query_params.get('before', 0)})['through_id']
        response = Response(page(room, before or None))
        response['Cache-Control'] = 'no-store'
        return response

    def post(self, request, room_id):
        data = validate(MessageSerializer, request.data)
        with transaction.atomic():
            room = get_object_or_404(LessonRoom.objects.select_for_update().select_related('group'), pk=room_id)
            membership(room, request.user)
            active(room)
            groups.verify_group_membership(room, request.user)
            message = ChatMessage.objects.filter(room=room, sender=request.user, client_id=data['client_id']).first()
            created = message is None
            if message:
                if message.text != data['text']:
                    raise ValidationError('Bu xabar identifikatori boshqa matn uchun ishlatilgan.')
            else:
                message = ChatMessage.objects.create(room=room, sender=request.user, sender_name=request.user.display_name, **data)
                cutoff = list(room.chat_messages.order_by('-id').values_list('id', flat=True)[MAX_MESSAGES - 1:MAX_MESSAGES])
                if cutoff:
                    room.chat_messages.filter(pk__lt=cutoff[0]).delete()
                activity.changed(room)
            return Response({'message': message_data(message), 'version': room.interaction_version}, status=201 if created else 200)


class ReadChatView(APIView):
    def post(self, request, room_id):
        through = validate(CursorSerializer, request.data)['through_id']
        room = get_object_or_404(LessonRoom.objects.select_related('group'), pk=room_id)
        member = membership(room, request.user)
        if not room.ended_at:
            groups.verify_group_membership(room, request.user)
        if through > member.last_read_message_id:
            if not room.chat_messages.filter(pk=through).exists():
                raise ValidationError('Bu xabar shu xonada topilmadi.')
            RoomMembership.objects.filter(pk=member.pk, last_read_message_id__lt=through).update(last_read_message_id=through)
            member.refresh_from_db(fields=['last_read_message_id'])
        return Response({'last_read_id': member.last_read_message_id})
