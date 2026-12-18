import uuid
from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from listing.models import Property, PropertyOffer
from user.models import CustomUser

from ..models import Payment, PaymentIntent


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


class PaymentApiTestCase(TestCase):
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
