from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from listing.models import PropertyOffer
from .models import PaymentIntent, Transaction, Payment


class PaymentIntentSerializer(serializers.ModelSerializer):
    offer = serializers.PrimaryKeyRelatedField(
        queryset=PropertyOffer.objects.filter(status="accepted"),
        write_only=True,
    )
    property_slug = serializers.CharField(source="property_paid_for.slug", read_only=True)
    offer_id = serializers.IntegerField(source="offer.id", read_only=True)

    class Meta:
        model = PaymentIntent
        fields = [
            "id",
            "offer",
            "offer_id",
            "property_slug",
            "amount",
            "currency",
            "payment_mode",
            "phone_number",
            "status",
            "merchant_request_id",
            "checkout_request_id",
            "provider_reference",
            "failure_reason",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "offer_id",
            "property_slug",
            "amount",
            "currency",
            "payment_mode",
            "status",
            "merchant_request_id",
            "checkout_request_id",
            "provider_reference",
            "failure_reason",
            "created_at",
            "updated_at",
        ]
        # DRF 3.18+ auto-generates a UniqueTogetherValidator for the partial
        # `one_active_payment_intent_per_offer` constraint, which would reject a
        # replay with a new Idempotency-Key with 400 before the view can return the
        # existing active intent (200). The view enforces that workflow and the
        # database constraint still guards concurrent inserts (IntegrityError is
        # handled in PaymentIntentView.create), so skip the serializer-level check.
        validators = []

    def validate_phone_number(self, value):
        normalized = "".join(value.split())
        if normalized.startswith("+"):
            normalized = normalized[1:]
        if not normalized.isdigit() or not 9 <= len(normalized) <= 15:
            raise serializers.ValidationError("Enter a valid mobile phone number.")
        return value


class PaymentSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ["id", "price", "payment_mode", "description", "added_at"]


class TransactionSerializer(serializers.ModelSerializer):
    payment_details = serializers.SerializerMethodField()

    class Meta:
        model = Transaction
        fields = [
            "id",
            "amount",
            "date_paid",
            "transaction_desc",
            "status",
            "transaction_type",
            "payment",
            "payment_details",
        ]
        # `payment` is read-only: a transaction may never be attached to an
        # arbitrary (other user's) Payment through this serializer (S-17).
        read_only_fields = ["id", "date_paid", "payment", "payment_details"]

    @extend_schema_field(PaymentSummarySerializer)
    def get_payment_details(self, obj):
        return PaymentSummarySerializer(obj.payment).data


class PaymentSerializer(serializers.ModelSerializer):
    transactions = TransactionSerializer(many=True, read_only=True)
    user = serializers.StringRelatedField()

    class Meta:
        model = Payment
        fields = [
            "id",
            "price",
            "user",
            "payment_mode",
            "description",
            "added_at",
            "updated_at",
            "transactions",
        ]
        read_only_fields = ["id", "user", "added_at", "updated_at", "transactions"]
