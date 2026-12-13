from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from shops.models import ShopMembership


def current_membership(user):
    """The membership a staff user works under. One shop per user for now."""
    if not user.is_authenticated:
        return None
    return (
        ShopMembership.objects.filter(user=user, shop__is_active=True)
        .select_related("shop")
        .order_by("-role", "shop_id")  # "owner" > "agent", so an owner membership wins
        .first()
    )


def current_shop(user):
    membership = current_membership(user)
    return membership.shop if membership else None


def shop_staff_required(view=None, *, owner_only=False):
    """Allow only shop members. Sets request.shop and request.membership; the shop never comes from the URL."""

    def decorator(func):
        @login_required
        @wraps(func)
        def wrapper(request, *args, **kwargs):
            membership = current_membership(request.user)
            if membership is None:
                raise PermissionDenied("You are not a member of any shop.")
            if owner_only and membership.role != ShopMembership.Role.OWNER:
                raise PermissionDenied("Only the shop owner can do this.")
            request.shop, request.membership = membership.shop, membership
            return func(request, *args, **kwargs)

        return wrapper

    return decorator(view) if view else decorator


def superuser_required(view):
    """Platform CMS pages: signed-in superusers only (others get 403, not a login loop)."""

    @login_required
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied("Platform administrators only.")
        request.shop = current_shop(request.user)
        return view(request, *args, **kwargs)

    return wrapper
