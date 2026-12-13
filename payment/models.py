import uuid

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from listing.models import generate_unique_slug


class PaymentIntent(models.Model):
    STATUS_CHOICES = (
        ("pending", "Pending"),
        ("processing", "Processing"),
        ("succeeded", "Succeeded"),
        ("failed", "Failed"),
        ("cancelled", "Cancelled"),
    )

    PAYMENT_MODES = (("mpesa", "Mpesa"),)

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        "user.CustomUser",
        on_delete=models.CASCADE,
        related_name="payment_intents",
    )
    property_paid_for = models.ForeignKey(
        "listing.Property",
        on_delete=models.PROTECT,
        related_name="payment_intents",
    )
    offer = models.ForeignKey(
        "listing.PropertyOffer",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payment_intents",
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, default="KES")
    payment_mode = models.CharField(max_length=30, choices=PAYMENT_MODES, default="mpesa")
    phone_number = models.CharField(max_length=32)
    idempotency_key = models.CharField(max_length=128)
    callback_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    callback_expires_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    merchant_request_id = models.CharField(max_length=100, blank=True)
    checkout_request_id = models.CharField(max_length=100, blank=True)
    provider_reference = models.CharField(max_length=100, blank=True)
    failure_reason = models.CharField(max_length=255, blank=True)
    # A genuine late success that must not become a Payment (another attempt
    # owns the offer, the intent was cancelled, or the receipt was reused).
    # Ops reviews it and refunds or records it by hand.
    requires_review = models.BooleanField(default=False)
    callback_payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "idempotency_key"],
                name="unique_payment_intent_idempotency",
            ),
            models.UniqueConstraint(
                fields=["offer"],
                condition=Q(status__in=("pending", "processing", "succeeded")),
                name="one_active_payment_intent_per_offer",
            ),
            models.UniqueConstraint(
                fields=["provider_reference"],
                condition=~Q(provider_reference=""),
                name="unique_payment_provider_reference",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "status"]),
            models.Index(fields=["checkout_request_id"]),
        ]


class Payment(models.Model):
    PaymentModes = (
        ("bank", "Bank"),
        ("mpesa", "Mpesa"),
        ("paypal", "Paypal"),
        ("stripe", "stripe"),
    )

    user = models.ForeignKey(
        "user.CustomUser", on_delete=models.CASCADE, related_name="user_payments"
    )
    price = models.DecimalField(decimal_places=2, max_digits=12)
    payment_mode = models.CharField(max_length=30, choices=PaymentModes, default="mpesa")
    description = models.CharField(max_length=255)
    added_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    slug = models.SlugField(unique=True, blank=True)
    property_paid_for = models.ForeignKey(
        "listing.Property",
        on_delete=models.PROTECT,
        related_name="property_payments",
    )
    payment_intent = models.OneToOneField(
        PaymentIntent,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payment",
    )

    def __str__(self):
        return f"{self.payment_mode} by {self.user.username}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Payment ledger records are immutable once written.")
        if not self.slug:
            self.slug = generate_unique_slug()
        super().save(*args, **kwargs)


class Transaction(models.Model):
    Status_Types = (
        ("paid", "paid"),
        ("refunded", "refunded"),
        ("failed", "failed"),
        ("unsettled", "unsettled"),
    )

    TRANSACTION_TYPE_CHOICES = [
        ("payment", "Payment"),
        ("refund", "Refund"),
        ("authorization", "Authorization"),
        ("chargeback", "Chargeback"),
        ("adjustment", "Adjustment"),
        ("payout", "Payout"),
    ]

    amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    date_paid = models.DateTimeField(auto_now_add=True)
    transaction_desc = models.CharField(max_length=200)
    slug = models.SlugField(unique=True, blank=True)
    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name="transactions")
    status = models.CharField(max_length=50, choices=Status_Types, default="unsettled")
    transaction_type = models.CharField(
        max_length=200, choices=TRANSACTION_TYPE_CHOICES, default=""
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["payment", "transaction_type"],
                name="unique_transaction_payment_type",
            ),
        ]

    def __str__(self):
        return f"transaction for {self.payment.user.username}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Transaction ledger records are immutable once written.")
        if not self.slug:
            self.slug = generate_unique_slug()
        super().save(*args, **kwargs)
