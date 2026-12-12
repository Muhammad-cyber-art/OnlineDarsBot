from rest_framework import serializers
from rest_framework.views import APIView
from rest_framework.response import Response
from .services.roles import assign_admin
class RoleSerializer(serializers.Serializer):
    telegram_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    enabled = serializers.BooleanField()
class AdminRoleView(APIView):
    def post(self, request, room_id):
        data = RoleSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        member = assign_admin(room_id, request.user, **data.validated_data)
        return Response({'user_id': member.user_id, 'role': member.role})
