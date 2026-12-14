from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone

from shops.querysets import ShopScopedQuerySet

class TimeStampAbstract(models.Model):
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        abstract = True
    
    def save(self,*args,**kwargs):
        if not kwargs.pop("skip_updated_at", False):
            self.updated_at = timezone.now()
        super().save(*args,**kwargs)

# Create your models here.
class Product(TimeStampAbstract):
    shop = models.ForeignKey("shops.Shop", on_delete=models.CASCADE, related_name="products")
    name = models.CharField(max_length=50)
    price = models.DecimalField(decimal_places=2,max_digits=10)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=50)
    in_stock = models.BooleanField(default=True)

    objects = ShopScopedQuerySet.as_manager()

    def __str__(self):
        return f"Product Name ->{self.name} Price -> {self.price} Category -> {self.category}"

class Order(TimeStampAbstract):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("dispatched", "Dispatched"),
        ("delivered", "Delivered"),
        ("cancelled", "Cancelled"),
    ]
    shop = models.ForeignKey("shops.Shop", on_delete=models.CASCADE, related_name="orders")
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, related_name="orders")
    user = models.ForeignKey(User, on_delete=models.SET_NULL,null=True, related_name="orders")
    product_name = models.CharField(max_length=100)
    amount = models.DecimalField(decimal_places=2, max_digits=10, default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    carrier = models.CharField(max_length=50, blank=True)
    tracking_number = models.CharField(max_length=255, blank=True)
    delivery = models.CharField(max_length=255, blank=True)
    contact_phone = models.CharField(max_length=30, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)

    objects = ShopScopedQuerySet.as_manager()

    def __str__(self):
        return f"Order Id #{self.id} Product Name {self.product_name} Tracking Number {self.tracking_number} Status {self.status}"

class RefundRequest(TimeStampAbstract):
    STATUS_CHOICES = [
        ("approved","Approved"),
        ("denied","Denied"),
        ("pending", "Pending")
    ]

    class DecisionSource(models.TextChoices):
        NONE = "", "Not decided"
        POLICY_ENGINE = "policy_engine", "Policy engine (automatic)"
        HUMAN = "human", "Shop staff"

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="refund_requests")
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="refund_requests")
    reason = models.TextField()
    status = models.CharField(max_length=25, choices=STATUS_CHOICES, default="pending")
    decision_source = models.CharField(max_length=20, choices=DecisionSource.choices, default="", blank=True)
    decided_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    policy_checks = models.JSONField(default=list, blank=True,
                                     help_text="The policy engine's checks at request time: name, passed, detail.")

    def __str__(self):
        return f"Order id #{self.order.id} Status {self.status}"


class RefundPolicy(TimeStampAbstract):
    """The rules the policy engine enforces. The CAG/RAG documents explain policy to the AI;
    only these fields decide. Nothing a customer or the LLM says can change them."""

    shop = models.OneToOneField("shops.Shop", on_delete=models.CASCADE, related_name="refund_policy")
    window_days = models.PositiveIntegerField(default=30, help_text="Days after delivery a refund can be requested.")
    auto_approve_enabled = models.BooleanField(
        default=False, help_text="Approve eligible low-value refunds automatically, without waiting for staff.")
    auto_approve_max_amount = models.DecimalField(
        max_digits=10, decimal_places=2, default=0, help_text="Eligible refunds up to this amount are approved automatically.")
    max_refunds_per_customer_90d = models.PositiveIntegerField(
        default=2, help_text="More refunds than this in 90 days always go to staff.")

    class Meta:
        verbose_name_plural = "refund policies"

    def __str__(self):
        return f"Refund policy for {self.shop}"

    @classmethod
    def for_shop(cls, shop):
        policy, _ = cls.objects.get_or_create(shop=shop)
        return policy
