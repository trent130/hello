import os
from base64 import b64encode
from datetime import datetime, timezone as datetime_timezone
from decimal import Decimal
from urllib.parse import urljoin

import requests
from django.conf import settings
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone


class PaymentGatewayError(Exception):
    """A safe, user-facing payment gateway failure."""

    def __init__(self, message, *, uncertain=False, provider_data=None):
        super().__init__(message)
        self.uncertain = uncertain
        # Any provider identifiers the gateway managed to read before failing.
        # They are persisted on the intent so a later callback can still match.
        self.provider_data = provider_data or {}


class PaymentProviderNotConfigured(PaymentGatewayError):
    """Raised when live payment credentials or callback configuration is absent."""


def _required_mpesa_environment():
    environment = os.getenv("MPESA_ENVIRONMENT", "").strip().lower()
    required = {
        "MPESA_ENVIRONMENT": environment,
        "MPESA_CONSUMER_KEY": os.getenv("MPESA_CONSUMER_KEY", "").strip(),
        "MPESA_CONSUMER_SECRET": os.getenv("MPESA_CONSUMER_SECRET", "").strip(),
        "MPESA_PASSKEY": os.getenv("MPESA_PASSKEY", "").strip(),
    }
    shortcode_key = "MPESA_EXPRESS_SHORTCODE" if environment == "sandbox" else "MPESA_SHORTCODE"
    required[shortcode_key] = os.getenv(shortcode_key, "").strip()
    missing = [key for key, value in required.items() if not value]
    if environment not in {"sandbox", "production"}:
        missing.append("MPESA_ENVIRONMENT (sandbox or production)")
    if missing:
        missing_labels = ", ".join(sorted(set(missing)))
        raise PaymentProviderNotConfigured(f"M-Pesa is not configured. Missing: {missing_labels}.")


def _callback_url(intent):
    base_url = settings.MPESA_CALLBACK_BASE_URL
    if not base_url:
        raise PaymentProviderNotConfigured("MPESA_CALLBACK_BASE_URL must be configured.")
    if not settings.DEBUG and not base_url.lower().startswith("https://"):
        raise PaymentProviderNotConfigured("MPESA_CALLBACK_BASE_URL must use HTTPS in production.")
    return urljoin(
        f"{base_url}/",
        reverse("mpesa-callback", kwargs={"token": intent.callback_token}).lstrip("/"),
    )


def _mpesa_phone_number(value):
    digits = "".join(character for character in str(value or "") if character.isdigit())
    if digits.startswith("0"):
        return f"254{digits[1:]}"
    return digits


def _mpesa_base_url(environment):
    return (
        "https://sandbox.safaricom.co.ke"
        if environment == "sandbox"
        else "https://api.safaricom.co.ke"
    )


def _mpesa_access_token(session, base_url, consumer_key, consumer_secret, timeout):
    token_response = session.get(
        f"{base_url}/oauth/v1/generate",
        params={"grant_type": "client_credentials"},
        auth=(consumer_key, consumer_secret),
        timeout=timeout,
    )
    token_response.raise_for_status()
    access_token = token_response.json().get("access_token")
    if not access_token:
        raise PaymentGatewayError("The payment provider returned no access token.")
    return access_token


