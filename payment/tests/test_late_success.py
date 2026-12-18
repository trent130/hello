from datetime import timedelta
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone
from rest_framework import status


from ..models import Payment, PaymentIntent

from .base import PaymentApiTestCase


class LateSuccessPaymentApiTest(PaymentApiTestCase):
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
