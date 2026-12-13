from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator
from django.contrib.auth.models import User
from django.test import TransactionTestCase, override_settings

from ai_agent.asgi import application
from orders.models import Order
from shops.models import Shop
from support.models import Conversation, Message

from . import notify

MEMORY = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}


@override_settings(CHANNEL_LAYERS=MEMORY)
class SocketTests(TransactionTestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", password="x")
        self.stranger = User.objects.create_user("stranger", password="x")
        self.customer = User.objects.create_user("cust", password="x")
        self.shop = Shop.objects.create(name="Shop", owner=self.owner)
        order = Order.objects.create(shop=self.shop, user=self.customer, product_name="AC", amount=10)
        self.convo = Conversation.objects.create(user=self.customer, order=order)

    async def connect(self, path, user):
        communicator = WebsocketCommunicator(application, path, headers=[(b"origin", b"http://localhost"), (b"host", b"localhost")])
        communicator.scope["user"] = user
        connected, code = await communicator.connect()
        return communicator, connected

    async def test_anonymous_and_strangers_are_rejected(self):
        from django.contrib.auth.models import AnonymousUser
        for path, user in [("/ws/staff/", AnonymousUser()), ("/ws/staff/", self.stranger),
                           (f"/ws/chat/{self.convo.pk}/", self.stranger)]:
            communicator, connected = await self.connect(path, user)
            self.assertFalse(connected, path)
            await communicator.disconnect()

    async def test_owner_gets_escalation_alert(self):
        communicator, connected = await self.connect("/ws/staff/", self.owner)
        self.assertTrue(connected)
        from support.models import Escalation
        esc = await sync_to_async(Escalation.objects.create)(
            shop=self.shop, conversation=self.convo, severity="critical", reason="police", source="keywords")
        await sync_to_async(notify.escalation_event)(esc)
        message = await communicator.receive_json_from(timeout=2)
        self.assertEqual(message["event"], "escalation.created")
        self.assertEqual((message["payload"]["severity"], message["payload"]["order_id"]), ("critical", self.convo.order_id))
        await communicator.disconnect()

    async def test_customer_receives_staff_message(self):
        communicator, connected = await self.connect(f"/ws/chat/{self.convo.pk}/", self.customer)
        self.assertTrue(connected)
        message = await sync_to_async(Message.objects.create)(conversation=self.convo, role="staff", content="Hi, owner here")
        await sync_to_async(notify.chat_message)(message)
        received = await communicator.receive_json_from(timeout=2)
        self.assertEqual((received["event"], received["payload"]["content"]), ("chat.message", "Hi, owner here"))
        await communicator.disconnect()
