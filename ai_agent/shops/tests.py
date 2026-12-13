from django.contrib.auth.models import User
from django.test import TestCase

from orders.models import Order

from .models import Shop, ShopMembership


class ShopTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner_a = User.objects.create_user("owner_a", password="x")
        cls.owner_b = User.objects.create_user("owner_b", password="x")
        cls.shop_a = Shop.objects.create(name="Shop A", owner=cls.owner_a)
        cls.shop_b = Shop.objects.create(name="Shop B", owner=cls.owner_b)
        Order.objects.create(shop=cls.shop_a, product_name="AC", amount=100)
        Order.objects.create(shop=cls.shop_b, product_name="Fan", amount=50)

    def test_slug_is_generated(self):
        self.assertEqual(self.shop_a.slug, "shop-a")

    def test_owner_becomes_owner_member(self):
        membership = ShopMembership.objects.get(shop=self.shop_a, user=self.owner_a)
        self.assertEqual(membership.role, ShopMembership.Role.OWNER)

    def test_changing_owner_moves_owner_role(self):
        self.shop_a.owner = self.owner_b
        self.shop_a.save()
        roles = dict(self.shop_a.memberships.values_list("user__username", "role"))
        self.assertEqual(roles, {"owner_a": "agent", "owner_b": "owner"})

    def test_for_user_only_returns_own_shops(self):
        self.assertEqual(list(Shop.objects.for_user(self.owner_a)), [self.shop_a])

    def test_orders_are_scoped_per_shop(self):
        names = list(Order.objects.for_shop(self.shop_a).values_list("product_name", flat=True))
        self.assertEqual(names, ["AC"])


class DemoDataTests(TestCase):
    fixtures = ["demo_data"]

    def test_every_shop_owner_has_customer_orders(self):
        for shop in Shop.objects.all():
            with self.subTest(shop=shop.name):
                customer_orders = shop.orders.exclude(user=shop.owner).exclude(user__isnull=True)
                self.assertTrue(customer_orders.exists(), f"{shop.name} has no customer orders")

    def test_orders_use_products_from_their_own_shop(self):
        for order in Order.objects.exclude(product__isnull=True).select_related("product"):
            with self.subTest(order=order.pk):
                self.assertEqual(order.shop_id, order.product.shop_id)
