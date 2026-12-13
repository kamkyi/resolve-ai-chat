from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase

from shops.models import Shop

from .models import Document, DocumentChunk
from .services import retriever
from .services.chunking import chunk_text
from .services.context import cag_context


class ChunkingTests(TestCase):
    def test_short_text_is_one_chunk(self):
        self.assertEqual(chunk_text("Hello.\n\nWorld.", 100, 10), ["Hello.\n\nWorld."])

    def test_long_text_is_split_with_overlap(self):
        text = "\n\n".join(f"Paragraph {i} " + "x" * 50 for i in range(10))
        chunks = chunk_text(text, 200, 20)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(c) <= 200 + 20 + 2 for c in chunks))

    def test_huge_paragraph_is_hard_split(self):
        self.assertGreater(len(chunk_text("y" * 1000, 300, 50)), 3)


class KnowledgeServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        owner = User.objects.create_user("o", password="x")
        cls.shop = Shop.objects.create(name="Shop", owner=owner)
        cls.other = Shop.objects.create(name="Other", owner=owner)

    def test_cag_context_includes_only_ready_active_cag_docs_of_shop(self):
        Document.objects.create(shop=self.shop, title="Refunds", mode="cag", content="30 days", status="ready")
        Document.objects.create(shop=self.shop, title="Draft", mode="cag", content="draft", status="pending")
        Document.objects.create(shop=self.shop, title="Old", mode="cag", content="old", status="ready", is_active=False)
        Document.objects.create(shop=self.other, title="Other", mode="cag", content="nope", status="ready")
        context = cag_context(self.shop)
        self.assertIn("30 days", context)
        for text in ("draft", "old", "nope"):
            self.assertNotIn(text, context)

    @patch("knowledge.services.embeddings.embed_query", return_value=[1.0, 0.0])
    def test_search_ranks_by_similarity_within_shop(self, _):
        doc = Document.objects.create(shop=self.shop, title="FAQ", mode="rag", content="-", status="ready")
        DocumentChunk.objects.create(document=doc, position=0, content="close", embedding=[0.9, 0.1])
        DocumentChunk.objects.create(document=doc, position=1, content="far", embedding=[0.0, 1.0])
        other = Document.objects.create(shop=self.other, title="X", mode="rag", content="-", status="ready")
        DocumentChunk.objects.create(document=other, position=0, content="other shop", embedding=[1.0, 0.0])
        results = retriever.search(self.shop, "question", k=5)
        self.assertEqual([r.content for r in results], ["close", "far"])

    def test_search_without_documents_skips_embedding(self):
        with patch("knowledge.services.embeddings.embed_query") as embed:
            self.assertEqual(retriever.search(self.shop, "q"), [])
            embed.assert_not_called()
