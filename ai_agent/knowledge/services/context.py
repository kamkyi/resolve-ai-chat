"""CAG: the shop's always-on policy text for the agent's system prompt."""

from knowledge.models import Document

MAX_CAG_CHARS = 20_000


def cag_context(shop) -> str:
    docs = Document.objects.for_shop(shop).active().filter(mode=Document.Mode.CAG).order_by("category", "title")
    sections = [f"### {doc.title} ({doc.get_category_display()})\n{doc.content.strip()}" for doc in docs]
    return "\n\n".join(sections)[:MAX_CAG_CHARS]
