from django.contrib.auth.models import User
from django.core.validators import FileExtensionValidator
from django.db import models

from orders.models import TimeStampAbstract
from shops.querysets import ShopScopedQuerySet

ALLOWED_EXTENSIONS = ["pdf", "docx", "md", "txt"]


def document_upload_path(instance, filename):
    return f"knowledge/shop_{instance.shop_id}/{filename}"


class DocumentQuerySet(ShopScopedQuerySet):
    def active(self):
        return self.filter(is_active=True, status=Document.Status.READY)


class Document(TimeStampAbstract):
    class Category(models.TextChoices):
        REFUND = "refund", "Refund & returns"
        SHIPPING = "shipping", "Shipping & delivery"
        PRIVACY = "privacy", "Privacy"
        LEGAL = "legal", "Terms & legal"
        FAQ = "faq", "FAQ"
        OTHER = "other", "Other"

    class Mode(models.TextChoices):
        CAG = "cag", "CAG: always in the agent's context"
        RAG = "rag", "RAG: searched when relevant"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        READY = "ready", "Ready"
        FAILED = "failed", "Failed"

    shop = models.ForeignKey("shops.Shop", on_delete=models.CASCADE, related_name="documents")
    title = models.CharField(max_length=200)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER)
    mode = models.CharField(max_length=3, choices=Mode.choices, default=Mode.RAG)
    content = models.TextField(blank=True, help_text="Paste text here, or upload a file.")
    file = models.FileField(
        upload_to=document_upload_path, blank=True,
        validators=[FileExtensionValidator(ALLOWED_EXTENSIONS)],
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    error = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    uploaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="+")

    objects = DocumentQuerySet.as_manager()

    class Meta:
        ordering = ["mode", "title"]

    def __str__(self):
        return f"{self.title} ({self.get_mode_display()})"


class DocumentChunk(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="chunks")
    position = models.PositiveIntegerField()
    content = models.TextField()
    embedding = models.JSONField()

    class Meta:
        ordering = ["document", "position"]
        constraints = [models.UniqueConstraint(fields=["document", "position"], name="unique_chunk_position")]

    def __str__(self):
        return f"{self.document.title} #{self.position}"
