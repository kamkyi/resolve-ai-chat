from django.contrib.auth.models import User
from django.db import models
from django.utils.text import slugify

from orders.models import TimeStampAbstract


class ShopQuerySet(models.QuerySet):
    def for_user(self, user):
        """Shops the user owns or works at."""
        if not user.is_authenticated:
            return self.none()
        return self.filter(memberships__user=user, is_active=True).distinct()


class Shop(TimeStampAbstract):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=110, unique=True)
    owner = models.ForeignKey(User, on_delete=models.PROTECT, related_name="owned_shops")
    support_email = models.EmailField(blank=True)
    support_phone = models.CharField(max_length=30, blank=True)
    is_active = models.BooleanField(default=True)

    objects = ShopQuerySet.as_manager()

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)
        # Exactly one owner membership: the current owner. A previous owner stays on as an agent.
        self.memberships.filter(role=ShopMembership.Role.OWNER).exclude(user=self.owner).update(
            role=ShopMembership.Role.AGENT
        )
        ShopMembership.objects.update_or_create(
            shop=self, user=self.owner, defaults={"role": ShopMembership.Role.OWNER}
        )


class ShopMembership(TimeStampAbstract):
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        AGENT = "agent", "Support agent"

    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="shop_memberships")
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.AGENT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["shop", "user"], name="unique_shop_member")]

    def __str__(self):
        return f"{self.user} @ {self.shop} ({self.role})"
