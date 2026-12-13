from django.contrib import admin

from .models import Document


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "shop", "category", "mode", "status", "is_active")
    list_filter = ("shop", "mode", "status", "category")
    search_fields = ("title",)
    readonly_fields = ("status", "error")
