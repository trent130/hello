from datetime import timedelta
from unittest.mock import Mock, patch

import requests
from django.test import override_settings
from django.utils import timezone
from rest_framework import status

from listing.models import PropertyOffer
from user.models import CustomUser

from ..models import Payment, PaymentIntent
from ..services import PaymentGatewayError

from .base import PaymentApiTestCase


class PaymentIntentApiTest(PaymentApiTestCase):
    def test_payment_intent_requires_idempotency_key(self):
        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/payment/intents/",
            {"offer": self.offer.pk, "phone_number": "0712345678"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(PaymentIntent.objects.count(), 0)

    def test_idempotency_key_cannot_be_reused_for_another_payment(self):
        intent = PaymentIntent.objects.create(
            user=self.user,
            property_paid_for=self.property,
            offer=self.offer,
            amount=1000,
            phone_number="0712345678",
            idempotency_key="intent-reused",
            status="failed",
        )
        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/payment/intents/",
            {"offer": self.offer.pk, "phone_number": "0722222222"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="intent-reused",
        )

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        intent.refresh_from_db()
        self.assertEqual(intent.phone_number, "0712345678")

    def test_unconfigured_payment_provider_fails_closed_and_is_idempotent(self):
        self.client.force_authenticate(self.user)
        headers = {"HTTP_IDEMPOTENCY_KEY": "intent-001"}
        payload = {
            "offer": self.offer.pk,
            "phone_number": "0712345678",
        }

        response = self.client.post("/payment/intents/", payload, format="json", **headers)
        replay = self.client.post("/payment/intents/", payload, format="json", **headers)

        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(replay.status_code, status.HTTP_200_OK)
        self.assertEqual(PaymentIntent.objects.count(), 1)
        self.assertEqual(PaymentIntent.objects.get().status, "failed")
        self.assertEqual(Payment.objects.count(), 1)
        # Gateway configuration details must not be echoed to the payer (S-35).
        self.assertNotIn("MPESA", str(response.data["detail"]))

    def test_payment_intent_cannot_use_another_seeker_accepted_offer(self):
        other_user = CustomUser.objects.create_user(
            username="other-payment-user",
            email="other-payment@example.com",
            password="password123",
        )
        other_offer = PropertyOffer.objects.create(
            property=self.property,
            seeker=other_user,
            amount=1000,
            status="accepted",
        )
        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/payment/intents/",
            {"offer": other_offer.pk, "phone_number": "0712345678"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="intent-other-user",
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(PaymentIntent.objects.filter(idempotency_key="intent-other-user").exists())

    @override_settings(
        PAYMENT_PROVIDER="mpesa",
        MPESA_CALLBACK_BASE_URL="https://payments.example.com",
    )
    @patch.dict(
        "os.environ",
        {
            "MPESA_ENVIRONMENT": "sandbox",
            "MPESA_CONSUMER_KEY": "consumer-key",
            "MPESA_CONSUMER_SECRET": "consumer-secret",
            "MPESA_PASSKEY": "passkey",
            "MPESA_EXPRESS_SHORTCODE": "174379",
        },
    )
    @patch("payment.services.requests.Session")
    def test_configured_mpesa_provider_starts_processing_intent(self, session_class):
        session = session_class.return_value.__enter__.return_value
        token_response = Mock()
        token_response.json.return_value = {"access_token": "access-token"}
        push_response = Mock()
        push_response.json.return_value = {
            "ResponseCode": "0",
            "CheckoutRequestID": "ws_CO_123",
            "MerchantRequestID": "29115-123",
        }
        session.get.return_value = token_response
        session.post.return_value = push_response
        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/payment/intents/",
            {
                "offer": self.offer.pk,
                "phone_number": "0712345678",
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY="intent-002",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        intent = PaymentIntent.objects.get(idempotency_key="intent-002")
        self.assertEqual(intent.status, "processing")
        self.assertEqual(intent.checkout_request_id, "ws_CO_123")
        session.post.assert_called_once()

        replay_with_new_key = self.client.post(
            "/payment/intents/",
            {
                "offer": self.offer.pk,
                "phone_number": "0712345678",
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY="intent-002-new-key",
        )
        self.assertEqual(replay_with_new_key.status_code, status.HTTP_200_OK)
        session.post.assert_called_once()

    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch("payment.views.intents.get_payment_gateway")
    def test_expired_intent_is_released_before_a_new_attempt(self, gateway):
        gateway.return_value.start.return_value = {
            "status": "processing",
            "checkout_request_id": "ws_CO_NEW",
            "merchant_request_id": "MR_NEW",
        }
        expired = self._intent(
            callback_expires_at=timezone.now() - timedelta(seconds=1),
            idempotency_key="intent-expired-retry",
        )
        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/payment/intents/",
            {"offer": self.offer.pk, "phone_number": "0712345678"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="intent-retry-after-expiry",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertNotEqual(str(response.data["id"]), str(expired.pk))
        expired.refresh_from_db()
        self.assertEqual(expired.status, "failed")
        self.assertEqual(expired.failure_reason, "Payment attempt expired.")
        gateway.return_value.start.assert_called_once()

    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch.dict(
        "os.environ",
        {
            "MPESA_ENVIRONMENT": "sandbox",
            "MPESA_CONSUMER_KEY": "consumer-key",
            "MPESA_CONSUMER_SECRET": "consumer-secret",
            "MPESA_PASSKEY": "passkey",
            "MPESA_EXPRESS_SHORTCODE": "174379",
        },
    )
    @patch("payment.services.requests.Session")
    def test_uncertain_gateway_response_remains_reconcilable(self, session_class):
        session = session_class.return_value.__enter__.return_value
        session.get.side_effect = requests.Timeout("provider timeout")
        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/payment/intents/",
            {"offer": self.offer.pk, "phone_number": "0712345678"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="intent-uncertain",
        )
        replay = self.client.post(
            "/payment/intents/",
            {"offer": self.offer.pk, "phone_number": "0712345678"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="intent-uncertain",
        )

        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(replay.status_code, status.HTTP_200_OK)
        self.assertEqual(replay.data["id"], response.data["payment_intent"]["id"])
        intent = PaymentIntent.objects.get(idempotency_key="intent-uncertain")
        self.assertEqual(intent.status, "processing")
        # The replay must not hit the gateway again.
        self.assertEqual(session.get.call_count, 1)

    def test_idempotency_replay_with_non_object_body_is_a_400(self):
        self._intent(idempotency_key="intent-replay-body", status="failed")
        self.client.force_authenticate(self.user)

        for body in ("null", "[]"):
            with self.subTest(body=body):
                response = self.client.post(
                    "/payment/intents/",
                    body,
                    content_type="application/json",
                    HTTP_IDEMPOTENCY_KEY="intent-replay-body",
                )
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch("payment.views.intents.get_payment_gateway")
    def test_unexpected_gateway_exception_is_controlled_and_releases_offer(self, gateway):
        gateway.return_value.start.side_effect = RuntimeError("boom from gateway")
        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/payment/intents/",
            {"offer": self.offer.pk, "phone_number": "0712345678"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="intent-gateway-boom",
        )

        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        intent = PaymentIntent.objects.get(idempotency_key="intent-gateway-boom")
        self.assertEqual(intent.status, "failed")
        self.assertTrue(intent.failure_reason)

        gateway.return_value.start.side_effect = None
        gateway.return_value.start.return_value = {
            "status": "processing",
            "checkout_request_id": "ws_CO_RETRY",
            "merchant_request_id": "m_RETRY",
        }
        retry = self.client.post(
            "/payment/intents/",
            {"offer": self.offer.pk, "phone_number": "0712345678"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="intent-gateway-retry",
        )
        self.assertEqual(retry.status_code, status.HTTP_201_CREATED)

    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch("payment.views.intents.get_payment_gateway")
    def test_malformed_gateway_result_is_controlled_and_releases_offer(self, gateway):
        gateway.return_value.start.return_value = None
        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/payment/intents/",
            {"offer": self.offer.pk, "phone_number": "0712345678"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="intent-gateway-none",
        )

        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        intent = PaymentIntent.objects.get(idempotency_key="intent-gateway-none")
        self.assertEqual(intent.status, "failed")
        self.assertTrue(intent.failure_reason)
        self.assertEqual(intent.checkout_request_id, "")

    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch("payment.views.intents.get_payment_gateway")
    def test_uncertain_gateway_error_keeps_partial_provider_ids(self, gateway):
        gateway.return_value.start.side_effect = PaymentGatewayError(
            "timeout",
            uncertain=True,
            provider_data={
                "checkout_request_id": "ws_CO_PARTIAL",
                "merchant_request_id": "m_PARTIAL",
            },
        )
        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/payment/intents/",
            {"offer": self.offer.pk, "phone_number": "0712345678"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="intent-gateway-partial",
        )

        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        intent = PaymentIntent.objects.get(idempotency_key="intent-gateway-partial")
        self.assertEqual(intent.status, "processing")
        self.assertEqual(intent.checkout_request_id, "ws_CO_PARTIAL")
        self.assertEqual(intent.merchant_request_id, "m_PARTIAL")

    def test_new_key_for_same_offer_with_another_phone_is_a_conflict(self):
        self._intent(idempotency_key="intent-phone-a", phone_number="0712345678")
        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/payment/intents/",
            {"offer": self.offer.pk, "phone_number": "0799999999"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="intent-phone-b",
        )

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(PaymentIntent.objects.filter(offer=self.offer).count(), 1)

    @override_settings(PAYMENT_PROVIDER="mpesa")
    @patch("payment.views.intents.get_payment_gateway")
    def test_reads_do_not_consume_the_payment_write_throttle(self, gateway):
        gateway.return_value.start.return_value = {
            "status": "processing",
            "checkout_request_id": "ws_CO_THROTTLE",
            "merchant_request_id": "m_THROTTLE",
        }
        self.client.force_authenticate(self.user)

        for _ in range(5):
            self.assertEqual(self.client.get("/payment/intents/").status_code, status.HTTP_200_OK)

        response = self.client.post(
            "/payment/intents/",
            {"offer": self.offer.pk, "phone_number": "0712345678"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="intent-after-reads",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
