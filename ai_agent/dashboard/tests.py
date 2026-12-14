from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from knowledge.models import Document
from orders.models import Order, RefundRequest
from shops.models import Shop, ShopMembership


def fake_embed(texts):
    return [[float(len(t)), 1.0] for t in texts]


@override_settings(MEDIA_ROOT="/private/tmp/resolve-ai-test-media")
class DashboardTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user("owner@a.com", password="x")
        cls.other_owner = User.objects.create_user("owner@b.com", password="x")
        cls.customer = User.objects.create_user("carol", email="carol@example.com", password="x")
        cls.admin = User.objects.create_superuser("root", password="x")
        cls.shop = Shop.objects.create(name="Shop A", owner=cls.owner)
        cls.other_shop = Shop.objects.create(name="Shop B", owner=cls.other_owner)
        cls.order = Order.objects.create(shop=cls.shop, user=cls.customer, product_name="AC", amount=100)
        cls.other_order = Order.objects.create(shop=cls.other_shop, user=cls.customer, product_name="Fan", amount=50)
        cls.refund = RefundRequest.objects.create(order=cls.order, user=cls.customer, reason="Broken")
        cls.other_refund = RefundRequest.objects.create(order=cls.other_order, user=cls.customer, reason="Late")


class HomeRedirectTests(DashboardTestCase):
    def test_owner_goes_to_dashboard(self):
        self.client.force_login(self.owner)
        self.assertRedirects(self.client.get("/"), "/staff/")

    def test_customer_goes_to_orders(self):
        self.client.force_login(self.customer)
        self.assertRedirects(self.client.get("/"), "/orders/")

    def test_superuser_goes_to_platform(self):
        self.client.force_login(self.admin)
        self.assertRedirects(self.client.get("/"), "/staff/platform/")


class ShopIsolationTests(DashboardTestCase):
    def setUp(self):
        self.client.force_login(self.owner)

    def test_pages_render(self):
        for url in ["/staff/", "/staff/orders/", "/staff/refunds/", "/staff/conversations/",
                    "/staff/knowledge/", "/staff/knowledge/new/", "/staff/settings/", "/staff/security/",
                    f"/staff/orders/{self.order.pk}/"]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_order_list_shows_only_own_shop(self):
        response = self.client.get("/staff/orders/")
        self.assertContains(response, "AC")
        self.assertNotContains(response, "Fan")

    def test_other_shop_order_is_404(self):
        self.assertEqual(self.client.get(f"/staff/orders/{self.other_order.pk}/").status_code, 404)

    def test_customer_cannot_open_dashboard(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get("/staff/").status_code, 403)

    def test_agent_cannot_open_settings(self):
        agent = User.objects.create_user("agent", password="x")
        ShopMembership.objects.create(shop=self.shop, user=agent, role="agent")
        self.client.force_login(agent)
        self.assertEqual(self.client.get("/staff/").status_code, 200)
        self.assertEqual(self.client.get("/staff/settings/").status_code, 403)

    def test_owner_cannot_open_platform(self):
        self.assertEqual(self.client.get("/staff/platform/").status_code, 403)


class RefundDecisionTests(DashboardTestCase):
    def setUp(self):
        self.client.force_login(self.owner)

    def test_approve(self):
        self.client.post(f"/staff/refunds/{self.refund.pk}/decide/", {"decision": "approve"})
        self.refund.refresh_from_db()
        self.assertEqual((self.refund.status, self.refund.decision_source, self.refund.decided_by),
                         ("approved", "human", self.owner))

    def test_owner_sets_refund_policy(self):
        self.client.post("/staff/settings/", {
            "shop-name": "Shop A", "shop-support_email": "", "shop-support_phone": "",
            "policy-window_days": 14, "policy-auto_approve_enabled": "on",
            "policy-auto_approve_max_amount": "1500", "policy-max_refunds_per_customer_90d": 3,
        })
        from orders.models import RefundPolicy
        policy = RefundPolicy.objects.get(shop=self.shop)
        self.assertEqual((policy.window_days, policy.auto_approve_enabled, str(policy.auto_approve_max_amount)),
                         (14, True, "1500.00"))

    def test_cannot_decide_other_shops_refund(self):
        response = self.client.post(f"/staff/refunds/{self.other_refund.pk}/decide/", {"decision": "approve"})
        self.assertEqual(response.status_code, 404)

    def test_decided_refund_is_locked(self):
        self.refund.status = "denied"
        self.refund.save()
        self.client.post(f"/staff/refunds/{self.refund.pk}/decide/", {"decision": "approve"})
        self.refund.refresh_from_db()
        self.assertEqual(self.refund.status, "denied")

    def test_external_next_is_ignored(self):
        response = self.client.post(f"/staff/refunds/{self.refund.pk}/decide/",
                                    {"decision": "deny", "next": "https://evil.example"})
        self.assertRedirects(response, "/staff/refunds/", fetch_redirect_response=False)


