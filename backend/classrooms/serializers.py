from rest_framework import serializers
class CreateRoomSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=160)

    def validate_title(self, value):
        if '\x00' in value:
            raise serializers.ValidationError('Sarlavhada ruxsatsiz belgi bor.')
        return value
class InviteSerializer(serializers.Serializer):
    require_key = serializers.BooleanField(default=True)
    hours = serializers.IntegerField(min_value=1, max_value=168, default=24)
    
class JoinSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=40,required=False)
    payload = serializers.CharField(max_length=64,required=False)
    proof = serializers.RegexField(r'^[A-Za-z0-9_-]{16}$',required=False,allow_blank=True,default='')
    key = serializers.CharField(max_length=128,required=False,allow_blank=True,default='')
    def validate(self,data):
        for field in ('token', 'payload', 'key'):
            if '\x00' in (data.get(field) or ''):
                raise serializers.ValidationError('Taklif ma’lumotlarida ruxsatsiz belgi bor.')
        if data.get('payload'):
            if data.get('token') or data.get('proof'):
                raise serializers.ValidationError('Taklifni faqat bitta usulda yuboring.')
            from .services.invites import parse_payload
            data.update(parse_payload(data.pop('payload')))
        if not data.get('token'):
            raise serializers.ValidationError('Taklif havolasi yoki token kerak.')
        return data
class ActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=['mute', 'grant_mic', 'grant_screen', 'revoke_screen', 'grant_camera', 'revoke_camera', 'kick', 'promote', 'demote', 'restore'])
class BindSerializer(serializers.Serializer):
    chat_id = serializers.IntegerField(min_value=-(2**63), max_value=-1)
    require_group_membership = serializers.BooleanField(required=False, default=None, allow_null=True)
