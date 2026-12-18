import logging
import uuid
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core.exceptions import RequestDataTooBig
from django.db import transaction
from django.http import JsonResponse, RawPostDataException
from drf_spectacular.utils import extend_schema
from rest_framework import permissions
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.decorators import throttle_classes

from ..models import PaymentIntent
from ..services import PaymentGatewayError, get_payment_gateway, record_successful_payment
from ..throttles import MpesaCallbackThrottle
from .common import _phones_match
from .intents import PaymentIntentCancelView, PaymentIntentView
from .records import PaymentView, TransactionView

__all__ = [
    "PaymentIntentCancelView",
    "PaymentIntentView",
    "PaymentView",
    "TransactionView",
    "mpesa_callback",
]


logger = logging.getLogger(__name__)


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
    # An intent from an uncertain start has no IDs; adopt the provider's in
    # memory so confirm() can query them. They are persisted only after the
    # payment is confirmed (EP-60).
    _store_callback_provider_ids(intent, callback)

    callback_payload = _sanitized_callback_payload(callback, metadata)

    if result_code != "0":
        with transaction.atomic():
            locked = PaymentIntent.objects.select_for_update().get(pk=intent.pk)
            already_successful = str((locked.callback_payload or {}).get("ResultCode")) == "0"
            if locked.status in {"pending", "processing"} and not already_successful:
                locked.status = "failed"
                locked.failure_reason = str(callback.get("ResultDesc", "Payment failed"))[:255]
                locked.callback_payload = callback_payload
                locked.save(
                    update_fields=["status", "failure_reason", "callback_payload", "updated_at"]
                )
        return JsonResponse({"ResultCode": 0, "ResultDesc": "Accepted"})

    if settings.PAYMENT_PROVIDER != "mpesa":
        # Keep the intent retryable: a successful callback proves the customer
        # may have paid, so it must not be discarded. The reconcile command
        # resolves it once the provider is enabled again.
        logger.error("Received a successful M-Pesa callback while payments are disabled")
        with transaction.atomic():
            locked = PaymentIntent.objects.select_for_update().get(pk=intent.pk)
            # Provider IDs stay in the stored payload only: reconcile derives
            # them again once it can confirm the payment (EP-60).
            locked.callback_payload = callback_payload
            locked.failure_reason = (
                "Payment provider disabled; callback recorded for reconciliation."
            )
            locked.save(update_fields=["callback_payload", "failure_reason", "updated_at"])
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
            # Do not adopt the callback's IDs on an unconfirmed payment:
            # reconcile re-derives them from the stored payload (EP-60).
            locked.callback_payload = callback_payload
            locked.failure_reason = "Payment confirmation is pending."
            locked.save(update_fields=["callback_payload", "failure_reason", "updated_at"])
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
        locked.callback_payload = callback_payload
        if not confirmed:
            logger.warning("M-Pesa confirmation rejected callback for payment intent %s", locked.pk)
            # Keep the intent's original (possibly empty) provider IDs: a
            # rejected callback must not poison the genuine one (EP-60).
            locked.failure_reason = "M-Pesa did not confirm the payment."
            locked.save(update_fields=["callback_payload", "failure_reason", "updated_at"])
            return JsonResponse(
                {"ResultCode": 1, "ResultDesc": "Payment is not confirmed"}, status=503
            )
        # Confirmed: now it is safe to adopt the callback's provider IDs.
        _store_callback_provider_ids(locked, callback)
        payment = record_successful_payment(locked, metadata)
        if payment is None:
            logger.error(
                "M-Pesa success for payment intent %s needs review: %s",
                locked.pk,
                locked.failure_reason,
            )

    return JsonResponse({"ResultCode": 0, "ResultDesc": "Accepted"})
