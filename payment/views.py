import logging
import uuid
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core.exceptions import RequestDataTooBig
from django.db import IntegrityError, transaction
from django.http import JsonResponse, RawPostDataException
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import generics, permissions, status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.decorators import throttle_classes
from rest_framework.response import Response
from django.utils import timezone

from .models import Payment, PaymentIntent, Transaction
from .serializers import PaymentIntentSerializer, PaymentSerializer, TransactionSerializer
from .services import PaymentGatewayError, get_payment_gateway, record_successful_payment
from .throttles import MpesaCallbackThrottle


logger = logging.getLogger(__name__)


def _phone_digits(value):
    return "".join(character for character in str(value or "") if character.isdigit())


def _phones_match(expected, actual):
    expected_digits = _phone_digits(expected)
    actual_digits = _phone_digits(actual)
    if not expected_digits or not actual_digits:
        return False
    if expected_digits == actual_digits:
        return True
    return (
        len(expected_digits) >= 9
        and len(actual_digits) >= 9
        and expected_digits[-9:] == actual_digits[-9:]
    )


def _metadata(callback):
    metadata_payload = callback.get("CallbackMetadata")
    if not isinstance(metadata_payload, dict):
        return {}
    items = metadata_payload.get("Item")
    if not isinstance(items, list):
        return {}
    return {
        item.get("Name"): item.get("Value")
        for item in items
        if isinstance(item, dict) and item.get("Name")
    }


def _expire_stale_intents(queryset, now=None):
    """Release the one-active-intent-per-offer constraint for expired attempts.

    A late successful callback is still processed by ``mpesa_callback`` (the URL
    token, provider identifiers and ``confirm()`` authenticate it), so expiring
    here never drops a genuine payment.
    """
    now = now or timezone.now()
    return queryset.filter(
        status__in=("pending", "processing"),
        callback_expires_at__lte=now,
    ).update(status="failed", failure_reason="Payment attempt expired.", updated_at=now)


def _sanitized_callback_payload(callback, metadata):
    allowed_metadata = {
        name: str(metadata[name])[:100]
        for name in ("Amount", "MpesaReceiptNumber", "TransactionDate")
        if name in metadata and metadata[name] is not None
    }
    return {
        "ResultCode": str(callback.get("ResultCode", ""))[:32],
        "ResultDesc": str(callback.get("ResultDesc", ""))[:255],
        "MerchantRequestID": str(callback.get("MerchantRequestID", ""))[:100],
        "CheckoutRequestID": str(callback.get("CheckoutRequestID", ""))[:100],
        "CallbackMetadata": allowed_metadata,
    }


def _valid_callback_for_intent(intent, callback, metadata, require_payment_metadata=False):
    checkout_request_id = str(callback.get("CheckoutRequestID", "") or "")
    merchant_request_id = str(callback.get("MerchantRequestID", "") or "")
    if intent.checkout_request_id:
        if checkout_request_id != intent.checkout_request_id:
            return False
    elif not checkout_request_id:
        # Nothing can tie this callback to the push.
        return False
    if intent.merchant_request_id and merchant_request_id != intent.merchant_request_id:
        return False

    if not require_payment_metadata:
        return True

    receipt = str(metadata.get("MpesaReceiptNumber", "") or "").strip()
    if not receipt:
        return False

    try:
        callback_amount = Decimal(str(metadata.get("Amount")))
    except (InvalidOperation, TypeError, ValueError):
        return False
    if callback_amount != intent.amount:
        return False

    return _phones_match(intent.phone_number, metadata.get("PhoneNumber"))


