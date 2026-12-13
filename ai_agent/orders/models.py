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

    objects = ShopScopedQuerySet.as_manager()

    def __str__(self):
        return f"Order Id #{self.id} Product Name {self.product_name} Tracking Number {self.tracking_number} Status {self.status}"

class RefundRequest(TimeStampAbstract):
    STATUS_CHOICES = [
        ("approved","Approved"),
        ("denied","Denied"),
        ("pending", "Pending")
    ]
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="refund_requests")
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="refund_requests")
    reason = models.TextField()
    status = models.CharField(max_length=25, choices=STATUS_CHOICES, default="pending")

    def __str__(self):
        return f"Order id #{self.order.id} Status {self.status}"
