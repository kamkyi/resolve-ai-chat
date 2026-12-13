"""WebSocket consumers. Both are server-to-browser only: browsers send through HTTP POST,
which keeps CSRF, validation and persistence in normal Django views."""

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from shops.models import ShopMembership
from support.models import Conversation

from . import groups


class PushConsumer(AsyncJsonWebsocketConsumer):
    """Joins groups on connect and relays every "push" event as {"event", "payload"}."""

    group_names: list[str]

    async def connect(self):
        user = self.scope["user"]
        self.group_names = await self.allowed_groups(user) if user.is_authenticated else []
        if not self.group_names:
            await self.close(code=4403)
            return
        for name in self.group_names:
            await self.channel_layer.group_add(name, self.channel_name)
        await self.accept()

    async def disconnect(self, code):
        for name in getattr(self, "group_names", []):
            await self.channel_layer.group_discard(name, self.channel_name)

    async def receive_json(self, content, **kwargs):
        pass  # read-only socket

    async def push(self, event):
        await self.send_json({"event": event["event"], "payload": event["payload"]})

    async def allowed_groups(self, user) -> list[str]:
        raise NotImplementedError


class StaffConsumer(PushConsumer):
    """/ws/staff/: escalation alerts for the user's shop (plus platform alerts for superusers)."""

    @database_sync_to_async
    def allowed_groups(self, user):
        names = [groups.shop_staff(shop_id) for shop_id in
                 ShopMembership.objects.filter(user=user, shop__is_active=True).values_list("shop_id", flat=True)]
        if user.is_superuser:
            names.append(groups.PLATFORM)
        return names


class ConversationConsumer(PushConsumer):
    """/ws/chat/<id>/: live messages for one conversation, for its customer and its shop's staff."""

    @database_sync_to_async
    def allowed_groups(self, user):
        conversation_id = self.scope["url_route"]["kwargs"]["conversation_id"]
        convo = Conversation.objects.select_related("order").filter(pk=conversation_id).first()
        if convo is None:
            return []
        is_customer = convo.user_id == user.pk
        is_staff = ShopMembership.objects.filter(user=user, shop_id=convo.order.shop_id).exists()
        return [groups.conversation(convo.pk)] if is_customer or is_staff else []
