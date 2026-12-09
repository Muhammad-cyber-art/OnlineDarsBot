import time
import uuid
from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser
from rest_framework.exceptions import ValidationError
from .models import LessonRoom
from .permissions import membership
from .services import deliveries

class UploadView(APIView):
    parser_classes=[MultiPartParser]
    def post(self,request,room_id):
        room=get_object_or_404(LessonRoom,pk=room_id)
        membership(room,request.user,manage=True)
        if request.user.telegram_id<=0:raise ValidationError('Lokal demo hisobi haqiqiy Telegram fayllarini yubora olmaydi.')
        lock=deliveries.acquire(room.pk);upload=None;started=time.monotonic()
        try:
            upload=request.FILES.get('file')
            if not upload or not 0<upload.size<=settings.MAX_UPLOAD_BYTES:raise ValidationError('45 MiB gacha bo‘lgan faylni tanlang.')
            try:identifier=str(uuid.UUID(request.data.get('upload_id') or str(uuid.uuid4())))
            except (ValueError,TypeError):raise ValidationError('Yuborish identifikatori noto‘g‘ri.')
            if deliveries.cache.get(deliveries.slot_key(room.pk))!=lock:raise ValidationError('Yuklash juda uzoq davom etdi. Faylni qayta tanlang.')
            target=request.data.get('target','self')
            note=request.data.get('note','').strip()
            if len(note)>500:raise ValidationError('Izoh 500 belgidan oshmasin.')
            existing=deliveries.cache.get(deliveries.report_key(room.pk,identifier))
            if existing and existing['sender']!=request.user.pk:raise ValidationError('Bu yuborish identifikatori allaqachon ishlatilgan.')
            if existing and (existing['target']!=target or existing['name']!=upload.name or existing['size']!=upload.size or existing['note']!=note):
                raise ValidationError('Bu yuborish oldin boshlangan. Uning holatini tekshiring; yangi ulashish uchun faylni qayta tanlang.')
            if existing and existing['file_id']:
                return Response({'file_id':existing['file_id'],'delivery':deliveries.public(existing)})
            report=existing or deliveries.new_report(room,request.user,upload,target,note,identifier)
            report=deliveries.run(report,room,request.user,lock,upload.temporary_file_path(),started+150)
            result={'file_id':report['file_id'],'delivery':deliveries.public(report)}
            if not report['file_id']:
                return Response({'detail':'Fayl Telegram’ga yuborilmadi. Lokal nusxa saqlangan.','delivery':result['delivery']},status=502)
            return Response(result)
        finally:
            if upload:upload.close()
            deliveries.release(lock,room.pk)

class DeliveryListView(APIView):
    def get(self,request,room_id):
        room=get_object_or_404(LessonRoom,pk=room_id)
        membership(room,request.user,manage=True)
        result=[]
        for identifier in deliveries.cache.get(deliveries.index_key(room.pk),[]):
            try:result.append(deliveries.public(deliveries.get_report(room,identifier)))
            except ValidationError:continue
        return Response(result)

class DeliveryRetryView(APIView):
    def post(self,request,room_id,delivery_id):
        room=get_object_or_404(LessonRoom,pk=room_id)
        membership(room,request.user,manage=True)
        if request.user.telegram_id<=0:raise ValidationError('Demo hisobi bilan yuborib bo‘lmaydi.')
        lock=deliveries.acquire(room.pk)
        try:
            report=deliveries.get_report(room,str(delivery_id))
            if not report['file_id']:raise ValidationError('Telegram’da nusxa saqlanmagan. Lokal faylni qayta tanlang.')
            report=deliveries.run(report,room,request.user,lock)
            return Response({'file_id':report['file_id'],'delivery':deliveries.public(report)})
        finally:deliveries.release(lock,room.pk)
