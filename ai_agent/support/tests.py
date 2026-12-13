import json
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase

from orders.models import Order, RefundRequest
from shops.models import Shop

from .models import AgentLog, Conversation, Message
from .tools import build_tools


class SupportTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("alice", password="x")
        cls.other = User.objects.create_user("bob", password="x")
        cls.shop = Shop.objects.create(name="Test Shop", owner=User.objects.create_user("owner", password="x"))
        cls.order = Order.objects.create(
            shop=cls.shop, user=cls.user, product_name="AC", amount=100, status="dispatched",
            carrier="Delhivery", tracking_number="TRK1", delivery="1 Main St",
        )
        cls.other_order = Order.objects.create(shop=cls.shop, user=cls.other, product_name="Fan", amount=50)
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


class FakeGraph:
    """Stands in for the LangGraph graph: yields (namespace, mode, data) like graph.stream(subgraphs=True)."""

    def stream(self, inputs, stream_mode, subgraphs):
        from langchain_core.messages import AIMessage, AIMessageChunk, ToolMessage

        call = {"name": "check_delivery_status", "args": {"order_id": 1}, "id": "c1", "type": "tool_call"}
        ns = ("general_agent:1",)
        yield (), "custom", {"type": "agent_handoff", "agent": "general"}
        yield ns, "updates", {"model": {"messages": [AIMessage(content="", tool_calls=[call])]}}
        yield ns, "updates", {"tools": {"messages": [ToolMessage(content="{}", name="check_delivery_status", tool_call_id="c1")]}}
        yield ns, "messages", (AIMessageChunk(content="On its "), {"langgraph_node": "model"})
        yield ns, "messages", (AIMessageChunk(content="way."), {"langgraph_node": "model"})
        yield (), "updates", {"general_agent": {"messages": [AIMessage(content="duplicate, ignored")]}}


class ChatApiTests(SupportTestCase):
    def setUp(self):
        self.client.force_login(self.user)

    def post(self, payload):
        return self.client.post("/api/chat/", payload, content_type="application/json")

    def stream_events(self, response):
        body = b"".join(response.streaming_content).decode()
        return [json.loads(line[6:]) for line in body.splitlines() if line.startswith("data: ")]

    @patch("agents.runner.build_graph", return_value=FakeGraph())
    def test_chat_streams_and_saves(self, _):
        response = self.post({"order_id": self.order.id, "message": "Where is it?"})
        self.assertEqual(response["Content-Type"], "text/event-stream")
        events = self.stream_events(response)
        self.assertEqual([e["type"] for e in events],
                         ["conversation", "agent_handoff", "tool_call", "tool_result", "token", "token", "done"])

        convo = Conversation.objects.get(user=self.user, order=self.order)
        self.assertEqual([(m.role, m.content) for m in convo.messages.all()],
                         [("user", "Where is it?"), ("assistant", "On its way.")])
        self.assertEqual(list(convo.logs.values_list("event", flat=True)), ["tool_call", "tool_result", "reply"])

    @patch("agents.runner.build_graph", return_value=FakeGraph())
    def test_conversation_is_reused(self, _):
        for text in ["one", "two"]:
            b"".join(self.post({"order_id": self.order.id, "message": text}).streaming_content)
        self.assertEqual(Conversation.objects.filter(user=self.user).count(), 1)

    @patch("agents.runner.build_graph")
    def test_agent_failure_streams_error(self, build_graph):
        build_graph.return_value.stream.side_effect = RuntimeError("quota")
        events = self.stream_events(self.post({"order_id": self.order.id, "message": "hi"}))
        self.assertEqual(events[-1]["type"], "error")
        self.assertTrue(AgentLog.objects.filter(event="error").exists())

    def test_other_users_order_is_404(self):
        self.assertEqual(self.post({"order_id": self.other_order.id, "message": "hi"}).status_code, 404)

    def test_bad_input(self):
        self.assertEqual(self.post({"order_id": self.order.id, "message": "  "}).status_code, 400)
        self.assertEqual(self.post({"message": "hi"}).status_code, 400)

    @patch("agents.runner.build_graph")
    def test_human_mode_skips_the_ai(self, build_graph):
        convo = Conversation.objects.create(user=self.user, order=self.order, mode="human")
        events = self.stream_events(self.post({"order_id": self.order.id, "message": "Hello?"}))
        self.assertEqual([e["type"] for e in events], ["conversation", "human_mode", "done"])
        build_graph.assert_not_called()
        self.assertEqual(list(convo.messages.values_list("role", flat=True)), ["user"])

    def test_requires_login_and_post(self):
        self.assertEqual(self.client.get("/api/chat/").status_code, 405)
        self.client.logout()
        self.assertEqual(self.post({"order_id": self.order.id, "message": "hi"}).status_code, 302)
