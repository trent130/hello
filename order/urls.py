"""Tombstone for the retired cart/order commerce endpoints.

``PaymentIntent`` is the single source of truth for money; ``Payment`` and
``Transaction`` are an append-only ledger written from validated callbacks.
The cart/order stack is retired, but this include stays mounted for one release
so old clients get an explicit HTTP 410 instead of a 404.
"""

from django.http import JsonResponse
from django.urls import re_path
from django.views.decorators.csrf import csrf_exempt

# RFC 8594 Sunset header: the legacy endpoints disappear after this date.
SUNSET = "Sat, 12 Jun 2027 00:00:00 GMT"

RETIRED_DETAIL = (
    "The cart and order endpoints are retired. Use the payment intent API at "
    "/payment/intents/ and read receipts from /payment/transactions/."
)


@csrf_exempt
def retired(request, *args, **kwargs):
    response = JsonResponse({"detail": RETIRED_DETAIL}, status=410)
    response["Sunset"] = SUNSET
    return response


urlpatterns = [
    # Catch-all: every former order/cart/checkout route answers 410.
    re_path(r"^.*$", retired, name="order-retired"),
]
