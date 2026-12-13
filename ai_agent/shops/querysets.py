from django.db import models


class ShopScopedQuerySet(models.QuerySet):
    """Base queryset for any model that belongs to a shop.

    Lives apart from models.py so other apps can import it without a circular import.
    """

    def for_shop(self, shop):
        return self.filter(shop=shop)