class MpesaPaymentGateway:
    def start(self, intent):
        _required_mpesa_environment()
        if intent.currency != "KES":
            raise PaymentGatewayError("M-Pesa payments must use KES.")

        amount = Decimal(intent.amount)
        if amount != amount.to_integral_value():
            raise PaymentGatewayError("M-Pesa payments must be whole KES amounts.")

        environment = os.getenv("MPESA_ENVIRONMENT", "").strip().lower()
        consumer_key = os.getenv("MPESA_CONSUMER_KEY", "").strip()
        consumer_secret = os.getenv("MPESA_CONSUMER_SECRET", "").strip()
        passkey = os.getenv("MPESA_PASSKEY", "").strip()
        shortcode = os.getenv(
            "MPESA_EXPRESS_SHORTCODE" if environment == "sandbox" else "MPESA_SHORTCODE",
            "",
        ).strip()
        timestamp = datetime.now(datetime_timezone.utc).strftime("%Y%m%d%H%M%S")
        password = b64encode(f"{shortcode}{passkey}{timestamp}".encode()).decode()
        base_url = _mpesa_base_url(environment)
        timeout = (5.0, settings.MPESA_REQUEST_TIMEOUT_SECONDS)

        try:
            with requests.Session() as session:
                access_token = _mpesa_access_token(
                    session,
                    base_url,
                    consumer_key,
                    consumer_secret,
                    timeout,
                )

                response = session.post(
                    f"{base_url}/mpesa/stkpush/v1/processrequest",
                    json={
                        "BusinessShortCode": shortcode,
                        "Password": password,
                        "Timestamp": timestamp,
                        "TransactionType": "CustomerPayBillOnline",
                        "Amount": int(amount),
                        "PartyA": _mpesa_phone_number(intent.phone_number),
                        "PartyB": shortcode,
                        "PhoneNumber": _mpesa_phone_number(intent.phone_number),
                        "CallBackURL": _callback_url(intent),
                        "AccountReference": f"PI{str(intent.id).replace('-', '')[:10]}",
                        "TransactionDesc": "Nyumba property payment",
                    },
                    headers={"Authorization": f"Bearer {access_token}"},
                    timeout=timeout,
                )
                response.raise_for_status()
                response_data = response.json()
                if not isinstance(response_data, dict):
                    raise PaymentGatewayError("The payment provider returned an invalid response.")
        except PaymentGatewayError:
            raise
        except (requests.RequestException, ValueError, TypeError, AttributeError) as exc:
            raise PaymentGatewayError(
                "The payment provider response is uncertain and needs reconciliation.",
                uncertain=True,
            ) from exc

        response_code = str(response_data.get("ResponseCode", "") or "")
        checkout_request_id = str(response_data.get("CheckoutRequestID", "") or "")
        merchant_request_id = str(response_data.get("MerchantRequestID", "") or "")
        if response_code != "0" or not checkout_request_id:
            description = response_data.get("ResponseDescription", "") or response_data.get(
                "errorMessage", ""
            )
            raise PaymentGatewayError(
                description or "The payment provider rejected the request.",
                provider_data={
                    "checkout_request_id": checkout_request_id[:100],
                    "merchant_request_id": merchant_request_id[:100],
                },
            )

        return {
            "status": "processing",
            "checkout_request_id": checkout_request_id[:100],
            "merchant_request_id": merchant_request_id[:100],
        }

    def confirm(self, intent):
        """Confirm a successful callback with Safaricom before recording money."""
        _required_mpesa_environment()
        if not intent.checkout_request_id:
            return False

        environment = os.getenv("MPESA_ENVIRONMENT", "").strip().lower()
        consumer_key = os.getenv("MPESA_CONSUMER_KEY", "").strip()
        consumer_secret = os.getenv("MPESA_CONSUMER_SECRET", "").strip()
        passkey = os.getenv("MPESA_PASSKEY", "").strip()
        shortcode = os.getenv(
            "MPESA_EXPRESS_SHORTCODE" if environment == "sandbox" else "MPESA_SHORTCODE",
            "",
        ).strip()
        timestamp = datetime.now(datetime_timezone.utc).strftime("%Y%m%d%H%M%S")
        password = b64encode(f"{shortcode}{passkey}{timestamp}".encode()).decode()
        base_url = _mpesa_base_url(environment)
        timeout = (5.0, settings.MPESA_REQUEST_TIMEOUT_SECONDS)

        try:
            with requests.Session() as session:
                access_token = _mpesa_access_token(
                    session,
                    base_url,
                    consumer_key,
                    consumer_secret,
                    timeout,
                )
                response = session.post(
                    f"{base_url}/mpesa/stkpushquery/v1/query",
                    json={
                        "BusinessShortCode": shortcode,
                        "Password": password,
                        "Timestamp": timestamp,
                        "CheckoutRequestID": intent.checkout_request_id,
                    },
                    headers={"Authorization": f"Bearer {access_token}"},
                    timeout=timeout,
                )
                response.raise_for_status()
                response_data = response.json()
        except (requests.RequestException, ValueError, TypeError, AttributeError) as exc:
            raise PaymentGatewayError(
                "The payment confirmation response is uncertain and needs reconciliation.",
                uncertain=True,
            ) from exc

        if not isinstance(response_data, dict):
            return False
        return (
            str(response_data.get("ResponseCode", "")) == "0"
            and str(response_data.get("ResultCode", "")) == "0"
        )