@patch("knowledge.services.embeddings.embed_documents", side_effect=fake_embed)
class KnowledgeBaseTests(DashboardTestCase):
    def setUp(self):
        self.client.force_login(self.owner)

    def test_create_cag_document(self, _):
        self.client.post("/staff/knowledge/new/", {"title": "Refund policy", "category": "refund", "mode": "cag",
                                                   "content": "Refunds within 30 days.", "is_active": "on"})
        doc = Document.objects.get()
        self.assertEqual((doc.shop, doc.status, doc.chunks.count()), (self.shop, "ready", 0))

    def test_create_rag_document_from_file(self, embed):
        upload = SimpleUploadedFile("faq.md", b"# FAQ\n\nShipping takes 3 days.\n\nReturns are free.")
        self.client.post("/staff/knowledge/new/", {"title": "FAQ", "category": "faq", "mode": "rag",
                                                   "file": upload, "is_active": "on"})
        doc = Document.objects.get()
        self.assertEqual(doc.status, "ready")
        self.assertIn("Shipping takes 3 days", doc.content)
        self.assertGreaterEqual(doc.chunks.count(), 1)
        embed.assert_called_once()

    def test_requires_text_or_file(self, _):
        response = self.client.post("/staff/knowledge/new/", {"title": "Empty", "category": "faq", "mode": "rag"})
        self.assertContains(response, "Paste the text or upload a file.")
        self.assertFalse(Document.objects.exists())

    def test_embedding_failure_marks_document_failed(self, embed):
        embed.side_effect = RuntimeError("quota exceeded")
        self.client.post("/staff/knowledge/new/", {"title": "Terms", "category": "legal", "mode": "rag",
                                                   "content": "Long terms.", "is_active": "on"})
        doc = Document.objects.get()
        self.assertEqual(doc.status, "failed")
        self.assertIn("quota exceeded", doc.error)

    def test_cannot_edit_other_shops_document(self, _):
        doc = Document.objects.create(shop=self.other_shop, title="Secret", content="x", mode="cag")
        self.assertEqual(self.client.get(f"/staff/knowledge/{doc.pk}/").status_code, 404)
        self.assertEqual(self.client.post(f"/staff/knowledge/{doc.pk}/delete/").status_code, 404)


class PlatformTests(DashboardTestCase):
    def setUp(self):
        self.client.force_login(self.admin)

    def test_create_shop_with_new_owner(self):
        response = self.client.post("/staff/platform/shops/new/", {
            "name": "Green Grocer", "owner_email": "grocer@example.com", "owner_password": "a-Strong-pass-42",
        })
        self.assertRedirects(response, "/staff/platform/")
        shop = Shop.objects.get(slug="green-grocer")
        self.assertEqual(shop.owner.username, "grocer@example.com")
        self.assertTrue(shop.owner.check_password("a-Strong-pass-42"))
        self.assertTrue(shop.memberships.filter(user=shop.owner, role="owner").exists())

    def test_create_shop_reuses_existing_owner(self):
        self.client.post("/staff/platform/shops/new/", {"name": "Second Shop", "owner_email": "carol@example.com"})
        self.assertEqual(Shop.objects.get(slug="second-shop").owner, self.customer)

    def test_new_owner_needs_password(self):
        response = self.client.post("/staff/platform/shops/new/", {"name": "X", "owner_email": "new@example.com"})
        self.assertContains(response, "A password is required")

    def test_duplicate_shop_name_rejected(self):
        response = self.client.post("/staff/platform/shops/new/", {"name": "Shop A", "owner_email": "carol@example.com"})
        self.assertContains(response, "already exists")


@patch("support.escalation.notify")
class EscalationDashboardTests(DashboardTestCase):
    def setUp(self):
        from support.models import Conversation, Escalation
        self.client.force_login(self.owner)
        self.convo = Conversation.objects.create(user=self.customer, order=self.order, mode="human")
        self.escalation = Escalation.objects.create(shop=self.shop, conversation=self.convo, severity="critical",
                                                    reason="police", source="keywords", trigger_message="police!")
        other_convo = Conversation.objects.create(user=self.customer, order=self.other_order)
        self.other = Escalation.objects.create(shop=self.other_shop, conversation=other_convo, severity="high",
                                               reason="x", source="keywords")

    def test_list_and_detail(self, _):
        response = self.client.get("/staff/escalations/")
        self.assertContains(response, "police")
        self.assertNotContains(response, f"/staff/escalations/{self.other.pk}/")
        self.assertContains(self.client.get(f"/staff/escalations/{self.escalation.pk}/"), "police!")

    def test_other_shop_escalation_is_404(self, _):
        self.assertEqual(self.client.get(f"/staff/escalations/{self.other.pk}/").status_code, 404)
        self.assertEqual(self.client.post(f"/staff/escalations/{self.other.pk}/reply/", {"message": "hi"}).status_code, 404)

    def test_reply_saves_staff_message(self, notify):
        response = self.client.post(f"/staff/escalations/{self.escalation.pk}/reply/", {"message": "Owner here"})
        self.assertEqual(response.json()["role"], "staff")
        self.assertEqual(self.convo.messages.get().content, "Owner here")
        notify.chat_message.assert_called_once()

    def test_reply_rejects_empty(self, _):
        self.assertEqual(self.client.post(f"/staff/escalations/{self.escalation.pk}/reply/", {"message": " "}).status_code, 400)

    def test_call_then_resolve(self, _):
        self.client.post(f"/staff/escalations/{self.escalation.pk}/call/", {"outcome": "Calmed down"})
        self.client.post(f"/staff/escalations/{self.escalation.pk}/resolve/", {"notes": "Reship", "return_to_ai": "on"})
        self.escalation.refresh_from_db()
        self.convo.refresh_from_db()
        self.assertEqual((self.escalation.status, self.escalation.call_outcome, self.convo.mode), ("resolved", "Calmed down", "ai"))

    def test_sidebar_badge_counts_open(self, _):
        self.assertContains(self.client.get("/staff/"), 'id="escalation-badge"')
