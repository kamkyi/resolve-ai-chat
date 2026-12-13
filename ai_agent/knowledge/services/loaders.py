"""Turn an uploaded file into plain text."""

from pathlib import Path


def extract_text(file) -> str:
    suffix = Path(file.name).suffix.lower()
    file.open("rb")
    try:
        if suffix == ".pdf":
            from pypdf import PdfReader

            return "\n\n".join(page.extract_text() or "" for page in PdfReader(file).pages)
        if suffix == ".docx":
            from docx import Document as DocxDocument

            return "\n".join(p.text for p in DocxDocument(file).paragraphs)
        return file.read().decode("utf-8", errors="replace")
    finally:
        file.close()
