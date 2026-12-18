import time
import uuid

from django.core.cache import cache
from django.test import TestCase
from rest_framework import status
from rest_framework.settings import api_settings
from rest_framework.test import APIClient

from listing.models import Property
from user.models import CustomUser

from ..models import PaymentIntent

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
