import time
import uuid
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.core.cache import cache
from django.core.exceptions import FieldDoesNotExist
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.settings import api_settings
from rest_framework.test import APIClient

from listing.models import Property, PropertyOffer
from user.models import CustomUser

from ..models import Payment, PaymentIntent, Transaction

from .base import callback_payload


class MpesaCallbackThrottleTest(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = CustomUser.objects.create_user(
            username="throttle-user",
            email="throttle@example.com",
            password="password123",
        )
        self.property = Property.objects.create(
            title="Throttle property",
            description="Throttle test.",
            city="Nairobi",
            address="Kilimani",
            price=1000,
        )
        self.intent = PaymentIntent.objects.create(
            user=self.user,
            property_paid_for=self.property,
            amount=1000,
            phone_number="0712345678",
            idempotency_key="intent-throttle",
            status="processing",
            checkout_request_id="ws_CO_123",
            merchant_request_id="29115-123",
        )

    def test_invalid_callback_tokens_are_throttled_with_an_mpesa_body(self):
        rate = api_settings.DEFAULT_THROTTLE_RATES.get("payment_callback_invalid", "10/minute")
        allowed = int(rate.split("/")[0])
        payload = callback_payload(result_code=1032, receipt=None)

        for _ in range(allowed):
            response = self.client.post(
                f"/payment/callback/mpesa/{uuid.uuid4()}/",
                payload,
                format="json",
            )
            self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        response = self.client.post(
            f"/payment/callback/mpesa/{uuid.uuid4()}/",
            payload,
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(response.json()["ResultCode"], 1)
        self.assertIn("ResultDesc", response.json())

    def test_valid_callbacks_are_keyed_by_intent_not_by_ip(self):
        invalid_rate = api_settings.DEFAULT_THROTTLE_RATES.get(
            "payment_callback_invalid", "10/minute"
        )
        allowed = int(invalid_rate.split("/")[0])
        cache.set(
            "mpesa-callback-invalid:127.0.0.1",
            [time.time()] * allowed,
            timeout=60,
        )

        response = self.client.post(
            f"/payment/callback/mpesa/{self.intent.callback_token}/",
            callback_payload(result_code=1032, receipt=None),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.intent.refresh_from_db()
        self.assertEqual(self.intent.status, "failed")

    def test_a_single_intent_cannot_flood_callbacks(self):
        rate = api_settings.DEFAULT_THROTTLE_RATES.get("payment_callback", "300/minute")
        allowed = int(rate.split("/")[0])
        cache.set(
            f"mpesa-callback:{self.intent.callback_token}",
            [time.time()] * allowed,
            timeout=60,
        )

        response = self.client.post(
            f"/payment/callback/mpesa/{self.intent.callback_token}/",
            callback_payload(result_code=1032, receipt=None),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(response.json()["ResultCode"], 1)


class ReconcilePaymentIntentsCommandTest(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username="reconcile-user",
            email="reconcile@example.com",
            password="password123",
        )
        self.property = Property.objects.create(
            title="Reconcile property",
            description="Reconcile test.",
            city="Nairobi",
            address="Kilimani",
            price=1000,
        )
        self.offer = PropertyOffer.objects.create(
            property=self.property,
            seeker=self.user,
            amount=1000,
            status="accepted",
        )

    def _intent(self, **overrides):
        values = {
            "user": self.user,
            "property_paid_for": self.property,
            "offer": self.offer,
            "amount": Decimal("1000.00"),
            "phone_number": "0712345678",
            "idempotency_key": f"intent-{uuid.uuid4().hex[:12]}",
            "status": "processing",
            "checkout_request_id": "ws_CO_123",
            "merchant_request_id": "29115-123",
        }
        values.update(overrides)
        return PaymentIntent.objects.create(**values)

    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch("payment.management.commands.reconcile_payment_intents.get_payment_gateway")
    def test_command_expires_stale_intents_and_records_confirmed_payments(self, gateway):
        gateway.return_value.confirm.return_value = True
        stale = self._intent(callback_expires_at=timezone.now() - timedelta(minutes=5))
        processing = self._intent(
            offer=PropertyOffer.objects.create(
                property=self.property,
                seeker=self.user,
                amount=1000,
                status="accepted",
            ),
        )

        call_command("reconcile_payment_intents")

        stale.refresh_from_db()
        processing.refresh_from_db()
        self.assertEqual(stale.status, "failed")
        self.assertEqual(stale.failure_reason, "Payment attempt expired.")
        self.assertEqual(processing.status, "succeeded")
        self.assertEqual(Payment.objects.filter(payment_intent=processing).count(), 1)
        self.assertEqual(Transaction.objects.filter(payment__payment_intent=processing).count(), 1)

    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch("payment.management.commands.reconcile_payment_intents.get_payment_gateway")
    def test_command_is_idempotent(self, gateway):
        gateway.return_value.confirm.return_value = True
        intent = self._intent()

        call_command("reconcile_payment_intents")
        call_command("reconcile_payment_intents")

        self.assertEqual(Payment.objects.filter(payment_intent=intent).count(), 1)
        self.assertEqual(Transaction.objects.filter(payment__payment_intent=intent).count(), 1)

    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch("payment.management.commands.reconcile_payment_intents.get_payment_gateway")
    def test_command_records_a_callback_that_arrived_while_provider_was_disabled(self, gateway):
        gateway.return_value.confirm.return_value = True
        intent = self._intent(
            callback_payload={
                "ResultCode": "0",
                "CallbackMetadata": {"MpesaReceiptNumber": "ABC123"},
            },
            failure_reason="Payment provider disabled; callback recorded for reconciliation.",
        )

        call_command("reconcile_payment_intents")

        intent.refresh_from_db()
        self.assertEqual(intent.status, "succeeded")
        self.assertEqual(intent.provider_reference, "ABC123")

    @override_settings(PAYMENT_PROVIDER="disabled")
    def test_command_skips_provider_calls_when_payments_are_disabled(self):
        intent = self._intent()

        call_command("reconcile_payment_intents")

        intent.refresh_from_db()
        self.assertEqual(intent.status, "processing")

    def test_command_rejects_a_negative_limit(self):
        with self.assertRaises(CommandError):
            call_command("reconcile_payment_intents", "--limit", "-1")


class CommerceRetirementTest(TestCase):
    """The cart/order stack is retired: only intents and the ledger remain."""

    def test_legacy_order_and_cart_routes_return_gone_with_sunset_header(self):
        client = APIClient()
        for path in ("/order/order", "/order/cart/", "/order/checkout", "/order/"):
            with self.subTest(path=path):
                response = client.get(path)
                self.assertEqual(response.status_code, status.HTTP_410_GONE)
                self.assertEqual(response["Sunset"], "Sat, 12 Jun 2027 00:00:00 GMT")
                self.assertIn("retired", response.json()["detail"])

    def test_order_routes_reject_writes_with_gone(self):
        response = APIClient().post("/order/order", {}, format="json")

        self.assertEqual(response.status_code, status.HTTP_410_GONE)
        self.assertEqual(response["Sunset"], "Sat, 12 Jun 2027 00:00:00 GMT")

    def test_payment_models_no_longer_reference_order(self):
        for model in (Payment, PaymentIntent):
            with self.subTest(model=model.__name__):
                with self.assertRaises(FieldDoesNotExist):
                    model._meta.get_field("order")
