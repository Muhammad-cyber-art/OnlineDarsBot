"""Bot-connected Telegram groups listing and management actions for teachers."""
import secrets
from django.conf import settings
from django.db.models import Q
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import LessonRoom, TelegramGroup
from .permissions import IsTeacher
from .services import groups


class BotGroupSyncSerializer(serializers.Serializer):
    chat_id = serializers.IntegerField(max_value=-1, min_value=-(2**63))
    title = serializers.CharField(max_length=255, required=False, allow_blank=True, default='')
    chat_type = serializers.ChoiceField(choices=['group', 'supergroup'], required=False, default='group')
    bot_status = serializers.ChoiceField(
        choices=['administrator', 'member', 'restricted', 'left', 'kicked'],
        required=False,
        default='member',
    )
    actor_telegram_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1, required=False, allow_null=True)
    member_count = serializers.IntegerField(min_value=0, max_value=2**31 - 1, required=False, allow_null=True)
    invite_link = serializers.CharField(max_length=255, required=False, allow_blank=True, allow_null=True)

    def validate_title(self, value):
        return value.replace('\x00', '')

    def validate_invite_link(self, value):
        return value.replace('\x00', '') if value else value


def parse_chat_id(value):
    try:
        cid = int(value)
    except (TypeError, ValueError):
        raise ValidationError('Guruh identifikatori noto‘g‘ri.')
    if not -(2**63) <= cid <= -1:
        raise ValidationError('Guruh identifikatori noto‘g‘ri.')
    return cid


class GroupRoomActionSerializer(serializers.Serializer):
    room_id = serializers.UUIDField()
    require_group_membership = serializers.BooleanField(required=False, default=None, allow_null=True)


def serialize_group(group, linked_rooms):
    return {
        'chat_id': group.chat_id,
        'title': group.title or 'Telegram guruh',
        'chat_type': group.chat_type,
        'bot_status': group.bot_status,
        'bot_is_admin': group.bot_status == 'administrator',
        'is_active': group.is_active,
        'member_count': group.member_count,
        'updated_at': group.updated_at,
        'linked_rooms': linked_rooms,
    }


def list_payload(user):
    managed_rooms = list(
        LessonRoom.objects.filter(
            Q(teacher=user) | Q(memberships__user=user, memberships__kicked=False, memberships__role__in=('teacher', 'admin'))
        )
        .select_related('group')
        .distinct()
        .only('id', 'title', 'ended_at', 'telegram_chat_id', 'telegram_chat_title', 'created_at', 'group')
        .order_by('-created_at')[:100]
    )
    by_chat = {}
    for room in managed_rooms:
        if room.telegram_chat_id:
            group = TelegramGroup.objects.filter(chat_id=room.telegram_chat_id).first()
            if not group:
                group, _ = TelegramGroup.objects.get_or_create(
                    chat_id=room.telegram_chat_id,
                    defaults={
                        'title': (room.telegram_chat_title or 'Telegram guruh')[:255],
                        'chat_type': 'supergroup' if str(room.telegram_chat_id).startswith('-100') else 'group',
                        'bot_status': 'administrator',
                        'is_active': True,
                    },
                )
            if not room.group_id:
                LessonRoom.objects.filter(pk=room.pk, group__isnull=True).update(group=group)
            by_chat.setdefault(room.telegram_chat_id, []).append({
                'id': str(room.pk),
                'title': room.title,
                'ended': bool(room.ended_at),
            })
    visible_filter = Q(chat_id__in=by_chat.keys()) | Q(added_by_telegram_id__isnull=True)
    if user.telegram_id > 0:
        visible_filter |= Q(added_by_telegram_id=user.telegram_id)
    group_rows = list(TelegramGroup.objects.filter(visible_filter).order_by('-is_active', '-updated_at')[:100])
    return {
        'groups': [serialize_group(group, by_chat.get(group.chat_id, [])) for group in group_rows],
        'rooms': [{'id': str(room.pk), 'title': room.title, 'ended': bool(room.ended_at), 'telegram_chat_id': room.telegram_chat_id} for room in managed_rooms],
    }


class BotGroupSyncView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    def post(self, request):
        secret = request.headers.get('X-Bot-Secret', '')
        if not settings.BOT_INTERNAL_SECRET or not secrets.compare_digest(secret, settings.BOT_INTERNAL_SECRET):
            raise AuthenticationFailed('Bot authentication failed')
        serializer = BotGroupSyncSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        group = groups.sync_from_bot(**serializer.validated_data)
        return Response({'ok': True, 'chat_id': group.chat_id, 'is_active': group.is_active})


class GroupsView(APIView):
    permission_classes = [IsTeacher]

    def get(self, request):
        return Response(list_payload(request.user))


class GroupSyncView(APIView):
    permission_classes = [IsTeacher]

    def post(self, request, chat_id):
        result = groups.refresh_group(parse_chat_id(chat_id), request.user)
        return Response({**list_payload(request.user), 'actor_is_admin': result['actor_is_admin']})


class GroupBindView(APIView):
    permission_classes = [IsTeacher]

    def post(self, request, chat_id):
        serializer = GroupRoomActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = groups.bind_group(
            serializer.validated_data['room_id'],
            request.user,
            parse_chat_id(chat_id),
            require_group_membership=serializer.validated_data.get('require_group_membership'),
        )
        return Response({'ok': True, **result, **list_payload(request.user)})


class GroupUnbindView(APIView):
    permission_classes = [IsTeacher]

    def post(self, request, chat_id):
        serializer = GroupRoomActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        groups.unbind_group(serializer.validated_data['room_id'], request.user, parse_chat_id(chat_id))
        return Response({'ok': True, **list_payload(request.user)})


class GroupSendInviteView(APIView):
    permission_classes = [IsTeacher]

    def post(self, request, chat_id):
        serializer = GroupRoomActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = groups.send_invite_to_group(parse_chat_id(chat_id), serializer.validated_data['room_id'], request.user)
        return Response({**result, **list_payload(request.user)})


class GroupLeaveView(APIView):
    permission_classes = [IsTeacher]

    def post(self, request, chat_id):
        groups.remove_bot_from_group(parse_chat_id(chat_id), request.user)
        return Response({'ok': True, **list_payload(request.user)})
