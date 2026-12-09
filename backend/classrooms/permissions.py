from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission
from .models import RoomMembership
def membership(room, user, manage=False):
    member = RoomMembership.objects.select_related('room', 'user').filter(room=room, user=user, kicked=False).first()
    if not member or (manage and member.role not in ('teacher', 'admin')):
        raise PermissionDenied('Room permission denied')
    return member
class IsTeacher(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.can_create_rooms)
