"""Payment intent creation, listing and cancellation views."""

import logging
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.response import Response

from ..models import Payment, PaymentIntent
from ..serializers import PaymentIntentSerializer
from ..services import PaymentGatewayError, get_payment_gateway
from .common import _phones_match


logger = logging.getLogger(__name__)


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
