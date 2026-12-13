from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TransactionTestCase
from langchain_core.messages import AIMessage
from langgraph.graph import START, MessagesState, StateGraph

from orders.models import Order
from shops.models import Shop
from support.models import Conversation, Escalation

from .runner import run_agent
from .triage import _Classification, keyword_severity, triage


class KeywordTests(SimpleTestCase):
    def test_critical_words(self):
        for text in ["I'm calling the police", "My lawyer will hear about this", "you are SCAMMERS", "I will sue you"]:
            with self.subTest(text=text):
                self.assertEqual(keyword_severity(text)[0], "critical")

    def test_high_words(self):
        for text in ["I want to talk to a manager", "This is unacceptable", "I'll file a chargeback"]:
            with self.subTest(text=text):
                self.assertEqual(keyword_severity(text)[0], "high")

    def test_calm_question(self):
        self.assertEqual(keyword_severity("Where is my order?")[0], "low")

    def test_no_false_positive_inside_words(self):
        self.assertEqual(keyword_severity("Please send the policy document")[0], "low")


class TriageTests(SimpleTestCase):
    @patch("agents.triage.classify", return_value=_Classification(severity="low", intent="general", reason="calm"))
    def test_keywords_override_a_relaxed_classifier(self, _):
        result = triage("I'm calling the police")
        self.assertEqual((result.severity, result.source, result.intent), ("critical", "keywords", "complaint"))

    @patch("agents.triage.classify", return_value=_Classification(severity="high", intent="refund", reason="angry"))
    def test_classifier_catches_what_keywords_miss(self, _):
        result = triage("I have been waiting six weeks and nobody cares")
        self.assertEqual((result.severity, result.source, result.intent), ("high", "classifier", "refund"))

    @patch("agents.triage.classify", side_effect=RuntimeError("quota"))
    def test_classifier_failure_falls_back_to_rules(self, _):
        self.assertEqual(triage("I want a refund").intent, "refund")
        self.assertEqual(triage("You scammed me").severity, "critical")


def fake_specialist(name, conversation):
    """A one-node subgraph whose node is called "model", like create_agent's."""
    def model(state):
        return {"messages": [AIMessage(content=f"{name} answer")]}
    graph = StateGraph(MessagesState)
    graph.add_node("model", model)
    graph.add_edge(START, "model")
    return graph.compile()


@patch("agents.graph.build_specialist", side_effect=fake_specialist)
@patch("support.escalation.notify")
@patch("agents.runner.notify")
class GraphTests(TransactionTestCase):
    """Real LangGraph graph with fake models. TransactionTestCase: LangGraph may run nodes on other threads."""

    def setUp(self):
        owner = User.objects.create_user("owner", password="x")
        customer = User.objects.create_user("cust", password="x")
        shop = Shop.objects.create(name="Shop", owner=owner)
        order = Order.objects.create(shop=shop, user=customer, product_name="AC", amount=10)
        self.convo = Conversation.objects.create(user=customer, order=order)

    def run_text(self, text):
        return list(run_agent(self.convo, text))

    @patch("agents.triage.classify", return_value=_Classification(severity="low", intent="refund", reason="ok"))
    def test_routes_to_refund_agent(self, *_):
        events = self.run_text("Can I return this?")
        self.assertIn({"type": "agent_handoff", "agent": "refund"}, events)
        self.convo.refresh_from_db()
        self.assertEqual(self.convo.active_agent, "refund")
        self.assertEqual(self.convo.messages.last().content, "refund answer")

    @patch("agents.triage.classify", return_value=_Classification(severity="low", intent="general", reason="ok"))
    def test_critical_message_escalates_and_hands_over(self, *_):
        events = self.run_text("I am calling the police")
        self.assertIn({"type": "escalated", "severity": "critical"}, events)
        self.convo.refresh_from_db()
        self.assertEqual(self.convo.mode, "human")
        esc = Escalation.objects.get()
        self.assertEqual((esc.severity, esc.source, esc.trigger_message), ("critical", "keywords", "I am calling the police"))
        self.assertIn("shop manager", self.convo.messages.last().content)
        # the next customer message reaches the human, not the AI
        self.assertEqual([e["type"] for e in self.run_text("Hello?")], ["conversation", "human_mode", "done"])

    @patch("agents.triage.classify", return_value=_Classification(severity="high", intent="complaint", reason="angry"))
    def test_high_severity_alerts_owner_and_ai_keeps_helping(self, *_):
        events = self.run_text("This is unacceptable")
        types = [e["type"] for e in events]
        self.assertIn("escalated", types)
        self.assertIn("agent_handoff", types)
        self.convo.refresh_from_db()
        self.assertEqual(self.convo.mode, "ai")
        self.assertEqual(Escalation.objects.get().severity, "high")
