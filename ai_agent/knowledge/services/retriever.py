"""Vector search over a shop's RAG documents.

Embeddings are stored with each DocumentChunk and ranked by cosine similarity.
This keeps one interface (`search`) so a dedicated vector store such as Chroma,
pgvector or Qdrant can replace it without touching the agents.
"""

import math
from dataclasses import dataclass

from django.conf import settings

from knowledge.models import Document, DocumentChunk

from . import embeddings


@dataclass
class SearchResult:
    document_title: str
    content: str
    score: float


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def search(shop, query: str, k: int | None = None) -> list[SearchResult]:
    chunks = DocumentChunk.objects.filter(
        document__in=Document.objects.for_shop(shop).active().filter(mode=Document.Mode.RAG)
    ).select_related("document")
    if not chunks.exists():
        return []
    query_vector = embeddings.embed_query(query)
    scored = [
        SearchResult(chunk.document.title, chunk.content, _cosine(query_vector, chunk.embedding))
        for chunk in chunks
    ]
    scored.sort(key=lambda r: r.score, reverse=True)
    return scored[: k or settings.KNOWLEDGE_TOP_K]
