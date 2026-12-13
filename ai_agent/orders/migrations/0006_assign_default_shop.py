"""Move existing products and orders into a default shop before shop becomes required."""

from django.db import migrations

DEFAULT_SHOP = {"name": "CoolBreeze", "slug": "coolbreeze"}


def assign_default_shop(apps, schema_editor):
    Product = apps.get_model("orders", "Product")
    Order = apps.get_model("orders", "Order")
    if not (Product.objects.filter(shop__isnull=True).exists() or Order.objects.filter(shop__isnull=True).exists()):
        return  # fresh database: nothing to move

    User = apps.get_model("auth", "User")
    owner = User.objects.filter(is_superuser=True).order_by("pk").first() or User.objects.order_by("pk").first()
    if owner is None:
        raise RuntimeError("Existing orders need a shop owner, but there are no users. Create a superuser first.")

    Shop = apps.get_model("shops", "Shop")
    ShopMembership = apps.get_model("shops", "ShopMembership")
    shop, _ = Shop.objects.get_or_create(slug=DEFAULT_SHOP["slug"], defaults={"name": DEFAULT_SHOP["name"], "owner": owner})
    ShopMembership.objects.get_or_create(shop=shop, user=shop.owner, defaults={"role": "owner"})

    Product.objects.filter(shop__isnull=True).update(shop=shop)
    Order.objects.filter(shop__isnull=True).update(shop=shop)


class Migration(migrations.Migration):
    dependencies = [
        ("orders", "0005_order_shop_product_shop"),
        ("shops", "0001_initial"),
    ]

    operations = [migrations.RunPython(assign_default_shop, migrations.RunPython.noop)]
