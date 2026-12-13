from django.contrib import admin

from .models import Order, Product, RefundRequest


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "shop", "price", "in_stock")
    list_filter = ("shop", "in_stock")
    search_fields = ("name",)


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("id", "shop", "user", "product_name", "amount", "status")
    list_filter = ("shop", "status")
    search_fields = ("product_name", "tracking_number", "user__username")


@admin.register(RefundRequest)
class RefundRequestAdmin(admin.ModelAdmin):
    list_display = ("id", "order", "user", "status", "created_at")
    list_filter = ("status",)
