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
    chat_history = Message.objects.filter(
        conversation__user=request.user, conversation__order=order, conversation__status="open",
        role__in=["user", "assistant"],
    ).order_by("created_at")
    return render(request, "orders/order_detail.html",
                  {"order": order, "refunds": refunds, "chat_history": chat_history})
