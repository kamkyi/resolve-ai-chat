"""Give every shop a sample refund policy (CAG) and FAQ (RAG) so the agents have something to use.

    python manage.py seed_knowledge          # skip shops that already have documents
    python manage.py seed_knowledge --force  # replace the sample documents
"""

from django.core.management.base import BaseCommand

from knowledge.models import Document
from knowledge.services.indexing import index_document
from shops.models import Shop

REFUND_POLICY = """Refund and return policy for {shop}

1. Customers can request a refund within 30 days of delivery.
2. Items must be unused and in their original packaging, unless they arrived damaged or faulty.
3. Damaged or faulty items: a full refund or a free replacement, at the customer's choice. A photo of the damage is required.
4. Orders that have not been dispatched can be cancelled for a full refund.
5. Approved refunds are paid to the original payment method within 5 to 7 business days.
6. Only one refund request per order can be open at a time. A denied request can be appealed once by a human agent.
7. The AI assistant cannot approve refunds. It records the request and a member of the {shop} team decides within 2 business days.
8. If a customer is very upset, threatens legal action or mentions the police, hand the conversation to the shop owner immediately."""

FAQ = """Frequently asked questions: {shop}

How long does delivery take?
Standard delivery takes 3 to 5 business days in metro cities and 5 to 8 business days elsewhere. Express delivery takes 1 to 2 business days.

Which carriers do you use?
We ship with BlueDart, Delhivery and Ekart. The carrier and tracking number appear on the order page once the order is dispatched.

Can I change my delivery address?
Addresses can be changed only before dispatch. Contact support and a team member will update it.

Can I exchange an item instead of a refund?
Yes. Exchanges follow the same 30-day rule as refunds and are shipped free once the original item is picked up.

How do you use my personal data?
We use your name, address and phone number only to deliver orders and provide support. We never sell personal data. You can ask us to delete your account at any time.

How do I contact a human?
Ask the AI assistant for a human, or email {email}. Urgent issues are escalated to the shop owner."""


class Command(BaseCommand):
    help = "Create a sample refund policy (CAG) and FAQ (RAG) for every shop."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Replace existing sample documents.")

    def handle(self, *args, force=False, **options):
        samples = [
            ("Refund and return policy", Document.Category.REFUND, Document.Mode.CAG, REFUND_POLICY),
            ("Customer FAQ", Document.Category.FAQ, Document.Mode.RAG, FAQ),
        ]
        for shop in Shop.objects.all():
            if shop.documents.exists() and not force:
                self.stdout.write(f"{shop.name}: has documents, skipped")
                continue
            for title, category, mode, template in samples:
                shop.documents.filter(title=title).delete()
                doc = Document.objects.create(
                    shop=shop, title=title, category=category, mode=mode, uploaded_by=shop.owner,
                    content=template.format(shop=shop.name, email=shop.support_email or "our support team"),
                )
                index_document(doc)
                style = self.style.SUCCESS if doc.status == Document.Status.READY else self.style.ERROR
                self.stdout.write(style(f"{shop.name}: {title} ({mode.upper()}) -> {doc.status} {doc.error}".rstrip()))
