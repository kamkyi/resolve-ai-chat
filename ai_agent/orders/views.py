from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render

from support.models import Message

from .models import Order


@login_required
def order_list(request):
    orders = Order.objects.filter(user=request.user).order_by("-created_at")
    return render(request, "orders/order_list.html", {"orders": orders})


@login_required
def order_detail(request, pk):
    order = get_object_or_404(Order, pk=pk, user=request.user)
    refunds = order.refund_requests.order_by("created_at")
    conversation = order.conversations.filter(user=request.user, status="open").order_by("-created_at").first()
    chat_history = (
        conversation.messages.filter(role__in=["user", "assistant", "staff"]).order_by("created_at")
        if conversation else Message.objects.none()
    )
    return render(request, "orders/order_detail.html", {
        "order": order, "refunds": refunds, "conversation": conversation, "chat_history": chat_history,
    })
