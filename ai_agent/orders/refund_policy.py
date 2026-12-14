"""Refund policy engine: the only code that may approve a refund.

The AI agent can *ask* for a refund (the create_refund_request tool), but it cannot pass an
amount, a status or a verdict. This module reads the real order from the database, checks it
against the shop's structured RefundPolicy and decides:

    approved  every rule passes and the amount is within the shop's auto-approve limit
    pending   eligible, but a person must decide (over the limit, too many refunds, flagged chat)
    denied    a rule fails; nothing is created

Whatever a customer types, or whatever the model is tricked into saying, these checks don't change.
"""

from dataclasses import asdict, dataclass, field
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import Order, RefundPolicy, RefundRequest

OPEN_STATUSES = ("pending", "approved")


@dataclass
class Check:
    name: str
    passed: bool
    detail: str


@dataclass
class Decision:
    outcome: str  # "approved", "pending" or "denied"
    checks: list[Check] = field(default_factory=list)
    refund: RefundRequest | None = None

    @property
    def failed(self) -> list[Check]:
        return [c for c in self.checks if not c.passed]

    def as_tool_result(self) -> dict:
        notes = {
            "approved": "Approved automatically by the shop's refund policy. The money is returned to the "
                        "original payment method in 5 to 7 business days.",
            "pending": "Recorded. A member of the shop team will decide within 2 business days.",
            "denied": "Not eligible under the shop's refund policy. Explain the failed checks kindly; "
                      "do not promise a refund. Offer to alert the shop owner if the customer disagrees.",
        }
        result = {"outcome": self.outcome, "note": notes[self.outcome],
                  "checks": [asdict(c) for c in self.checks]}
        if self.refund:
            result["refund_request_id"] = self.refund.pk
        return result


def evaluate(order: Order, customer, *, flagged: bool = False) -> Decision:
    """Check an order against its shop's policy. Reads only the database, never the conversation."""
    policy = RefundPolicy.for_shop(order.shop)
    now = timezone.now()
    checks = [Check("order_owner", order.user_id == customer.pk, "The order belongs to this customer.")]

    if order.status == "pending":
        checks.append(Check("refundable_status", True, "Not dispatched yet: can be cancelled for a full refund."))
    elif order.status == "delivered":
        delivered = order.delivered_at or order.updated_at
        deadline = delivered + timedelta(days=policy.window_days)
        checks.append(Check("refundable_status", True, "Delivered."))
        checks.append(Check("within_window", now <= deadline,
                            f"Delivered {delivered:%b %d, %Y}; the {policy.window_days}-day window "
                            f"{'is open until' if now <= deadline else 'closed on'} {deadline:%b %d, %Y}."))
    else:
        detail = {"dispatched": "In transit: refunds open once it is delivered.",
                  "cancelled": "Already cancelled."}.get(order.status, f"Status is {order.status}.")
        checks.append(Check("refundable_status", False, detail))

    open_refund = order.refund_requests.filter(status__in=OPEN_STATUSES).first()
    checks.append(Check("no_open_refund", open_refund is None,
                        "No other refund is open for this order." if open_refund is None
                        else f"Refund #{open_refund.pk} is already {open_refund.status} for this order."))

    if not all(c.passed for c in checks):
        return Decision("denied", checks)

    # Eligible. Decide whether a person must look at it.
    recent = RefundRequest.objects.filter(user=customer, order__shop=order.shop,
                                          created_at__gte=now - timedelta(days=90)).count()
    within_limit = policy.auto_approve_enabled and order.amount <= policy.auto_approve_max_amount
    review_checks = [
        Check("auto_approve_limit", within_limit,
              f"Amount {order.amount} is within the automatic limit {policy.auto_approve_max_amount}."
              if within_limit else "Automatic approval is off or the amount is over the limit: staff decide."),
        Check("customer_history", recent < policy.max_refunds_per_customer_90d,
              f"{recent} refund request(s) in the last 90 days (limit {policy.max_refunds_per_customer_90d})."),
        Check("conversation_clean", not flagged,
              "No manipulation attempts in this chat." if not flagged
              else "This chat contained a manipulation attempt: staff decide."),
    ]
    outcome = "approved" if all(c.passed for c in review_checks) else "pending"
    return Decision(outcome, checks + review_checks)


def submit(order_id: int, customer, reason: str, *, flagged: bool = False) -> Decision:
    """Evaluate and record a refund request atomically. Locks the order so parallel requests
    (a common trick) can't both pass the "no open refund" check."""
    with transaction.atomic():
        order = Order.objects.select_for_update().select_related("shop").filter(pk=order_id, user=customer).first()
        if order is None:
            return Decision("denied", [Check("order_owner", False, "No order with that number for this customer.")])
        decision = evaluate(order, customer, flagged=flagged)
        if decision.outcome == "denied":
            return decision
        approved = decision.outcome == "approved"
        decision.refund = RefundRequest.objects.create(
            order=order, user=customer, reason=reason[:2000], status=decision.outcome,
            policy_checks=[asdict(c) for c in decision.checks],
            decision_source=RefundRequest.DecisionSource.POLICY_ENGINE if approved else "",
            decided_at=timezone.now() if approved else None,
        )
    return decision
