from support.models import Escalation


def staff(request):
    """Open escalation count for the sidebar badge on every dashboard page."""
    shop = getattr(request, "shop", None)
    if shop is None:
        return {}
    return {"open_escalation_count": Escalation.objects.filter(shop=shop).exclude(status="resolved").count()}
