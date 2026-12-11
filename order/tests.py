from decimal import Decimal
from unittest.mock import patch

from django.db import IntegrityError
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from listing.models import Property
from user.models import CustomUser

from .models import Cart, CartItem, Order, OrderItem


class CartItemTest(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            email="example@gmail.com",
            password="password",
            username="username",
        )
        self.property = Property.objects.create(
            title="test name",
            description="test description",
            city="Nairobi",
            address="test address",
            price=100000,
        )
        self.cart = Cart.objects.create(user=self.user)
        self.cart_item = CartItem.objects.create(
            property=self.property,
            quantity=3,
            cart=self.cart,
        )

    def test_cart_item_creation(self):
        self.assertEqual(self.cart_item.quantity, 3)
        self.assertEqual(self.cart_item.property.title, "test name")

    def test_cart_total(self):
        self.assertEqual(self.cart.total(), 300000)


class OrderItemTest(TestCase):
    def test_order_item_creation(self):
        user = CustomUser.objects.create_user(
            email="buyer@gmail.com",
            password="password",
            username="buyer",
        )
        property_instance = Property.objects.create(
            title="test name",
            description="test description",
            city="Nairobi",
            address="test address",
            price=100000,
        )
        order = Order.objects.create(user=user)
        item = OrderItem.objects.create(order=order, property=property_instance, quantity=1)

        self.assertEqual(item.property, property_instance)
        self.assertEqual(item.order, order)


class OrderApiTestMixin:
    def setUp(self):
        self.client = APIClient()
        self.user = CustomUser.objects.create_user(
            username="order-user",
            email="order@example.com",
            password="password123",
        )
        self.client.force_authenticate(self.user)
        self.property_one = Property.objects.create(
            title="First property",
            description="First.",
            city="Nairobi",
            address="Kilimani",
            price=Decimal("1000.50"),
        )
        self.property_two = Property.objects.create(
            title="Second property",
            description="Second.",
            city="Nairobi",
            address="Westlands",
            price=Decimal("2000.00"),
        )


class CartApiTest(OrderApiTestMixin, TestCase):
    def test_cart_rejects_zero_quantity(self):
        response = self.client.post(
            "/order/cart/add/",
            {"property": self.property_one.pk, "quantity": 0},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(CartItem.objects.exists())

    def test_adding_the_same_property_merges_lines(self):
        first = self.client.post(
            "/order/cart/add/",
            {"property": self.property_one.pk, "quantity": 2},
            format="json",
        )
        second = self.client.post(
            "/order/cart/add/",
            {"property": self.property_one.pk, "quantity": 3},
            format="json",
        )

        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        self.assertEqual(CartItem.objects.count(), 1)
        self.assertEqual(CartItem.objects.get().quantity, 5)

    def test_cart_update_by_slug(self):
        self.client.post(
            "/order/cart/add/",
            {"property": self.property_one.pk, "quantity": 1},
            format="json",
        )
        item = CartItem.objects.get()

        response = self.client.patch(
            f"/order/cart/update/{item.slug}/",
            {"quantity": 4},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        item.refresh_from_db()
        self.assertEqual(item.quantity, 4)

    def test_cart_price_is_serialized_as_decimal(self):
        self.client.post(
            "/order/cart/add/",
            {"property": self.property_one.pk, "quantity": 1},
            format="json",
        )

        response = self.client.get("/order/cart/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["items"][0]["property_price"], "1000.50")


class CheckoutApiTest(OrderApiTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.cart = Cart.objects.create(user=self.user)
        CartItem.objects.create(cart=self.cart, property=self.property_one, quantity=1)
        CartItem.objects.create(cart=self.cart, property=self.property_two, quantity=2)

    def test_checkout_creates_one_order_item_per_line_with_unique_slugs(self):
        response = self.client.post("/order/checkout")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        order = Order.objects.get(user=self.user)
        items = list(order.order_items.all())
        self.assertEqual(len(items), 2)
        slugs = [item.slug for item in items]
        self.assertTrue(all(slugs))
        self.assertEqual(len(set(slugs)), 2)
        self.assertFalse(CartItem.objects.filter(cart=self.cart).exists())

    def test_checkout_keeps_previous_orders(self):
        self.client.post("/order/checkout")
        first_order = Order.objects.get(user=self.user)
        first_items = first_order.order_items.count()
        CartItem.objects.create(cart=self.cart, property=self.property_one, quantity=1)

        response = self.client.post("/order/checkout")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Order.objects.filter(user=self.user).count(), 2)
        self.assertEqual(
            Order.objects.get(pk=first_order.pk).order_items.count(),
            first_items,
        )

    @patch("order.views.OrderItem.objects.create", side_effect=IntegrityError("boom"))
    def test_checkout_is_atomic_and_keeps_the_cart_on_failure(self, create):
        with self.assertRaises(IntegrityError):
            self.client.post("/order/checkout")

        self.assertEqual(Order.objects.filter(user=self.user).count(), 0)
        self.assertEqual(CartItem.objects.filter(cart=self.cart).count(), 2)

    def test_checkout_with_an_empty_cart_is_rejected(self):
        CartItem.objects.filter(cart=self.cart).delete()

        response = self.client.post("/order/checkout")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Order.objects.filter(user=self.user).count(), 0)


class OrderEndpointApiTest(OrderApiTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.order = Order.objects.create(user=self.user)
        self.item = OrderItem.objects.create(
            order=self.order,
            property=self.property_one,
            quantity=2,
        )

    def test_order_detail_by_slug(self):
        response = self.client.get(f"/order/order/{self.order.slug}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["slug"], self.order.slug)

    def test_order_item_list(self):
        response = self.client.get(f"/order/order/{self.order.slug}/items/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)

    def test_order_item_detail_by_id(self):
        response = self.client.get(f"/order/order/{self.order.slug}/items/{self.item.pk}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["slug"], self.item.slug)

    def test_cancel_order_by_slug(self):
        response = self.client.delete(f"/order/order/cancel/{self.order.slug}/")

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Order.objects.filter(pk=self.order.pk).exists())

    def test_cancel_order_requires_ownership(self):
        other = CustomUser.objects.create_user(
            username="other-order-user",
            email="other-order@example.com",
            password="password123",
        )
        self.client.force_authenticate(other)

        response = self.client.delete(f"/order/order/cancel/{self.order.slug}/")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
