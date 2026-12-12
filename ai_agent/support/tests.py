from django.contrib.auth.models import User
from django.test import TestCase

from orders.models import Order, RefundRequest

from .models import AgentLog, Conversation, Message
from .tools import build_tools


class SupportTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("alice", password="x")
        cls.other = User.objects.create_user("bob", password="x")
        cls.order = Order.objects.create(
            user=cls.user, product_name="AC", amount=100, status="dispatched",
            carrier="Delhivery", tracking_number="TRK1", delivery="1 Main St",
        )
        cls.other_order = Order.objects.create(user=cls.other, product_name="Fan", amount=50)
        RefundRequest.objects.create(order=cls.order, user=cls.user, reason="Noisy", status="denied")
        cls.tools = {t.name: t for t in build_tools(cls.user)}

    def call(self, name, order_id):
        return self.tools[name].invoke({"order_id": order_id})


class ModelTests(SupportTestCase):
    def test_conversation_relations(self):
        convo = Conversation.objects.create(user=self.user, order=self.order)
        Message.objects.create(conversation=convo, role="user", content="Hi")
        Message.objects.create(conversation=convo, role="assistant", content="Hello")
        AgentLog.objects.create(conversation=convo, event="tool_call", tool_name="get_order_details")
        self.assertEqual([m.role for m in convo.messages.all()], ["user", "assistant"])
        self.assertEqual(convo.logs.count(), 1)
        self.assertEqual(convo.status, "open")


class ToolTests(SupportTestCase):
    def test_get_order_details(self):
        result = self.call("get_order_details", self.order.id)
        self.assertEqual(result["product"], "AC")
        self.assertEqual(result["tracking_number"], "TRK1")

    def test_get_refund_history(self):
        result = self.call("get_refund_history", self.order.id)
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["refunds"][0]["status"], "denied")

    def test_check_delivery_status(self):
        result = self.call("check_delivery_status", self.order.id)
        self.assertEqual(result["status"], "dispatched")
        self.assertIn("Delhivery", result["summary"])

    def test_tools_hide_other_users_orders(self):
        for name in self.tools:
            self.assertEqual(self.call(name, self.other_order.id), {"error": "Order not found"})

    def test_missing_order(self):
        self.assertEqual(self.call("get_order_details", 99999), {"error": "Order not found"})
