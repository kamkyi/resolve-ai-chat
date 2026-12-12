from django.contrib.auth.models import User
from django.db import models

from orders.models import Order, TimeStampAbstract


class Conversation(TimeStampAbstract):
    STATUS_CHOICES = [("open", "Open"), ("closed", "Closed")]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="conversations")
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="conversations")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="open")

    def __str__(self):
        return f"Conversation #{self.id} — Order #{self.order_id} ({self.status})"


class Message(TimeStampAbstract):
    ROLE_CHOICES = [("user", "User"), ("assistant", "Assistant"), ("tool", "Tool")]

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=10, choices=ROLE_CHOICES)
    content = models.TextField()

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.role}: {self.content[:50]}"


class AgentLog(TimeStampAbstract):
    EVENT_CHOICES = [
        ("thinking", "Thinking"),
        ("tool_call", "Tool call"),
        ("tool_result", "Tool result"),
        ("reply", "Reply"),
        ("error", "Error"),
    ]

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="logs")
    event = models.CharField(max_length=20, choices=EVENT_CHOICES)
    tool_name = models.CharField(max_length=50, blank=True)
    payload = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.event} {self.tool_name}".strip()
