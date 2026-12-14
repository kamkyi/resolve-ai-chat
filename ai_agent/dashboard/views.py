from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Case, Count, IntegerField, Q, Sum, Value, When
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from knowledge.models import Document
from knowledge.services.indexing import index_document
from orders.models import Order, RefundPolicy, RefundRequest
from shops.models import Shop
from support import escalation as escalation_service
from support.models import Conversation, Escalation, SecurityEvent

from .forms import DocumentForm, RefundPolicyForm, ShopCreateForm, ShopEditForm, ShopSettingsForm
from .permissions import current_shop, shop_staff_required, superuser_required


@login_required
def home(request):
    """Send each kind of user to their own start page."""
    if request.user.is_superuser:
        return redirect("dashboard:platform_shops")
    if current_shop(request.user):
        return redirect("dashboard:overview")
    return redirect("order_list")


# ---------------------------------------------------------------- overview

@shop_staff_required
def overview(request):
    orders = Order.objects.for_shop(request.shop)
    stats = orders.aggregate(
        total=Count("id"),
        revenue=Sum("amount", filter=~Q(status="cancelled")),
        pending=Count("id", filter=Q(status="pending")),
        dispatched=Count("id", filter=Q(status="dispatched")),
    )
    pending_refunds = RefundRequest.objects.filter(order__shop=request.shop, status="pending")
    context = {
        "stats": stats,
        "pending_refund_count": pending_refunds.count(),
        "open_conversation_count": Conversation.objects.filter(order__shop=request.shop, status="open").count(),
        "document_count": Document.objects.for_shop(request.shop).filter(is_active=True).count(),
        "open_escalations": Escalation.objects.filter(shop=request.shop).exclude(status="resolved")
        .select_related("conversation__user").order_by("-created_at")[:5],
        "recent_orders": orders.select_related("user").order_by("-created_at")[:5],
        "pending_refunds": pending_refunds.select_related("order", "user").order_by("-created_at")[:5],
    }
    return render(request, "dashboard/overview.html", context)


# ---------------------------------------------------------------- orders

@shop_staff_required
def order_list(request):
    orders = Order.objects.for_shop(request.shop).select_related("user").order_by("-created_at")
    status = request.GET.get("status", "")
    query = request.GET.get("q", "").strip()
    if status:
        orders = orders.filter(status=status)
    if query:
        orders = orders.filter(
            Q(product_name__icontains=query) | Q(tracking_number__icontains=query) | Q(user__username__icontains=query)
        )
    context = {"orders": orders, "status": status, "query": query, "status_choices": Order.STATUS_CHOICES}
    return render(request, "dashboard/order_list.html", context)


@shop_staff_required
def order_detail(request, pk):
    order = get_object_or_404(Order.objects.for_shop(request.shop).select_related("user"), pk=pk)
    context = {
        "order": order,
        "refunds": order.refund_requests.order_by("created_at"),
        "conversations": order.conversations.prefetch_related("messages").order_by("-created_at"),
    }
    return render(request, "dashboard/order_detail.html", context)


# ---------------------------------------------------------------- refunds

@shop_staff_required
def refund_list(request):
    status = request.GET.get("status", "pending")
    refunds = RefundRequest.objects.filter(order__shop=request.shop).select_related("order", "user")
    if status:
        refunds = refunds.filter(status=status)
    context = {
        "refunds": refunds.order_by("-created_at"),
        "status": status,
        "status_choices": RefundRequest.STATUS_CHOICES,
    }
    return render(request, "dashboard/refund_list.html", context)


@require_POST
@shop_staff_required
def refund_decide(request, pk):
    refund = get_object_or_404(RefundRequest, pk=pk, order__shop=request.shop)
    decision = {"approve": "approved", "deny": "denied"}.get(request.POST.get("decision"))
    if decision is None or refund.status != "pending":
        messages.error(request, "This refund can't be changed.")
    else:
        refund.status = decision
        refund.decision_source = RefundRequest.DecisionSource.HUMAN
        refund.decided_by = request.user
        refund.decided_at = timezone.now()
        refund.save()
        messages.success(request, f"Refund for order #{refund.order_id} {decision}.")
    next_url = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect("dashboard:refund_list")


