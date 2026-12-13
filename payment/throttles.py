import uuid

from rest_framework import exceptions
from rest_framework.settings import api_settings
from rest_framework.throttling import AnonRateThrottle

from .models import PaymentIntent


class MpesaThrottled(exceptions.APIException):
    """A 429 in the body shape M-Pesa expects from a callback endpoint."""

    status_code = 429

    def __init__(self, wait=None):
        self.wait = wait
        super().__init__("Too many requests")
        # Kept as a plain dict so ResultCode stays numeric (APIException would
        # coerce every value to an ErrorDetail string).
        self.detail = {"ResultCode": 1, "ResultDesc": "Too many requests"}


class MpesaCallbackThrottle(AnonRateThrottle):
    """Throttle M-Pesa callbacks per payment intent instead of per source IP.

    All Safaricom callbacks arrive from a small set of IPs, so keying the
    normal limit on the IP throttles legitimate payments for every customer
    during a burst. A callback whose URL token resolves to a real intent is
    keyed by that intent token with the ``payment_callback`` rate; unknown
    tokens (probing) are keyed by client IP with the
    ``payment_callback_invalid`` rate.

    Proxy note: ``get_ident`` honours ``NUM_PROXIES``. Behind a load
    balancer/ingress, set ``NUM_PROXIES`` to the number of trusted proxies so
    the invalid-token bucket sees the real client IP; otherwise every client
    shares the proxy's bucket (which only affects invalid-token probing).
    """

    scope = "payment_callback"
    invalid_scope = "payment_callback_invalid"
    invalid_scope_default = "10/minute"

    def allow_request(self, request, view):
        token = getattr(view, "kwargs", {}).get("token")
        if token and self._is_known_intent(token):
            self.rate = api_settings.DEFAULT_THROTTLE_RATES.get(self.scope, "300/minute")
            self.key = f"mpesa-callback:{token}"
        else:
            self.rate = api_settings.DEFAULT_THROTTLE_RATES.get(
                self.invalid_scope,
                self.invalid_scope_default,
            )
            self.key = f"mpesa-callback-invalid:{self.get_ident(request)}"
        self.num_requests, self.duration = self.parse_rate(self.rate)
        return super().allow_request(request, view)

    @staticmethod
    def _is_known_intent(token):
        try:
            uuid.UUID(str(token))
        except (ValueError, AttributeError, TypeError):
            return False
        return PaymentIntent.objects.filter(callback_token=token).exists()

    def get_cache_key(self, request, view):
        return self.key

    def throttle_failure(self):
        raise MpesaThrottled(wait=self.wait())
