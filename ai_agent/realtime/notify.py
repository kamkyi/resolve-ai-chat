"""Push events to connected browsers. Safe to call from sync code; never raises."""

import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

from . import groups

logger = logging.getLogger(__name__)


def _send(group: str, event: str, payload: dict) -> None:
    layer = get_channel_layer()
    if layer is None:
        return
    try:
        # "type" routes to the consumer method: escalation.created -> escalation_created
        async_to_sync(layer.group_send)(group, {"type": "push", "event": event, "payload": payload})
    except Exception:  # noqa: BLE001 - a notification must never break the request
        logger.exception("Realtime push to %s failed", group)


def escalation_payload(escalation) -> dict:
    conversation = escalation.conversation
    order = conversation.order
    customer = conversation.user
    return {
        "id": escalation.pk,
        "severity": escalation.severity,
        "status": escalation.status,
        "reason": escalation.reason,
        "message": escalation.trigger_message[:300],
        "customer": customer.get_full_name() or customer.get_username(),
        "phone": order.contact_phone,
        "order_id": order.pk,
        "conversation_id": conversation.pk,
        "shop": escalation.shop.name,
        "created_at": escalation.created_at.isoformat(),
    }


def escalation_event(escalation, event: str = "escalation.created", *, platform: bool = False) -> None:
    payload = escalation_payload(escalation)
    _send(groups.shop_staff(escalation.shop_id), event, payload)
    if platform:
        _send(groups.PLATFORM, event, payload)


def chat_message(message) -> None:
    sender = message.conversation.user if message.role == "user" else None
    _send(groups.conversation(message.conversation_id), "chat.message", {
        "id": message.pk,
        "role": message.role,
        "content": message.content,
        "sender": sender.get_username() if sender else "",
        "created_at": message.created_at.isoformat(),
    })


def chat_mode(conversation) -> None:
    _send(groups.conversation(conversation.pk), "chat.mode", {"mode": conversation.mode})


def security_event(event) -> None:
    conversation = event.conversation
    _send(groups.shop_staff(event.shop_id), "security.event", {
        "id": event.pk,
        "kind": event.kind,
        "label": event.get_kind_display(),
        "detail": event.detail,
        "customer": conversation.user.get_username(),
        "order_id": conversation.order_id,
        "conversation_id": conversation.pk,
    })
