"""Raise, update and close escalations. The only place that changes Conversation.mode."""

from django.db import transaction
from django.utils import timezone

from realtime import notify

from .models import AgentLog, Conversation, Escalation, Message

SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2, "critical": 3}
HANDOFF_MESSAGE = (
    "I'm sorry this has been so frustrating. I've alerted the shop manager, and they'll join this chat "
    "or call you shortly. You don't need to repeat anything; they can see our whole conversation."
)


def escalate(conversation: Conversation, *, severity: str, reason: str, source: str, trigger_message: str = "") -> Escalation:
    """Open an escalation, or raise the severity of the one already open. Critical hands the chat to a human."""
    with transaction.atomic():
        escalation = (
            Escalation.objects.select_for_update()
            .filter(conversation=conversation, status__in=[Escalation.Status.OPEN, Escalation.Status.ACKNOWLEDGED])
            .first()
        )
        created = escalation is None
        if created:
            escalation = Escalation.objects.create(
                shop_id=conversation.order.shop_id, conversation=conversation, severity=severity,
                reason=reason[:255], source=source, trigger_message=trigger_message,
            )
        elif SEVERITY_RANK[severity] > SEVERITY_RANK[escalation.severity]:
            escalation.severity, escalation.reason, escalation.trigger_message = severity, reason[:255], trigger_message
            escalation.save()
        else:
            return escalation  # already escalated at this level or higher

        if severity == Escalation.Severity.CRITICAL and conversation.mode != Conversation.Mode.HUMAN:
            conversation.mode = Conversation.Mode.HUMAN
            conversation.save(update_fields=["mode", "updated_at"])
        AgentLog.objects.create(conversation=conversation, event="escalation",
                                payload={"escalation": escalation.pk, "severity": severity, "reason": reason, "source": source})

    transaction.on_commit(lambda: notify.escalation_event(
        escalation, "escalation.created" if created else "escalation.updated"))
    if severity == Escalation.Severity.CRITICAL:
        transaction.on_commit(lambda: notify.chat_mode(conversation))
    return escalation


def acknowledge(escalation: Escalation, user) -> Escalation:
    if escalation.status == Escalation.Status.OPEN:
        escalation.status = Escalation.Status.ACKNOWLEDGED
        escalation.acknowledged_at = timezone.now()
        escalation.assigned_to = user
        escalation.save()
        notify.escalation_event(escalation, "escalation.updated")
    return escalation


def staff_reply(conversation: Conversation, user, text: str) -> Message:
    """A shop staff member writes to the customer. Taking over puts the chat in human mode."""
    if conversation.mode != Conversation.Mode.HUMAN:
        conversation.mode = Conversation.Mode.HUMAN
        conversation.save(update_fields=["mode", "updated_at"])
        notify.chat_mode(conversation)
    message = Message.objects.create(conversation=conversation, role="staff", content=text)
    for escalation in conversation.escalations.filter(status=Escalation.Status.OPEN):
        acknowledge(escalation, user)
    notify.chat_message(message)
    return message


def log_call(escalation: Escalation, user, outcome: str) -> Escalation:
    acknowledge(escalation, user)
    escalation.call_outcome = outcome
    escalation.called_at = timezone.now()
    escalation.save()
    return escalation


def resolve(escalation: Escalation, user, notes: str, *, return_to_ai: bool = True) -> Escalation:
    acknowledge(escalation, user)
    escalation.status = Escalation.Status.RESOLVED
    escalation.resolved_at = timezone.now()
    escalation.resolution_notes = notes
    escalation.save()
    conversation = escalation.conversation
    still_open = conversation.escalations.exclude(status=Escalation.Status.RESOLVED).exists()
    if return_to_ai and not still_open and conversation.mode == Conversation.Mode.HUMAN:
        conversation.mode = Conversation.Mode.AI
        conversation.save(update_fields=["mode", "updated_at"])
        notify.chat_mode(conversation)
    notify.escalation_event(escalation, "escalation.updated")
    return escalation
