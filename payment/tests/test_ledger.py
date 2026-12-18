from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from rest_framework import status

from listing.models import Property

from ..models import Payment, Transaction
from ..serializers import TransactionSerializer

from .base import PaymentApiTestCase


class PaymentLedgerApiTest(PaymentApiTestCase):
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
