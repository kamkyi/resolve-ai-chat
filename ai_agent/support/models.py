from django.contrib.auth.models import User
from django.db import models

from orders.models import Order, TimeStampAbstract


class Conversation(TimeStampAbstract):
    STATUS_CHOICES = [("open", "Open"), ("closed", "Closed")]

    class Mode(models.TextChoices):
        AI = "ai", "AI assistant"
        HUMAN = "human", "Shop staff"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="conversations")
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="conversations")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="open")
    mode = models.CharField(max_length=10, choices=Mode.choices, default=Mode.AI)
    active_agent = models.CharField(max_length=20, blank=True)
    flagged = models.BooleanField(default=False, help_text="Manipulation attempt seen: automatic approvals are off.")

    def __str__(self):
        return f"Conversation #{self.id} — Order #{self.order_id} ({self.status})"


class Message(TimeStampAbstract):
    ROLE_CHOICES = [("user", "User"), ("assistant", "Assistant"), ("staff", "Shop staff"), ("tool", "Tool")]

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
        ("triage", "Triage"),
        ("handoff", "Agent handoff"),
        ("escalation", "Escalation"),
        ("security", "Security"),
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


class Escalation(TimeStampAbstract):
    class Severity(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        ACKNOWLEDGED = "acknowledged", "Acknowledged"
        RESOLVED = "resolved", "Resolved"

    shop = models.ForeignKey("shops.Shop", on_delete=models.CASCADE, related_name="escalations")
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="escalations")
    severity = models.CharField(max_length=10, choices=Severity.choices)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.OPEN)
    reason = models.CharField(max_length=255)
    trigger_message = models.TextField(blank=True)
    source = models.CharField(max_length=30, help_text="What raised it: keywords, classifier or an agent.")
    assigned_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution_notes = models.TextField(blank=True)
    call_outcome = models.TextField(blank=True)
    called_at = models.DateTimeField(null=True, blank=True)
    sla_alerted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["shop", "status"])]

    def __str__(self):
        return f"{self.get_severity_display()} escalation #{self.pk} ({self.status})"

    @property
    def is_open(self):
        return self.status != self.Status.RESOLVED


class SecurityEvent(TimeStampAbstract):
    """A blocked or suspicious attempt to manipulate the AI agent. Shown on the staff Security page."""

    class Kind(models.TextChoices):
        PROMPT_INJECTION = "prompt_injection", "Prompt injection"
        FALSE_CLAIM = "false_claim", "Unverifiable claim"
        OUTPUT_BLOCKED = "output_blocked", "Unsafe reply blocked"
        POLICY_DENIED = "policy_denied", "Refund denied by policy engine"

    shop = models.ForeignKey("shops.Shop", on_delete=models.CASCADE, related_name="security_events")
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="security_events")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    detail = models.CharField(max_length=255)
    message = models.TextField(blank=True, help_text="The customer message or blocked reply.")

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["shop", "-created_at"])]

    def __str__(self):
        return f"{self.get_kind_display()}: {self.detail}"
