from django.contrib import admin

from .models import AgentLog, Conversation, Escalation, Message, SecurityEvent


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0


class AgentLogInline(admin.TabularInline):
    model = AgentLog
    extra = 0


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "order", "status", "mode", "active_agent", "created_at")
    list_filter = ("status", "mode")
    inlines = [MessageInline, AgentLogInline]


admin.site.register(Message)
admin.site.register(AgentLog)


@admin.register(Escalation)
class EscalationAdmin(admin.ModelAdmin):
    list_display = ("id", "shop", "severity", "status", "reason", "created_at")
    list_filter = ("shop", "severity", "status")


@admin.register(SecurityEvent)
class SecurityEventAdmin(admin.ModelAdmin):
    list_display = ("created_at", "shop", "kind", "detail")
    list_filter = ("shop", "kind")
