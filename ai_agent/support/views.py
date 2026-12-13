import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST

from agents.runner import run_agent
from orders.models import Order

from .models import Conversation

MAX_MESSAGE_LENGTH = 2000


def get_conversation(user, order):
    """The customer's open conversation for this order, created on first use."""
    convo = Conversation.objects.filter(user=user, order=order, status="open").order_by("-created_at").first()
    return convo or Conversation.objects.create(user=user, order=order)


def _sse(event):
    return f"data: {json.dumps(event)}\n\n"


@login_required
@require_POST
def chat(request):
    """POST {"order_id": int, "message": str} -> Server-Sent Events stream of agent events."""
    try:
        body = json.loads(request.body)
        order_id = int(body["order_id"])
        text = str(body["message"]).strip()
    except (ValueError, KeyError, TypeError):
        return JsonResponse({"error": "Send JSON with order_id and message."}, status=400)
    if not text or len(text) > MAX_MESSAGE_LENGTH:
        return JsonResponse({"error": f"Message must be 1-{MAX_MESSAGE_LENGTH} characters."}, status=400)

    order = get_object_or_404(Order, pk=order_id, user=request.user)
    conversation = get_conversation(request.user, order)

    response = StreamingHttpResponse(
        (_sse(event) for event in run_agent(conversation, text)),
        content_type="text/event-stream",
    )
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"  # stop nginx buffering the stream
    return response