def _store_callback_provider_ids(intent, callback):
    """Fill provider request IDs from an authenticated callback.

    An intent created from an uncertain gateway start has no IDs; the
    callback token plus the provider payload prove which push completed, so
    the IDs are adopted here and persisted by the caller. Returns the field
    names that changed.
    """
    fields = []
    checkout_request_id = str(callback.get("CheckoutRequestID", "") or "")[:100]
    merchant_request_id = str(callback.get("MerchantRequestID", "") or "")[:100]
    if checkout_request_id and not intent.checkout_request_id:
        intent.checkout_request_id = checkout_request_id
        fields.append("checkout_request_id")
    if merchant_request_id and not intent.merchant_request_id:
        intent.merchant_request_id = merchant_request_id
        fields.append("merchant_request_id")
    return fields


class PaymentIntentView(generics.ListCreateAPIView):
    serializer_class = PaymentIntentSerializer
    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = "payment"

    def get_throttles(self):
        # Reads must not consume the write budget used to start a payment
        # (EA-06); the scoped throttle only applies to unsafe methods.
        if self.request.method in permissions.SAFE_METHODS:
            return []
        return super().get_throttles()

    def get_queryset(self):
        return PaymentIntent.objects.filter(user=self.request.user).select_related(
            "property_paid_for"
        )

    def _active_intent_response(self, active_intent, request):
        requested_phone = (
            request.data.get("phone_number") if isinstance(request.data, dict) else None
        )
        if requested_phone and not _phones_match(active_intent.phone_number, requested_phone):
            return Response(
                {
                    "detail": (
                        "An active payment attempt for this offer uses a different "
                        "phone number. Cancel it before retrying."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )
        return Response(self.get_serializer(active_intent).data, status=status.HTTP_200_OK)

    def create(self, request, *args, **kwargs):
        idempotency_key = request.headers.get("Idempotency-Key", "").strip()
        if not idempotency_key:
            return Response(
                {"detail": "Idempotency-Key is required for payment requests."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if len(idempotency_key) > 128:
            return Response(
                {"detail": "Idempotency-Key must be 128 characters or fewer."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        existing = self.get_queryset().filter(idempotency_key=idempotency_key).first()
        if existing:
            if not isinstance(request.data, dict):
                return Response(
                    {"detail": "Invalid request body."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            requested_offer = request.data.get("offer")
            requested_phone = request.data.get("phone_number")
            if str(existing.offer_id) != str(requested_offer) or not _phones_match(
                existing.phone_number, requested_phone
            ):
                return Response(
                    {"detail": "Idempotency-Key was already used for a different payment request."},
                    status=status.HTTP_409_CONFLICT,
                )
            return Response(self.get_serializer(existing).data, status=status.HTTP_200_OK)

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        offer = serializer.validated_data["offer"]
        if offer.seeker_id != request.user.id:
            return Response(
                {"detail": "You can only pay for your own accepted offer."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if offer.amount != offer.amount.to_integral_value():
            return Response(
                {"detail": "M-Pesa payments must be whole KES amounts."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # A timed-out attempt must not lock the offer out of retries forever.
        _expire_stale_intents(self.get_queryset())
        active_intent = (
            self.get_queryset()
            .filter(
                offer=offer,
                status__in=("pending", "processing", "succeeded"),
            )
            .first()
        )
        if active_intent:
            return self._active_intent_response(active_intent, request)
        try:
            intent = serializer.save(
                user=request.user,
                idempotency_key=idempotency_key,
                property_paid_for=offer.property,
                amount=offer.amount,
                currency=offer.currency,
                payment_mode="mpesa",
                callback_expires_at=timezone.now()
                + timedelta(seconds=settings.MPESA_CALLBACK_TTL_SECONDS),
            )
        except IntegrityError:
            intent = self.get_queryset().filter(idempotency_key=idempotency_key).first()
            if intent:
                return Response(self.get_serializer(intent).data, status=status.HTTP_200_OK)
            active_intent = (
                self.get_queryset()
                .filter(
                    offer=offer,
                    status__in=("pending", "processing", "succeeded"),
                )
                .first()
            )
            if active_intent:
                return self._active_intent_response(active_intent, request)
            raise

        try:
            provider_result = get_payment_gateway().start(intent)
        except PaymentGatewayError as exc:
            # Keep the configuration detail in the logs, never in the payer's
            # response or on the stored intent (S-35).
            logger.warning("Payment gateway start failed for intent %s: %s", intent.pk, exc)
            update_fields = ["status", "failure_reason", "updated_at"]
            # Persist any provider IDs read before the failure so a later
            # callback can still be matched (EP-60).
            for field in ("checkout_request_id", "merchant_request_id"):
                value = str(exc.provider_data.get(field, "") or "")[:100]
                if value and not getattr(intent, field):
                    setattr(intent, field, value)
                    update_fields.append(field)
            intent.status = "processing" if exc.uncertain else "failed"
            intent.failure_reason = (
                "The payment request is being processed and will be confirmed shortly."
                if exc.uncertain
                else "The payment provider is unavailable."
            )
            intent.save(update_fields=update_fields)
            detail = (
                "The payment request is being processed; we will confirm it shortly."
                if exc.uncertain
                else "Payments are temporarily unavailable. Please try again later."
            )
            return Response(
                {"detail": detail, "payment_intent": self.get_serializer(intent).data},
                status=status.HTTP_202_ACCEPTED
                if exc.uncertain
                else status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except Exception:  # noqa: BLE001 - a gateway bug must never become a 500
            # We cannot know whether Safaricom accepted the push, so the intent
            # fails closed and the offer is released; a genuine late callback is
            # still recovered by mpesa_callback.
            logger.exception("Unexpected payment gateway error for intent %s", intent.pk)
            intent.status = "failed"
            intent.failure_reason = "The payment provider returned an unexpected response."
            intent.save(update_fields=["status", "failure_reason", "updated_at"])
            return Response(
                {
                    "detail": "Payments are temporarily unavailable. Please try again later.",
                    "payment_intent": self.get_serializer(intent).data,
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        if not isinstance(provider_result, dict) or not provider_result.get("checkout_request_id"):
            logger.warning("Payment gateway returned a malformed result for intent %s", intent.pk)
            intent.status = "failed"
            intent.failure_reason = "The payment provider returned an unexpected response."
            intent.save(update_fields=["status", "failure_reason", "updated_at"])
            return Response(
                {
                    "detail": "Payments are temporarily unavailable. Please try again later.",
                    "payment_intent": self.get_serializer(intent).data,
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        provider_status = provider_result.get("status")
        intent.status = (
            provider_status if provider_status in ("pending", "processing") else "processing"
        )
        intent.checkout_request_id = str(provider_result.get("checkout_request_id", ""))[:100]
        intent.merchant_request_id = str(provider_result.get("merchant_request_id", "") or "")[:100]
        intent.save(
            update_fields=[
                "status",
                "checkout_request_id",
                "merchant_request_id",
                "updated_at",
            ]
        )
        return Response(self.get_serializer(intent).data, status=status.HTTP_201_CREATED)


class PaymentIntentCancelView(generics.GenericAPIView):
    """Let the owner cancel an unresolved intent and release the offer.

    M-Pesa has no cancel API for an STK push, so this only closes the local
    attempt. A genuine late callback is still processed by ``mpesa_callback``
    and is flagged for review instead of being recorded as a second payment.
    """

    serializer_class = PaymentIntentSerializer
    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = "payment"

    def post(self, request, pk):
        with transaction.atomic():
            intent = get_object_or_404(
                PaymentIntent.objects.select_for_update(),
                pk=pk,
                user=request.user,
            )
            if (
                intent.status == "succeeded"
                or Payment.objects.filter(payment_intent=intent).exists()
            ):
                return Response(
                    {"detail": "A successful payment cannot be cancelled."},
                    status=status.HTTP_409_CONFLICT,
                )
            if intent.status == "cancelled":
                return Response(
                    {"detail": "This payment attempt was already cancelled."},
                    status=status.HTTP_409_CONFLICT,
                )
            if intent.status in ("pending", "processing"):
                intent.status = "cancelled"
                intent.failure_reason = "Cancelled by the customer."
                intent.save(update_fields=["status", "failure_reason", "updated_at"])
        data = dict(self.get_serializer(intent).data)
        data["detail"] = (
            "The M-Pesa request cannot be revoked. If the customer completes it, "
            "a late success may still arrive and will be reviewed for a refund."
        )
        return Response(data)


class PaymentView(generics.ListAPIView):
    serializer_class = PaymentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return (
            Payment.objects.filter(user=self.request.user)
            .select_related("user", "property_paid_for")
            .prefetch_related("transactions")
            .order_by("-added_at")
        )


class TransactionView(generics.ListAPIView):
    serializer_class = TransactionSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return (
            Transaction.objects.filter(payment__user=self.request.user)
            .select_related("payment", "payment__user", "payment__property_paid_for")
            .order_by("-date_paid")
        )


# Provider callback: authenticated by the opaque URL token and the provider's
# signed payload, not by a user session, so it is not part of the public schema.
@extend_schema(exclude=True)
@api_view(["POST"])
@authentication_classes([])
@permission_classes([permissions.AllowAny])
@throttle_classes([MpesaCallbackThrottle])
def mpesa_callback(request, token):
    try:
        token_uuid = uuid.UUID(str(token))
    except (ValueError, AttributeError, TypeError):
        return JsonResponse({"ResultCode": 1, "ResultDesc": "Unknown payment intent"}, status=404)

    intent = PaymentIntent.objects.filter(callback_token=token_uuid).first()
    if intent is not None and intent.status == "succeeded":
        # The intent is final: answer a provider retry without parsing the body.
        return JsonResponse({"ResultCode": 0, "ResultDesc": "Accepted"})

    content_length = request.META.get("CONTENT_LENGTH")
    try:
        if content_length and int(content_length) > settings.MPESA_CALLBACK_MAX_BYTES:
            return JsonResponse(
                {"ResultCode": 1, "ResultDesc": "Callback payload too large"}, status=413
            )
    except (TypeError, ValueError):
        return JsonResponse({"ResultCode": 1, "ResultDesc": "Invalid callback payload"}, status=400)

    try:
        raw_body = request.body
    except (RawPostDataException, RequestDataTooBig) as exc:
        logger.warning("Could not read M-Pesa callback body: %s", exc)
        return JsonResponse({"ResultCode": 1, "ResultDesc": "Invalid callback payload"}, status=400)
    if len(raw_body) > settings.MPESA_CALLBACK_MAX_BYTES:
        return JsonResponse(
            {"ResultCode": 1, "ResultDesc": "Callback payload too large"}, status=413
        )

    payload = request.data
    if not isinstance(payload, dict):
        return JsonResponse({"ResultCode": 1, "ResultDesc": "Invalid callback payload"}, status=400)
    body = payload.get("Body", {})
    callback = body.get("stkCallback", {}) if isinstance(body, dict) else {}
    if not isinstance(callback, dict) or "ResultCode" not in callback:
        return JsonResponse({"ResultCode": 1, "ResultDesc": "Invalid callback payload"}, status=400)

    if intent is None:
        return JsonResponse({"ResultCode": 1, "ResultDesc": "Unknown payment intent"}, status=404)

    result_code = str(callback.get("ResultCode"))
    metadata = _metadata(callback)
    if not _valid_callback_for_intent(
        intent, callback, metadata, require_payment_metadata=result_code == "0"
    ):
        logger.warning("Rejected M-Pesa callback for payment intent %s", intent.pk)
        return JsonResponse(
            {"ResultCode": 1, "ResultDesc": "Callback did not match payment intent"}, status=400
        )
    # An intent from an uncertain start has no IDs; adopt the provider's so
    # confirm() and the reconcile command can work on it (EP-60).
    _store_callback_provider_ids(intent, callback)

    callback_payload = _sanitized_callback_payload(callback, metadata)

    if result_code != "0":
        with transaction.atomic():
            locked = PaymentIntent.objects.select_for_update().get(pk=intent.pk)
            provider_id_fields = _store_callback_provider_ids(locked, callback)
            already_successful = str((locked.callback_payload or {}).get("ResultCode")) == "0"
            if locked.status in {"pending", "processing"} and not already_successful:
                locked.status = "failed"
                locked.failure_reason = str(callback.get("ResultDesc", "Payment failed"))[:255]
                locked.callback_payload = callback_payload
                locked.save(
                    update_fields=[
                        "status",
                        "failure_reason",
                        "callback_payload",
                        *provider_id_fields,
                        "updated_at",
                    ]
                )
        return JsonResponse({"ResultCode": 0, "ResultDesc": "Accepted"})

    if settings.PAYMENT_PROVIDER != "mpesa":
        # Keep the intent retryable: a successful callback proves the customer
        # may have paid, so it must not be discarded. The reconcile command
        # resolves it once the provider is enabled again.
        logger.error("Received a successful M-Pesa callback while payments are disabled")
        with transaction.atomic():
            locked = PaymentIntent.objects.select_for_update().get(pk=intent.pk)
            provider_id_fields = _store_callback_provider_ids(locked, callback)
            locked.callback_payload = callback_payload
            locked.failure_reason = (
                "Payment provider disabled; callback recorded for reconciliation."
            )
            locked.save(
                update_fields=[
                    "callback_payload",
                    "failure_reason",
                    *provider_id_fields,
                    "updated_at",
                ]
            )
        return JsonResponse(
            {"ResultCode": 1, "ResultDesc": "Payment provider is disabled"}, status=503
        )

    # The Safaricom HTTP call must run outside any transaction or row lock
    # (B-05/S-05): identifiers were validated above and are re-checked below.
    try:
        confirmed = get_payment_gateway().confirm(intent)
    except PaymentGatewayError as exc:
        logger.warning("M-Pesa confirmation uncertain for payment intent %s: %s", intent.pk, exc)
        with transaction.atomic():
            locked = PaymentIntent.objects.select_for_update().get(pk=intent.pk)
            provider_id_fields = _store_callback_provider_ids(locked, callback)
            locked.callback_payload = callback_payload
            locked.failure_reason = "Payment confirmation is pending."
            locked.save(
                update_fields=[
                    "callback_payload",
                    "failure_reason",
                    *provider_id_fields,
                    "updated_at",
                ]
            )
        return JsonResponse(
            {"ResultCode": 1, "ResultDesc": "Payment confirmation is pending"}, status=503
        )

    with transaction.atomic():
        locked = PaymentIntent.objects.select_for_update().get(pk=intent.pk)
        if locked.status == "succeeded":
            return JsonResponse({"ResultCode": 0, "ResultDesc": "Accepted"})
        if not _valid_callback_for_intent(
            locked, callback, metadata, require_payment_metadata=True
        ):
            logger.warning("Rejected M-Pesa callback for payment intent %s", locked.pk)
            return JsonResponse(
                {"ResultCode": 1, "ResultDesc": "Callback did not match payment intent"}, status=400
            )
        provider_id_fields = _store_callback_provider_ids(locked, callback)
        locked.callback_payload = callback_payload
        if not confirmed:
            logger.warning("M-Pesa confirmation rejected callback for payment intent %s", locked.pk)
            locked.failure_reason = "M-Pesa did not confirm the payment."
            locked.save(
                update_fields=[
                    "callback_payload",
                    "failure_reason",
                    *provider_id_fields,
                    "updated_at",
                ]
            )
            return JsonResponse(
                {"ResultCode": 1, "ResultDesc": "Payment is not confirmed"}, status=503
            )
        payment = record_successful_payment(locked, metadata)
        if payment is None:
            logger.error(
                "M-Pesa success for payment intent %s needs review: %s",
                locked.pk,
                locked.failure_reason,
            )

    return JsonResponse({"ResultCode": 0, "ResultDesc": "Accepted"})
