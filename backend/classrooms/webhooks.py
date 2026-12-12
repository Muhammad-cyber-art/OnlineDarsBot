from asgiref.sync import async_to_sync
from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from livekit import api
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.exceptions import AuthenticationFailed
from .models import RoomMembership
from .services.livekit import sync_member, close
class LiveKitWebhook(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []
    def post(self, request):
        try:
            event = api.WebhookReceiver(api.TokenVerifier(settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET)).receive(request.body.decode(), request.headers.get('Authorization', ''))
        except Exception:
            raise AuthenticationFailed('Invalid webhook')
        if event.event == 'participant_joined':
            try:
                member = RoomMembership.objects.select_related('room', 'user').get(room_id=event.room.name.removeprefix('lesson-'), user_id=int(event.participant.identity))
            except (RoomMembership.DoesNotExist, ValueError, DjangoValidationError):
                return Response({'ok': True})
            if member.room.ended_at:
                async_to_sync(close)(member.room)
            else:
                async_to_sync(sync_member)(member, kick=member.kicked)
        return Response({'ok': True})
