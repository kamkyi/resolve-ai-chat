"""Tools the support agent can call. Every tool is scoped to one user (and shop, when given)."""
from langchain_core.tools import tool

from knowledge.services import retriever
from orders.models import Order

NOT_FOUND = {"error": "Order not found"}


def build_tools(user, shop=None, conversation=None):
    """Return the agent's tools, bound to `user` (and `shop`) so they only see that user's orders.

    With a `conversation`, the action tools are added too: they create pending refund
    requests and escalations, never final decisions.
    """
    orders = Order.objects.filter(user=user)
    if shop is not None:
        orders = orders.for_shop(shop)

    def _get_order(order_id):
        return orders.filter(pk=order_id).first()

    @tool
    def get_order_details(order_id: int) -> dict:
        """Get full details of the customer's order: product, amount, status, dates, carrier, tracking number and delivery address."""
        order = _get_order(order_id)
        if not order:
            return NOT_FOUND
        return {
            "order_id": order.id,
            "product": order.product_name,
            "amount": str(order.amount),
            "status": order.status,
            "ordered_on": order.created_at.isoformat(),
            "carrier": order.carrier,
            "tracking_number": order.tracking_number,
            "delivery_address": order.delivery,
        }

    @tool
    def get_refund_history(order_id: int) -> dict:
        """Get all past refund requests for the customer's order, with reason, status and date. Use before deciding on a new refund."""
        order = _get_order(order_id)
        if not order:
            return NOT_FOUND
        refunds = [
            {"reason": r.reason, "status": r.status, "requested_on": r.created_at.isoformat()}
            for r in order.refund_requests.order_by("created_at")
        ]
        return {"order_id": order.id, "refunds": refunds, "count": len(refunds)}

    @tool
    def check_delivery_status(order_id: int) -> dict:
        """Check where the customer's order is in delivery: status, carrier, tracking number and a short summary."""
        order = _get_order(order_id)
        if not order:
            return NOT_FOUND
        summaries = {
            "pending": "The order is confirmed and waiting to be dispatched.",
            "dispatched": f"The order is on its way with {order.carrier or 'the carrier'}"
                          + (f" (tracking {order.tracking_number})." if order.tracking_number else "."),
            "delivered": f"The order was delivered to {order.delivery or 'the delivery address'}.",
            "cancelled": "The order was cancelled and will not be delivered.",
        }
        return {
            "order_id": order.id,
            "status": order.status,
            "carrier": order.carrier,
            "tracking_number": order.tracking_number,
            "summary": summaries.get(order.status, f"Status: {order.status}."),
        }

    tools = [get_order_details, get_refund_history, check_delivery_status]

    if shop is not None:

        @tool
        def search_policy(question: str) -> dict:
            """Search the shop's policy documents (terms, privacy, shipping, FAQ) for passages that answer a question."""
            results = retriever.search(shop, question)
            if not results:
                return {"results": [], "note": "No matching policy text found."}
            return {"results": [{"document": r.document_title, "text": r.content} for r in results]}

        tools.append(search_policy)

    if conversation is not None:
        from .escalation import escalate
        from .models import Conversation, SecurityEvent

        @tool
        def create_refund_request(order_id: int, reason: str) -> dict:
            """Ask the shop's refund policy engine for a refund on the customer's order. The engine checks the real order data and returns outcome "approved", "pending" (staff decide) or "denied", with the checks it ran. Report the outcome exactly."""
            from orders import refund_policy

            flagged = Conversation.objects.filter(pk=conversation.pk, flagged=True).exists()
            decision = refund_policy.submit(order_id, user, reason, flagged=flagged)
            if decision.outcome == "denied" and shop is not None:
                SecurityEvent.objects.create(
                    shop=shop, conversation=conversation, kind=SecurityEvent.Kind.POLICY_DENIED,
                    detail="; ".join(c.detail for c in decision.failed)[:255],
                    message=reason[:2000],
                )
            return decision.as_tool_result()

        @tool
        def escalate_to_admin(reason: str, critical: bool = False) -> dict:
            """Alert the shop owner about this conversation. Use when the customer is very unhappy, the problem is outside the policy, or you cannot resolve it. Set critical=True only for threats, legal action, police or abuse: the shop manager then takes over the chat."""
            last_user_message = conversation.messages.filter(role="user").order_by("-created_at").first()
            escalation = escalate(
                conversation, severity="critical" if critical else "high", reason=reason, source="agent",
                trigger_message=last_user_message.content if last_user_message else "",
            )
            return {"escalation_id": escalation.pk, "severity": escalation.severity,
                    "note": "The shop owner has been alerted and will follow up."}

        tools += [create_refund_request, escalate_to_admin]

    return tools
