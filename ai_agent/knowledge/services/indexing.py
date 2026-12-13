"""Prepare a document for the agents: extract text, then chunk and embed for RAG."""

import logging

from django.conf import settings
from django.db import transaction

from knowledge.models import Document, DocumentChunk

from . import embeddings
from .chunking import chunk_text
from .loaders import extract_text

logger = logging.getLogger(__name__)


def index_document(document: Document) -> Document:
    """Index a document. Never raises: failures are stored on the document."""
    try:
        if document.file and not document.content:
            document.content = extract_text(document.file)
        if not document.content.strip():
            raise ValueError("The document has no text.")

        with transaction.atomic():
            document.chunks.all().delete()
            if document.mode == Document.Mode.RAG:
                pieces = chunk_text(document.content, settings.KNOWLEDGE_CHUNK_SIZE, settings.KNOWLEDGE_CHUNK_OVERLAP)
                vectors = embeddings.embed_documents(pieces)
                DocumentChunk.objects.bulk_create(
                    DocumentChunk(document=document, position=i, content=text, embedding=vector)
                    for i, (text, vector) in enumerate(zip(pieces, vectors))
                )
            document.status, document.error = Document.Status.READY, ""
            document.save()
    except Exception as exc:  # noqa: BLE001 - shown to the shop owner
        logger.exception("Indexing failed for document %s", document.pk)
        document.status, document.error = Document.Status.FAILED, str(exc)[:1000]
        document.save()
    return document
