from django.contrib import admin

from .models import AgentLog, Conversation, Message


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0


class AgentLogInline(admin.TabularInline):
    model = AgentLog
    extra = 0


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "order", "status", "created_at")
    list_filter = ("status",)
    inlines = [MessageInline, AgentLogInline]


admin.site.register(Message)
admin.site.register(AgentLog)
