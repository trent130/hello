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
from ..services import PaymentGatewayError

from .base import PaymentApiTestCase, callback_payload


class PaymentApiTest(PaymentApiTestCase):
    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch("payment.views.callback.get_payment_gateway")
    def test_late_success_callback_after_expiry_is_reconciled(self, gateway):
        gateway.return_value.confirm.return_value = True
        intent = self._intent(
            callback_expires_at=timezone.now() - timedelta(seconds=1),
            idempotency_key="intent-late-success",
        )

        response = self.client.post(
            f"/payment/callback/mpesa/{intent.callback_token}/",
            callback_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        intent.refresh_from_db()
        self.assertEqual(intent.status, "succeeded")
        self.assertEqual(intent.provider_reference, "ABC123")
        self.assertEqual(Payment.objects.filter(payment_intent=intent).count(), 1)
        self.assertEqual(Transaction.objects.filter(payment__payment_intent=intent).count(), 1)
        gateway.return_value.confirm.assert_called_once()

    @override_settings(PAYMENT_PROVIDER="mpesa")
    def test_expired_failure_callback_marks_the_intent_failed(self):
        intent = self._intent(
            callback_expires_at=timezone.now() - timedelta(seconds=1),
            idempotency_key="intent-expired-failure",
        )

        response = self.client.post(
            f"/payment/callback/mpesa/{intent.callback_token}/",
            callback_payload(result_code=1032, receipt=None),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        intent.refresh_from_db()
        self.assertEqual(intent.status, "failed")
        self.assertFalse(Payment.objects.filter(payment_intent=intent).exists())

    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch("payment.services.MpesaPaymentGateway.confirm", return_value=True)
    def test_mpesa_success_callback_reconciles_once(self, confirm):
        intent = self._intent(idempotency_key="intent-003")
        payload = callback_payload()

        response = self.client.post(
            f"/payment/callback/mpesa/{intent.callback_token}/",
            payload,
            format="json",
        )
        replay = self.client.post(
            f"/payment/callback/mpesa/{intent.callback_token}/",
            payload,
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(replay.status_code, status.HTTP_200_OK)
        intent.refresh_from_db()
        self.assertEqual(intent.status, "succeeded")
        self.assertEqual(intent.provider_reference, "ABC123")
        self.assertEqual(Payment.objects.filter(payment_intent=intent).count(), 1)
        self.assertEqual(Transaction.objects.filter(payment__payment_intent=intent).count(), 1)
        self.assertEqual(confirm.call_count, 1)

    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch("payment.services.MpesaPaymentGateway.confirm", return_value=True)
    def test_mpesa_callback_records_decimal_amount_without_truncation(self, confirm):
        intent = self._intent(amount=Decimal("1000.50"), idempotency_key="intent-decimal")

        response = self.client.post(
            f"/payment/callback/mpesa/{intent.callback_token}/",
            callback_payload(amount=1000.50),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        transaction = Transaction.objects.get(payment__payment_intent=intent)
        self.assertEqual(transaction.amount, Decimal("1000.50"))
        self.assertEqual(Payment.objects.get(payment_intent=intent).price, Decimal("1000.50"))

    @override_settings(PAYMENT_PROVIDER="disabled")
    def test_success_callback_while_provider_disabled_is_kept_for_reconciliation(self):
        intent = self._intent(idempotency_key="intent-disabled-callback")

        response = self.client.post(
            f"/payment/callback/mpesa/{intent.callback_token}/",
            callback_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        intent.refresh_from_db()
        self.assertEqual(intent.status, "processing")
        self.assertIn("reconciliation", intent.failure_reason)
        self.assertEqual(intent.callback_payload["ResultCode"], "0")

    def test_mpesa_callback_rejects_mismatched_provider_identifiers(self):
        intent = self._intent(idempotency_key="intent-005")
        payload = callback_payload()
        payload["Body"]["stkCallback"]["CheckoutRequestID"] = "unexpected"
        response = self.client.post(
            f"/payment/callback/mpesa/{intent.callback_token}/",
            payload,
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        intent.refresh_from_db()
        self.assertEqual(intent.status, "processing")
        self.assertFalse(Payment.objects.filter(payment_intent=intent).exists())

    def test_mpesa_callback_rejects_unknown_token(self):
        response = self.client.post(
            f"/payment/callback/mpesa/{uuid.uuid4()}/",
            callback_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response.json()["ResultCode"], 1)

    def test_mpesa_callback_requires_receipt_and_matching_amount(self):
        intent = self._intent(idempotency_key="intent-006")
        response = self.client.post(
            f"/payment/callback/mpesa/{intent.callback_token}/",
            callback_payload(amount=1, receipt=None),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        intent.refresh_from_db()
        self.assertEqual(intent.status, "processing")

    def test_mpesa_callback_rejects_malformed_payload(self):
        intent = self._intent(
            idempotency_key="intent-004", checkout_request_id="", merchant_request_id=""
        )

        response = self.client.post(
            f"/payment/callback/mpesa/{intent.callback_token}/",
            {"unexpected": "payload"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        intent.refresh_from_db()
        self.assertEqual(intent.status, "processing")

    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch("payment.services.MpesaPaymentGateway.confirm", return_value=True)
    def test_late_success_after_cancel_is_reviewed_not_recorded(self, confirm):
        intent = self._intent(idempotency_key="intent-cancel-late")
        self.client.force_authenticate(self.user)
        self.client.post(f"/payment/intents/{intent.pk}/cancel/")

        response = self.client.post(
            f"/payment/callback/mpesa/{intent.callback_token}/",
            self._callback_for(intent, receipt="LATE0"),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        intent.refresh_from_db()
        self.assertEqual(intent.status, "cancelled")
        self.assertTrue(intent.requires_review)
        self.assertIn("cancellation", intent.failure_reason)
        self.assertFalse(Payment.objects.filter(payment_intent=intent).exists())

    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch("payment.services.MpesaPaymentGateway.confirm", return_value=True)
    @patch("payment.views.intents.get_payment_gateway")
    def test_late_success_after_cancel_and_retry_never_double_pays(self, gateway, confirm):
        gateway.return_value.start.return_value = {
            "status": "processing",
            "checkout_request_id": "ws_CO_B",
            "merchant_request_id": "m_B",
        }
        first = self._intent(
            idempotency_key="intent-a",
            checkout_request_id="ws_CO_A",
            merchant_request_id="m_A",
        )
        self.client.force_authenticate(self.user)
        self.client.post(f"/payment/intents/{first.pk}/cancel/")
        second_response = self.client.post(
            "/payment/intents/",
            {"offer": self.offer.pk, "phone_number": "0712345678"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="intent-b",
        )
        self.assertEqual(second_response.status_code, status.HTTP_201_CREATED)
        second = PaymentIntent.objects.get(pk=second_response.data["id"])

        late = self.client.post(
            f"/payment/callback/mpesa/{first.callback_token}/",
            self._callback_for(first, receipt="LATE1"),
            format="json",
        )
        paid = self.client.post(
            f"/payment/callback/mpesa/{second.callback_token}/",
            self._callback_for(second, receipt="PAID1"),
            format="json",
        )

        self.assertEqual(late.status_code, status.HTTP_200_OK)
        self.assertEqual(paid.status_code, status.HTTP_200_OK)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.status, "cancelled")
        self.assertTrue(first.requires_review)
        self.assertFalse(Payment.objects.filter(payment_intent=first).exists())
        self.assertEqual(second.status, "succeeded")
        self.assertEqual(Payment.objects.filter(payment_intent__offer=self.offer).count(), 1)

    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch("payment.services.MpesaPaymentGateway.confirm", return_value=True)
    @patch("payment.views.intents.get_payment_gateway")
    def test_late_success_after_retry_already_succeeded_is_reviewed(self, gateway, confirm):
        gateway.return_value.start.return_value = {
            "status": "processing",
            "checkout_request_id": "ws_CO_B",
            "merchant_request_id": "m_B",
        }
        first = self._intent(
            idempotency_key="intent-a2",
            checkout_request_id="ws_CO_A2",
            merchant_request_id="m_A2",
        )
        self.client.force_authenticate(self.user)
        self.client.post(f"/payment/intents/{first.pk}/cancel/")
        second_response = self.client.post(
            "/payment/intents/",
            {"offer": self.offer.pk, "phone_number": "0712345678"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="intent-b2",
        )
        second = PaymentIntent.objects.get(pk=second_response.data["id"])

        paid = self.client.post(
            f"/payment/callback/mpesa/{second.callback_token}/",
            self._callback_for(second, receipt="PAID2"),
            format="json",
        )
        late = self.client.post(
            f"/payment/callback/mpesa/{first.callback_token}/",
            self._callback_for(first, receipt="LATE2"),
            format="json",
        )

        self.assertEqual(paid.status_code, status.HTTP_200_OK)
        self.assertEqual(late.status_code, status.HTTP_200_OK)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(second.status, "succeeded")
        self.assertEqual(first.status, "cancelled")
        self.assertTrue(first.requires_review)
        self.assertIn("review", first.failure_reason)
        self.assertFalse(Payment.objects.filter(payment_intent=first).exists())
        self.assertEqual(Payment.objects.filter(payment_intent__offer=self.offer).count(), 1)

    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch("payment.services.MpesaPaymentGateway.confirm", return_value=True)
    @patch("payment.views.intents.get_payment_gateway")
    def test_late_success_after_expiry_and_retry_is_reviewed(self, gateway, confirm):
        gateway.return_value.start.return_value = {
            "status": "processing",
            "checkout_request_id": "ws_CO_B3",
            "merchant_request_id": "m_B3",
        }
        expired = self._intent(
            idempotency_key="intent-expired-a",
            checkout_request_id="ws_CO_A3",
            merchant_request_id="m_A3",
            callback_expires_at=timezone.now() - timedelta(seconds=1),
        )
        self.client.force_authenticate(self.user)
        second_response = self.client.post(
            "/payment/intents/",
            {"offer": self.offer.pk, "phone_number": "0712345678"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="intent-b3",
        )
        self.assertEqual(second_response.status_code, status.HTTP_201_CREATED)
        expired.refresh_from_db()
        self.assertEqual(expired.status, "failed")
        second = PaymentIntent.objects.get(pk=second_response.data["id"])

        late = self.client.post(
            f"/payment/callback/mpesa/{expired.callback_token}/",
            self._callback_for(expired, receipt="LATE3"),
            format="json",
        )

        self.assertEqual(late.status_code, status.HTTP_200_OK)
        expired.refresh_from_db()
        self.assertTrue(expired.requires_review)
        self.assertIn("another attempt", expired.failure_reason)
        self.assertFalse(Payment.objects.filter(payment_intent=expired).exists())
        self.assertEqual(Payment.objects.filter(payment_intent__offer=self.offer).count(), 0)

        paid = self.client.post(
            f"/payment/callback/mpesa/{second.callback_token}/",
            self._callback_for(second, receipt="PAID3"),
            format="json",
        )
        self.assertEqual(paid.status_code, status.HTTP_200_OK)
        self.assertEqual(Payment.objects.filter(payment_intent__offer=self.offer).count(), 1)

    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch("payment.services.MpesaPaymentGateway.confirm", return_value=True)
    def test_shared_mpesa_receipt_is_reviewed_not_a_second_payment(self, confirm):
        other_offer = PropertyOffer.objects.create(
            property=self.property,
            seeker=self.user,
            amount=1000,
            status="accepted",
        )
        first = self._intent(idempotency_key="intent-receipt-1")
        second = self._intent(
            offer=other_offer,
            idempotency_key="intent-receipt-2",
            checkout_request_id="ws_CO_456",
            merchant_request_id="29115-456",
        )

        first_response = self.client.post(
            f"/payment/callback/mpesa/{first.callback_token}/",
            self._callback_for(first, receipt="SHARED123"),
            format="json",
        )
        second_response = self.client.post(
            f"/payment/callback/mpesa/{second.callback_token}/",
            self._callback_for(second, receipt="SHARED123"),
            format="json",
        )

        self.assertEqual(first_response.status_code, status.HTTP_200_OK)
        self.assertEqual(second_response.status_code, status.HTTP_200_OK)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.status, "succeeded")
        self.assertEqual(second.requires_review, True)
        self.assertEqual(second.provider_reference, "")
        self.assertIn("receipt", second.failure_reason)
        self.assertEqual(Payment.objects.filter(payment_intent__in=[first, second]).count(), 1)

    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch("payment.services.MpesaPaymentGateway.confirm", return_value=True)
    def test_uncertain_start_intent_is_completed_by_callback(self, confirm):
        intent = self._intent(
            checkout_request_id="",
            merchant_request_id="",
            idempotency_key="intent-no-ids",
        )

        response = self.client.post(
            f"/payment/callback/mpesa/{intent.callback_token}/",
            callback_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        intent.refresh_from_db()
        self.assertEqual(intent.status, "succeeded")
        self.assertEqual(intent.checkout_request_id, "ws_CO_123")
        self.assertEqual(intent.merchant_request_id, "29115-123")
        self.assertEqual(Payment.objects.filter(payment_intent=intent).count(), 1)

    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch("payment.services.MpesaPaymentGateway.confirm")
    def test_rejected_callback_ids_do_not_poison_an_intent_without_ids(self, confirm):
        confirm.side_effect = [False, True]
        intent = self._intent(
            checkout_request_id="",
            merchant_request_id="",
            idempotency_key="intent-no-ids-bogus",
        )

        bogus = self.client.post(
            f"/payment/callback/mpesa/{intent.callback_token}/",
            self._callback_with_ids("ws_CO_BOGUS", "m_BOGUS"),
            format="json",
        )

        self.assertEqual(bogus.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        intent.refresh_from_db()
        self.assertEqual(intent.checkout_request_id, "")
        self.assertEqual(intent.merchant_request_id, "")
        self.assertFalse(Payment.objects.filter(payment_intent=intent).exists())

        genuine = self.client.post(
            f"/payment/callback/mpesa/{intent.callback_token}/",
            self._callback_with_ids("ws_CO_REAL", "m_REAL", receipt="GENUINE1"),
            format="json",
        )

        self.assertEqual(genuine.status_code, status.HTTP_200_OK)
        intent.refresh_from_db()
        self.assertEqual(intent.status, "succeeded")
        self.assertEqual(intent.checkout_request_id, "ws_CO_REAL")
        self.assertEqual(intent.merchant_request_id, "m_REAL")
        self.assertEqual(intent.provider_reference, "GENUINE1")
        self.assertEqual(Payment.objects.filter(payment_intent=intent).count(), 1)

    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch("payment.services.MpesaPaymentGateway.confirm")
    def test_uncertain_confirmation_ids_do_not_poison_an_intent_without_ids(self, confirm):
        confirm.side_effect = [
            PaymentGatewayError("confirmation timeout", uncertain=True),
            True,
        ]
        intent = self._intent(
            checkout_request_id="",
            merchant_request_id="",
            idempotency_key="intent-no-ids-uncertain",
        )

        uncertain = self.client.post(
            f"/payment/callback/mpesa/{intent.callback_token}/",
            self._callback_with_ids("ws_CO_BOGUS", "m_BOGUS"),
            format="json",
        )

        self.assertEqual(uncertain.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        intent.refresh_from_db()
        self.assertEqual(intent.checkout_request_id, "")
        self.assertEqual(intent.merchant_request_id, "")
        self.assertFalse(Payment.objects.filter(payment_intent=intent).exists())

        genuine = self.client.post(
            f"/payment/callback/mpesa/{intent.callback_token}/",
            self._callback_with_ids("ws_CO_REAL", "m_REAL", receipt="GENUINE2"),
            format="json",
        )

        self.assertEqual(genuine.status_code, status.HTTP_200_OK)
        intent.refresh_from_db()
        self.assertEqual(intent.status, "succeeded")
        self.assertEqual(intent.checkout_request_id, "ws_CO_REAL")
        self.assertEqual(Payment.objects.filter(payment_intent=intent).count(), 1)

    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch("payment.services.MpesaPaymentGateway.confirm", return_value=False)
    def test_uncertain_start_intent_is_recoverable_by_reconcile(self, confirm):
        intent = self._intent(
            checkout_request_id="",
            merchant_request_id="",
            idempotency_key="intent-no-ids-reconcile",
        )

        response = self.client.post(
            f"/payment/callback/mpesa/{intent.callback_token}/",
            callback_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        intent.refresh_from_db()
        self.assertEqual(intent.status, "processing")
        # Unconfirmed callback IDs stay in the payload, never on the intent.
        self.assertEqual(intent.checkout_request_id, "")
        self.assertEqual(intent.callback_payload["CheckoutRequestID"], "ws_CO_123")
        self.assertFalse(Payment.objects.filter(payment_intent=intent).exists())

        with patch(
            "payment.management.commands.reconcile_payment_intents.get_payment_gateway"
        ) as reconcile_gateway:
            reconcile_gateway.return_value.confirm.return_value = True
            call_command("reconcile_payment_intents")

        intent.refresh_from_db()
        self.assertEqual(intent.status, "succeeded")
        self.assertEqual(Payment.objects.filter(payment_intent=intent).count(), 1)

    def test_non_uuid_callback_token_returns_mpesa_json(self):
        response = self.client.post(
            "/payment/callback/mpesa/not-a-uuid/",
            callback_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response.json()["ResultCode"], 1)
        self.assertIn("ResultDesc", response.json())

    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch("payment.services.MpesaPaymentGateway.confirm", return_value=True)
    def test_succeeded_intent_ignores_malformed_provider_retry(self, confirm):
        intent = self._intent(idempotency_key="intent-final-retry")
        url = f"/payment/callback/mpesa/{intent.callback_token}/"

        first = self.client.post(url, callback_payload(), format="json")
        retry = self.client.post(url, [1, 2], format="json")

        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(retry.status_code, status.HTTP_200_OK)
        self.assertEqual(confirm.call_count, 1)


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