# ---------------------------------------------------------------- conversations

@shop_staff_required
def conversation_list(request):
    conversations = (
        Conversation.objects.filter(order__shop=request.shop)
        .select_related("user", "order")
        .annotate(message_count=Count("messages"))
        .order_by("-updated_at")
    )
    return render(request, "dashboard/conversation_list.html", {"conversations": conversations})


# ---------------------------------------------------------------- escalations

SEVERITY_ORDER = Case(
    *(When(severity=level, then=Value(rank)) for rank, level in enumerate(["critical", "high", "medium", "low"])),
    output_field=IntegerField(),
)


@shop_staff_required
def escalation_list(request):
    status = request.GET.get("status", "active")
    escalations = Escalation.objects.filter(shop=request.shop).select_related("conversation__user", "conversation__order")
    if status == "active":
        escalations = escalations.exclude(status=Escalation.Status.RESOLVED).order_by(SEVERITY_ORDER, "-created_at")
    else:
        escalations = escalations.filter(status=Escalation.Status.RESOLVED).order_by("-resolved_at")
    return render(request, "dashboard/escalation_list.html", {"escalations": escalations, "status": status})


def _shop_escalation(request, pk):
    return get_object_or_404(
        Escalation.objects.filter(shop=request.shop).select_related("conversation__user", "conversation__order"), pk=pk
    )


@shop_staff_required
def escalation_detail(request, pk):
    escalation = _shop_escalation(request, pk)
    conversation = escalation.conversation
    context = {
        "escalation": escalation,
        "conversation": conversation,
        "order": conversation.order,
        "chat_messages": conversation.messages.exclude(role="tool").order_by("created_at"),
        "history": conversation.escalations.exclude(pk=escalation.pk).order_by("-created_at"),
    }
    return render(request, "dashboard/escalation_detail.html", context)


@require_POST
@shop_staff_required
def escalation_acknowledge(request, pk):
    escalation_service.acknowledge(_shop_escalation(request, pk), request.user)
    return redirect("dashboard:escalation_detail", pk=pk)


@require_POST
@shop_staff_required
def escalation_reply(request, pk):
    """Staff message to the customer (fetch POST). Returns the saved message as JSON."""
    escalation = _shop_escalation(request, pk)
    text = request.POST.get("message", "").strip()
    if not text or len(text) > 2000:
        return JsonResponse({"error": "Message must be 1-2000 characters."}, status=400)
    message = escalation_service.staff_reply(escalation.conversation, request.user, text)
    return JsonResponse({"id": message.pk, "role": message.role, "content": message.content})


@require_POST
@shop_staff_required
def escalation_call(request, pk):
    outcome = request.POST.get("outcome", "").strip()
    if outcome:
        escalation_service.log_call(_shop_escalation(request, pk), request.user, outcome)
        messages.success(request, "Call outcome saved.")
    return redirect("dashboard:escalation_detail", pk=pk)


@require_POST
@shop_staff_required
def escalation_resolve(request, pk):
    escalation = _shop_escalation(request, pk)
    escalation_service.resolve(
        escalation, request.user, request.POST.get("notes", "").strip(),
        return_to_ai=request.POST.get("return_to_ai") == "on",
    )
    messages.success(request, f"Escalation #{escalation.pk} resolved.")
    return redirect("dashboard:escalation_list")


# ---------------------------------------------------------------- knowledge base

@shop_staff_required
def document_list(request):
    documents = Document.objects.for_shop(request.shop).annotate(chunk_count=Count("chunks"))
    return render(request, "dashboard/document_list.html", {"documents": documents})


def _save_document(request, form):
    document = form.save(commit=False)
    document.shop = request.shop
    document.uploaded_by = request.user
    if "file" in form.changed_data and document.file:
        document.content = ""  # re-extract from the new file
    document.status = Document.Status.PENDING
    document.save()
    index_document(document)
    if document.status == Document.Status.READY:
        messages.success(request, f"“{document.title}” is ready for the AI agents.")
    else:
        messages.error(request, f"“{document.title}” was saved but couldn't be indexed: {document.error}")
    return document


