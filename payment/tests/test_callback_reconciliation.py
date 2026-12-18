import uuid
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone
from rest_framework import status


from ..models import Payment, Transaction

from .base import PaymentApiTestCase, callback_payload


class MpesaCallbackReconciliationTest(PaymentApiTestCase):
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
