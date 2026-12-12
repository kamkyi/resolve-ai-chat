"""Tools the support agent can call. Every tool is scoped to one user."""
from langchain_core.tools import tool

from orders.models import Order

NOT_FOUND = {"error": "Order not found"}


def build_tools(user):
    """Return the agent's tools, bound to `user` so they only see that user's orders."""

    def _get_order(order_id):
        return Order.objects.filter(pk=order_id, user=user).first()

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

    return [get_order_details, get_refund_history, check_delivery_status]