def _success_exception_reason(intent, receipt):
    """Return why a genuine success must be reviewed instead of ledgered.

    An empty string means the success may safely own the offer's single
    payment slot.
    """
    from .models import Payment, PaymentIntent

    if intent.status == "cancelled":
        return "Late success after cancellation; review and refund if needed."
    if intent.requires_review and intent.failure_reason:
        return intent.failure_reason
    if intent.offer_id:
        other_money_exists = (
            Payment.objects.filter(payment_intent__offer_id=intent.offer_id)
            .exclude(payment_intent_id=intent.pk)
            .exists()
            or PaymentIntent.objects.filter(
                offer_id=intent.offer_id,
                status="succeeded",
            )
            .exclude(pk=intent.pk)
            .exists()
        )
        if other_money_exists:
            return "Another payment already succeeded for this offer; review and refund if needed."
        if (
            PaymentIntent.objects.filter(
                offer_id=intent.offer_id,
                status__in=("pending", "processing"),
            )
            .exclude(pk=intent.pk)
            .exists()
        ):
            return "Late success while another attempt is active; review and refund if needed."
    if (
        receipt
        and PaymentIntent.objects.filter(provider_reference=receipt).exclude(pk=intent.pk).exists()
    ):
        return "M-Pesa receipt already recorded on another payment; review and refund if needed."
    return ""


def record_successful_payment(intent, metadata=None):
    """Record the immutable Payment/Transaction ledger rows for a confirmed intent.

    The caller must hold a ``select_for_update()`` lock on ``intent`` and must
    already have confirmed the payment with the provider. The function is
    idempotent: repeated calls reuse the Payment/Transaction created by the
    first call.

    A genuine success that must not become a second payment for the same offer
    (a cancelled intent, another attempt is active or already paid, or the
    M-Pesa receipt is already ledgered) is stored as an exception instead:
    ``requires_review`` is set with a reason and no Payment/Transaction is
    written. Returns the Payment row, or ``None`` for a review exception.
    """
    from .models import Payment, PaymentIntent, Transaction

    metadata = metadata or {}
    receipt = str(metadata.get("MpesaReceiptNumber", "") or "")[:100]

    exception_reason = _success_exception_reason(intent, receipt)
    if exception_reason:
        intent.requires_review = True
        intent.failure_reason = exception_reason
        intent.save(
            update_fields=[
                "callback_payload",
                "failure_reason",
                "requires_review",
                "checkout_request_id",
                "merchant_request_id",
                "updated_at",
            ]
        )
        return None

    update_fields = [
        "callback_payload",
        "failure_reason",
        "requires_review",
        "status",
        "checkout_request_id",
        "merchant_request_id",
        "updated_at",
    ]
    intent.requires_review = False
    intent.failure_reason = ""
    intent.status = "succeeded"
    if receipt:
        intent.provider_reference = receipt
        update_fields.append("provider_reference")

    try:
        with transaction.atomic():
            payment, _ = Payment.objects.get_or_create(
                payment_intent=intent,
                defaults={
                    "user": intent.user,
                    "price": intent.amount,
                    "payment_mode": intent.payment_mode,
                    "description": f"Payment for {intent.property_paid_for.title}"[:255],
                    "property_paid_for": intent.property_paid_for,
                },
            )
            Transaction.objects.get_or_create(
                payment=payment,
                transaction_type="payment",
                defaults={
                    "amount": intent.amount,
                    "transaction_desc": "M-Pesa property payment",
                    "status": "paid",
                },
            )
            intent.save(update_fields=update_fields)
    except IntegrityError:
        # A concurrent callback or attempt won a unique constraint. Roll the
        # partial ledger write back and keep the success as an exception.
        PaymentIntent.objects.filter(pk=intent.pk).update(
            callback_payload=intent.callback_payload,
            failure_reason=(
                "Duplicate payment for this offer or receipt; review and refund if needed."
            ),
            requires_review=True,
            updated_at=timezone.now(),
        )
        return None
    return payment


def get_payment_gateway():
    if settings.PAYMENT_PROVIDER == "mpesa":
        return MpesaPaymentGateway()
    raise PaymentProviderNotConfigured(
        "Payments are not enabled. Configure PAYMENT_PROVIDER=mpesa and the M-Pesa credentials."
    )