@shop_staff_required
def document_create(request):
    form = DocumentForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        _save_document(request, form)
        return redirect("dashboard:document_list")
    return render(request, "dashboard/document_form.html", {"form": form})


@shop_staff_required
def document_edit(request, pk):
    document = get_object_or_404(Document.objects.for_shop(request.shop), pk=pk)
    form = DocumentForm(request.POST or None, request.FILES or None, instance=document)
    if request.method == "POST" and form.is_valid():
        _save_document(request, form)
        return redirect("dashboard:document_list")
    return render(request, "dashboard/document_form.html", {"form": form, "document": document})


@require_POST
@shop_staff_required
def document_delete(request, pk):
    document = get_object_or_404(Document.objects.for_shop(request.shop), pk=pk)
    document.file.delete(save=False)
    document.delete()
    messages.success(request, f"“{document.title}” deleted.")
    return redirect("dashboard:document_list")


@require_POST
@shop_staff_required
def document_reindex(request, pk):
    document = get_object_or_404(Document.objects.for_shop(request.shop), pk=pk)
    index_document(document)
    if document.status == Document.Status.READY:
        messages.success(request, f"“{document.title}” re-indexed.")
    else:
        messages.error(request, f"Indexing failed: {document.error}")
    return redirect("dashboard:document_list")


# ---------------------------------------------------------------- shop settings

@shop_staff_required(owner_only=True)
def shop_settings(request):
    is_post = request.method == "POST"
    form = ShopSettingsForm(request.POST if is_post else None, instance=request.shop, prefix="shop")
    policy_form = RefundPolicyForm(request.POST if is_post else None, instance=RefundPolicy.for_shop(request.shop),
                                   prefix="policy")
    if is_post and form.is_valid() and policy_form.is_valid():
        form.save()
        policy_form.save()
        messages.success(request, "Shop settings saved.")
        return redirect("dashboard:shop_settings")
    members = request.shop.memberships.select_related("user").order_by("-role", "user__username")
    return render(request, "dashboard/shop_settings.html",
                  {"form": form, "policy_form": policy_form, "members": members})


@shop_staff_required
def security_events(request):
    events = SecurityEvent.objects.filter(shop=request.shop).select_related("conversation__user")
    kind = request.GET.get("kind", "")
    if kind:
        events = events.filter(kind=kind)
    counts = dict(SecurityEvent.objects.filter(shop=request.shop).values_list("kind").annotate(n=Count("id")))
    auto_approved = RefundRequest.objects.filter(order__shop=request.shop,
                                                 decision_source=RefundRequest.DecisionSource.POLICY_ENGINE).count()
    context = {"events": events[:200], "kind": kind, "kinds": SecurityEvent.Kind.choices,
               "counts": counts, "auto_approved": auto_approved}
    return render(request, "dashboard/security.html", context)


# ---------------------------------------------------------------- platform CMS (superuser)

@superuser_required
def platform_shops(request):
    shops = Shop.objects.select_related("owner").annotate(
        order_count=Count("orders", distinct=True), document_count=Count("documents", distinct=True)
    )
    return render(request, "dashboard/platform/shop_list.html", {"shops": shops})


@superuser_required
def platform_shop_create(request):
    form = ShopCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        shop = form.save()
        messages.success(request, f"Shop “{shop.name}” created. {shop.owner.username} can now sign in as its owner.")
        return redirect("dashboard:platform_shops")
    return render(request, "dashboard/platform/shop_form.html", {"form": form, "title": "New shop"})


@superuser_required
def platform_shop_edit(request, pk):
    shop = get_object_or_404(Shop, pk=pk)
    form = ShopEditForm(request.POST or None, instance=shop)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Shop “{shop.name}” saved.")
        return redirect("dashboard:platform_shops")
    return render(request, "dashboard/platform/shop_form.html", {"form": form, "title": f"Edit {shop.name}", "shop": shop})
