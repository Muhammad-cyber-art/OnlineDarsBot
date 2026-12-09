from django.urls import path, re_path
from users.views import AuthView, BotIdentityView, DesktopLoginView, MeView
from classrooms.views import RoomsView, RoomView, InviteView, JoinView, MemberView, MuteAllView, TokenView, UploadView, EndView, BindView, RevokeInviteView, ReopenView
from classrooms.groups_views import BotGroupSyncView, GroupsView, GroupSyncView, GroupBindView, GroupUnbindView, GroupSendInviteView, GroupLeaveView
from classrooms.webhooks import LiveKitWebhook
from classrooms.admin_roles import AdminRoleView
from classrooms.selections import SelectionView, SelectionBridgeView
from classrooms.deliveries import DeliveryListView, DeliveryRetryView
from users.browser_login import BrowserLoginStartView, BrowserLoginCompleteView, BrowserLoginBridgeView
from classrooms.activity import ActivityView, HandView, QueueView, ChatView, ReadChatView
urlpatterns = [
    path('api/rooms/<uuid:room_id>/activity', ActivityView.as_view()),
    path('api/rooms/<uuid:room_id>/hand', HandView.as_view()),
    path('api/rooms/<uuid:room_id>/queue', QueueView.as_view()),
    path('api/rooms/<uuid:room_id>/chat', ChatView.as_view()),
    path('api/rooms/<uuid:room_id>/chat/read', ReadChatView.as_view()),
    path('api/auth/browser',BrowserLoginStartView.as_view()),
    path('api/auth/browser/complete',BrowserLoginCompleteView.as_view()),
    path('api/internal/browser-login/<slug:login_id>',BrowserLoginBridgeView.as_view()),
    path("api/rooms/<uuid:room_id>/deliveries", DeliveryListView.as_view()),
    path("api/rooms/<uuid:room_id>/deliveries/<uuid:delivery_id>/retry", DeliveryRetryView.as_view()),
    path("api/rooms/<uuid:room_id>/invite/revoke", RevokeInviteView.as_view()),
    path("api/rooms/<uuid:room_id>/selection", SelectionView.as_view()),
    path("api/rooms/<uuid:room_id>/selection/<str:token>", SelectionView.as_view()),
    path("api/internal/selections/<str:token>", SelectionBridgeView.as_view()),
    path("api/rooms/<uuid:room_id>/admins", AdminRoleView.as_view()),
    path("api/livekit/webhook", LiveKitWebhook.as_view()),
    path('api/auth/telegram', AuthView.as_view()), path('api/auth/desktop', DesktopLoginView.as_view()),
    path('api/auth/me', MeView.as_view()),
    path('api/internal/identity', BotIdentityView.as_view()),
    path('api/internal/groups/sync', BotGroupSyncView.as_view()),
    path('api/groups', GroupsView.as_view()),
    re_path(r'^api/groups/(?P<chat_id>-[0-9]+)/sync$', GroupSyncView.as_view()),
    re_path(r'^api/groups/(?P<chat_id>-[0-9]+)/bind$', GroupBindView.as_view()),
    re_path(r'^api/groups/(?P<chat_id>-[0-9]+)/unbind$', GroupUnbindView.as_view()),
    re_path(r'^api/groups/(?P<chat_id>-[0-9]+)/send-invite$', GroupSendInviteView.as_view()),
    re_path(r'^api/groups/(?P<chat_id>-[0-9]+)/leave$', GroupLeaveView.as_view()),
    path('api/rooms', RoomsView.as_view()), path('api/join', JoinView.as_view()),
    path('api/rooms/<uuid:room_id>', RoomView.as_view()),
    path('api/rooms/<uuid:room_id>/invite', InviteView.as_view()),
    path('api/rooms/<uuid:room_id>/token', TokenView.as_view()),
    path('api/rooms/<uuid:room_id>/members/<int:user_id>', MemberView.as_view()),
    path('api/rooms/<uuid:room_id>/mute-all', MuteAllView.as_view()),
    path('api/rooms/<uuid:room_id>/upload', UploadView.as_view()),
    path('api/rooms/<uuid:room_id>/end', EndView.as_view()),
    path('api/rooms/<uuid:room_id>/reopen', ReopenView.as_view()),
    path('api/rooms/<uuid:room_id>/bind', BindView.as_view()),
]
