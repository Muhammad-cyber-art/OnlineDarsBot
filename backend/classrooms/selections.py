import secrets
from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import BasePermission
from .models import LessonRoom
from .services import selections

class IsInternalBot(BasePermission):
    def has_permission(self,request,view):
        return bool(request.user.is_authenticated and settings.BOT_INTERNAL_SECRET and secrets.compare_digest(request.headers.get('X-Bot-Secret',''),settings.BOT_INTERNAL_SECRET))

class SelectionSerializer(serializers.Serializer):
    kind=serializers.ChoiceField(choices=['admin','group'])

class CompleteSerializer(serializers.Serializer):
    request_id=serializers.IntegerField(min_value=1,max_value=2**31-1)
    user_id=serializers.IntegerField(min_value=1,max_value=2**63-1,required=False)
    first_name=serializers.CharField(max_length=150,required=False,allow_blank=True)
    last_name=serializers.CharField(max_length=150,required=False,allow_blank=True)
    chat_id=serializers.IntegerField(max_value=-1,min_value=-(2**63),required=False)
    cancel=serializers.BooleanField(default=False)

class SelectionView(APIView):
    def post(self,request,room_id):
        data=SelectionSerializer(data=request.data);data.is_valid(raise_exception=True)
        room=get_object_or_404(LessonRoom,pk=room_id)
        return Response(selections.create(room,request.user,data.validated_data['kind']),status=201)
    def get(self,request,room_id,token):
        context,_=selections.context_for(token,request.user,room_id)
        return Response(selections.public(context))

class SelectionBridgeView(APIView):
    permission_classes=[IsInternalBot]
    def get(self,request,token):
        context,room=selections.context_for(token,request.user)
        return Response({**context,'room_title':room.title})
    def post(self,request,token):
        data=CompleteSerializer(data=request.data);data.is_valid(raise_exception=True)
        return Response(selections.complete(token,request.user,data.validated_data))
