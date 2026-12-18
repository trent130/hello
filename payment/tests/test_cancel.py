from unittest.mock import patch

from rest_framework import status

from user.models import CustomUser


from .base import PaymentApiTestCase


class PaymentCancelApiTest(PaymentApiTestCase):
    def test_owner_can_cancel_an_intent_and_retry(self):
        intent = self._intent(idempotency_key="intent-cancel-me")
        self.client.force_authenticate(self.user)

        response = self.client.post(f"/payment/intents/{intent.pk}/cancel/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        intent.refresh_from_db()
        self.assertEqual(intent.status, "cancelled")
        self.assertEqual(intent.failure_reason, "Cancelled by the customer.")
        # The active-intent constraint is released.
        with patch("payment.views.intents.get_payment_gateway") as gateway:
            gateway.return_value.start.return_value = {
                "status": "processing",
                "checkout_request_id": "ws_CO_NEXT",
                "merchant_request_id": "MR_NEXT",
            }
            retry = self.client.post(
                "/payment/intents/",
                {"offer": self.offer.pk, "phone_number": "0712345678"},
                format="json",
                HTTP_IDEMPOTENCY_KEY="intent-after-cancel",
            )
        self.assertEqual(retry.status_code, status.HTTP_201_CREATED)

    def test_successful_intent_cannot_be_cancelled(self):
        intent = self._intent(idempotency_key="intent-cancel-succeeded", status="succeeded")
        self.client.force_authenticate(self.user)

        response = self.client.post(f"/payment/intents/{intent.pk}/cancel/")

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        intent.refresh_from_db()
        self.assertEqual(intent.status, "succeeded")

    def test_cancel_requires_ownership(self):
        other_user = CustomUser.objects.create_user(
            username="cancel-other",
            email="cancel-other@example.com",
            password="password123",
        )
        intent = self._intent(idempotency_key="intent-cancel-other")
        self.client.force_authenticate(other_user)

        response = self.client.post(f"/payment/intents/{intent.pk}/cancel/")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        intent.refresh_from_db()
        self.assertEqual(intent.status, "processing")

    def test_second_cancel_is_a_conflict(self):
        intent = self._intent(idempotency_key="intent-cancel-twice")
        self.client.force_authenticate(self.user)

        first = self.client.post(f"/payment/intents/{intent.pk}/cancel/")
        second = self.client.post(f"/payment/intents/{intent.pk}/cancel/")

        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertIn("cannot be revoked", first.data["detail"])
        self.assertEqual(second.status_code, status.HTTP_409_CONFLICT)
