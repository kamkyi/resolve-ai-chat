from django.contrib import admin
from .models import Product, Order, RefundRequest
# Register your models here.

@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display= ("name","price")

@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    pass

@admin.register(RefundRequest)
class RefundRequest(admin.ModelAdmin):
    pass