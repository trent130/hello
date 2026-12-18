from unittest.mock import patch

from django.core.management import call_command
from django.test import override_settings
from rest_framework import status

from listing.models import PropertyOffer

from ..models import Payment
from ..services import PaymentGatewayError

from .base import PaymentApiTestCase, callback_payload


class MpesaCallbackRecoveryTest(PaymentApiTestCase):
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
