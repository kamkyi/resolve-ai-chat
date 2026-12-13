from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone

from orders.models import Order
from shops.models import Shop
from support import escalation as service
from support.management.commands.check_escalations import realert_overdue
from support.models import Conversation, Escalation


@patch("support.escalation.notify")
class EscalationServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user("owner", password="x")
        cls.customer = User.objects.create_user("cust", password="x")
        cls.shop = Shop.objects.create(name="Shop", owner=cls.owner)
        cls.order = Order.objects.create(shop=cls.shop, user=cls.customer, product_name="AC", amount=10)

    def setUp(self):
        self.convo = Conversation.objects.create(user=self.customer, order=self.order)

    def escalate(self, severity):
        with self.captureOnCommitCallbacks(execute=True):
            return service.escalate(self.convo, severity=severity, reason="r", source="test", trigger_message="msg")

    def test_high_alerts_without_handing_over(self, notify):
        esc = self.escalate("high")
        self.convo.refresh_from_db()
        self.assertEqual((esc.severity, esc.shop, self.convo.mode), ("high", self.shop, "ai"))
        notify.escalation_event.assert_called_once_with(esc, "escalation.created")

    def test_critical_hands_chat_to_human(self, notify):
        self.escalate("critical")
        self.convo.refresh_from_db()
        self.assertEqual(self.convo.mode, "human")
        notify.chat_mode.assert_called_once()

    def test_one_open_escalation_per_conversation_and_upgrade(self, notify):
        first = self.escalate("high")
        self.escalate("high")
        upgraded = self.escalate("critical")
        self.assertEqual(Escalation.objects.count(), 1)
        self.assertEqual((first.pk, upgraded.severity), (upgraded.pk, "critical"))

    def test_staff_reply_takes_over_and_acknowledges(self, notify):
        esc = self.escalate("high")
        message = service.staff_reply(self.convo, self.owner, "Hi, I'm the owner.")
        esc.refresh_from_db()
        self.convo.refresh_from_db()
        self.assertEqual((message.role, self.convo.mode, esc.status, esc.assigned_to), ("staff", "human", "acknowledged", self.owner))

    def test_resolve_returns_chat_to_ai(self, notify):
        esc = self.escalate("critical")
        service.resolve(esc, self.owner, "Sorted by phone")
        esc.refresh_from_db()
        self.convo.refresh_from_db()
        self.assertEqual((esc.status, esc.resolution_notes, self.convo.mode), ("resolved", "Sorted by phone", "ai"))

    def test_resolve_can_keep_human_mode(self, notify):
        esc = self.escalate("critical")
        service.resolve(esc, self.owner, "", return_to_ai=False)
        self.convo.refresh_from_db()
        self.assertEqual(self.convo.mode, "human")

    @override_settings(ESCALATION_SLA_MINUTES=5)
    def test_sla_realerts_once(self, notify):
        esc = self.escalate("critical")
        Escalation.objects.filter(pk=esc.pk).update(created_at=timezone.now() - timedelta(minutes=6))
        with patch("support.management.commands.check_escalations.notify") as sla_notify:
            self.assertEqual(realert_overdue(), 1)
            self.assertEqual(realert_overdue(), 0)
            sla_notify.escalation_event.assert_called_once()
