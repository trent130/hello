import time
import uuid
from datetime import timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

import requests
from django.core.cache import cache
from django.core.exceptions import FieldDoesNotExist, ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.settings import api_settings
from rest_framework.test import APIClient

from listing.models import Property, PropertyOffer
from user.models import CustomUser

from .models import Payment, PaymentIntent, Transaction
from .serializers import TransactionSerializer
from .services import PaymentGatewayError


def callback_payload(result_code=0, amount=1000, receipt="ABC123", phone=254712345678):
    metadata = [
        {"Name": "Amount", "Value": amount},
        {"Name": "PhoneNumber", "Value": phone},
    ]
    if receipt is not None:
        metadata.insert(1, {"Name": "MpesaReceiptNumber", "Value": receipt})
    return {
        "Body": {
            "stkCallback": {
                "ResultCode": result_code,
                "ResultDesc": "The service request is processed successfully."
                if result_code == 0
                else "Request cancelled by user",
                "MerchantRequestID": "29115-123",
                "CheckoutRequestID": "ws_CO_123",
                "CallbackMetadata": {"Item": metadata},
            }
        }
    }


class PaymentApiTest(TestCase):
    def setUp(self):
        # Throttle history lives in the process-wide cache (B-35).
        cache.clear()
        self.client = APIClient()
        self.user = CustomUser.objects.create_user(
            username="payment-user",
            email="payment@example.com",
            password="password123",
        )
        self.property = Property.objects.create(
            title="Payment property",
            description="A property used to test payment visibility.",
            city="Nairobi",
            address="Kilimani",
            price=100000,
        )
        self.payment = Payment.objects.create(
            user=self.user,
            property_paid_for=self.property,
            price=100000,
            payment_mode="mpesa",
            description="Test payment",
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

    def test_payment_and_transaction_records_are_read_only_until_gateway_is_configured(self):
        self.client.force_authenticate(self.user)

        payment_response = self.client.post(
            "/payment/",
            {"price": 10, "payment_mode": "mpesa", "description": "Forged payment"},
            format="json",
        )
        transaction_response = self.client.post(
            "/payment/transactions/",
            {"amount": 10, "transaction_desc": "Forged transaction", "payment": 1},
            format="json",
        )

        self.assertEqual(payment_response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        self.assertEqual(transaction_response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_user_can_only_read_their_own_payment_records(self):
        self.client.force_authenticate(self.user)

        response = self.client.get("/payment/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)

    def test_transaction_serializer_cannot_attach_an_arbitrary_payment(self):
        serializer = TransactionSerializer(
            data={"amount": "10.00", "transaction_desc": "forged", "payment": self.payment.pk}
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertNotIn("payment", serializer.validated_data)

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

    def test_transaction_rows_and_date_paid_are_immutable(self):
        ledger_line = Transaction.objects.create(
            payment=self.payment,
            amount=Decimal("100.00"),
            transaction_desc="first",
            transaction_type="payment",
            status="paid",
        )
        date_paid = ledger_line.date_paid

        ledger_line.transaction_desc = "edited"
        ledger_line.date_paid = date_paid - timedelta(days=3)
        with self.assertRaises(ValidationError):
            ledger_line.save()
        ledger_line.refresh_from_db()

        self.assertEqual(ledger_line.date_paid, date_paid)
        self.assertEqual(ledger_line.transaction_desc, "first")

    def test_payment_rows_are_immutable(self):
        self.payment.price = Decimal("1.00")

        with self.assertRaises(ValidationError):
            self.payment.save()
        self.payment.refresh_from_db()

        self.assertEqual(self.payment.price, Decimal("100000.00"))

    def test_transaction_type_is_unique_per_payment(self):
        Transaction.objects.create(
            payment=self.payment,
            amount=Decimal("100.00"),
            transaction_desc="first",
            transaction_type="payment",
            status="paid",
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Transaction.objects.create(
                    payment=self.payment,
                    amount=Decimal("100.00"),
                    transaction_desc="duplicate",
                    transaction_type="payment",
                    status="paid",
                )

    def _callback_for(self, intent, receipt="ABC123"):
        payload = callback_payload(receipt=receipt)
        payload["Body"]["stkCallback"]["CheckoutRequestID"] = intent.checkout_request_id
        payload["Body"]["stkCallback"]["MerchantRequestID"] = intent.merchant_request_id
        return payload

    def _callback_with_ids(self, checkout, merchant, receipt="ABC123"):
        payload = callback_payload(receipt=receipt)
        payload["Body"]["stkCallback"]["CheckoutRequestID"] = checkout
        payload["Body"]["stkCallback"]["MerchantRequestID"] = merchant
        return payload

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

    def test_second_cancel_is_a_conflict(self):
        intent = self._intent(idempotency_key="intent-cancel-twice")
        self.client.force_authenticate(self.user)

        first = self.client.post(f"/payment/intents/{intent.pk}/cancel/")
        second = self.client.post(f"/payment/intents/{intent.pk}/cancel/")

        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertIn("cannot be revoked", first.data["detail"])
        self.assertEqual(second.status_code, status.HTTP_409_CONFLICT)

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

    def test_property_delete_is_blocked_and_payment_history_survives(self):
        transaction = Transaction.objects.create(
            payment=self.payment,
            amount=Decimal("100.00"),
            transaction_desc="ledger",
            transaction_type="payment",
            status="paid",
        )

        with self.assertRaises(ProtectedError):
            self.property.delete()

        self.assertTrue(Property.objects.filter(pk=self.property.pk).exists())
        self.assertTrue(Payment.objects.filter(pk=self.payment.pk).exists())
        self.assertTrue(Transaction.objects.filter(pk=transaction.pk).exists())

    def test_property_delete_api_returns_409_when_payment_history_exists(self):
        self.user.is_staff = True
        self.client.force_authenticate(self.user)

        response = self.client.delete(f"/api/v1/listings/{self.property.slug}/")

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(
            response.data["detail"],
            "This listing has payment or offer history and cannot be deleted.",
        )
        self.assertTrue(Property.objects.filter(pk=self.property.pk).exists())
        self.assertTrue(Payment.objects.filter(pk=self.payment.pk).exists())

    def test_property_without_history_can_still_be_deleted(self):
        other = Property.objects.create(
            title="Unrelated property",
            description="No history.",
            city="Nairobi",
            address="Westlands",
            price=5000,
        )
        self.user.is_staff = True
        self.client.force_authenticate(self.user)

        response = self.client.delete(f"/api/v1/listings/{other.slug}/")

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Property.objects.filter(pk=other.pk).exists())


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
