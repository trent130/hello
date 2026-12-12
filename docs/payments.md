# Payments

Money lives in the `payment` app. **`PaymentIntent` is the single source of
truth for money**: the path is an accepted offer -> payment intent -> validated
M-Pesa callback -> immutable ledger. `Payment` and `Transaction` are an
append-only ledger written only from validated callbacks; the cart/order
commerce stack is retired (its URLs are a 410 tombstone).

## Models

| Model | Role |
| --- | --- |
| `PaymentIntent` | One payment attempt for an accepted `PropertyOffer` (amount, currency, phone, idempotency key, callback token, provider request IDs, status, sanitized callback payload). |
| `Payment` | Ledger header, written only from a validated callback. Optionally one-to-one with an intent. |
| `Transaction` | Ledger line under a `Payment` (paid/refunded/failed/unsettled). |

`Payment` and `Transaction` are an **immutable ledger**: once written they are
never edited. `Payment.property_paid_for` is `PROTECT`, so deleting a listing
that has money records is refused (the API returns 409) instead of cascading the
financial history away.

## Intent lifecycle

Statuses: `pending` -> `processing` -> `succeeded` | `failed` | `cancelled`.

1. A seeker owns an accepted offer (`listing.PropertyOffer`).
2. `POST /payment/intents/` with `Idempotency-Key`, `offer` and
   `phone_number`.
   - The key is required, max 128 characters, and unique per user. Replaying it
     with the same offer/phone returns the existing intent (200); replaying it
     with different data returns 409.
   - Only one active (`pending`/`processing`/`succeeded`) intent per offer is
     allowed by a partial unique constraint. Intents past `callback_expires_at`
     are expired (`failed`) before that lookup, so a timed-out attempt never
     blocks retries forever.
   - The offer must belong to the caller and the amount must be a whole KES
     value.
   - The owner can release an unresolved intent with
     `POST /payment/intents/<uuid>/cancel/` (409 once the payment succeeded).
3. With `PAYMENT_PROVIDER=mpesa`, the gateway starts an STK push. Success stores
   `checkout_request_id`/`merchant_request_id` and moves the intent to
   `processing`. A definite gateway error returns 503; an uncertain one returns
   202 and keeps the intent reconcilable (`processing`).
4. The provider posts to `/payment/callback/mpesa/<callback-token>/`. The
   callback is idempotent and is accepted only when:
   - the callback token is valid; a successful callback that arrives after
     `MPESA_CALLBACK_TTL_SECONDS` is still verified with M-Pesa and recorded
     rather than silently dropped;
   - the payload is under `MPESA_CALLBACK_MAX_BYTES`;
   - `CheckoutRequestID` and `MerchantRequestID` match the intent;
   - on success, amount, phone number and receipt are present and valid.

   Only then are the intent marked `succeeded` and the `Payment`/`Transaction`
   rows created. The stored callback payload is sanitized (no raw secrets).
5. Anything else leaves the intent in its current state with a
   `failure_reason`; never mark a payment successful by hand.

## Operating the intent lifecycle

```bash
# Expire stale intents and reconcile unresolved ones with M-Pesa.
# Schedule it (for example every five minutes) in production.
python manage.py reconcile_payment_intents --dry-run
python manage.py reconcile_payment_intents
```

The command only queries M-Pesa when `PAYMENT_PROVIDER=mpesa`; it is safe to run
when payments are disabled. A successful callback received while the provider is
disabled is recorded on the intent for later reconciliation instead of being
discarded.

## Configuration

`PAYMENT_PROVIDER` defaults to `disabled`. To enable M-Pesa collection, set:

```dotenv
PAYMENT_PROVIDER=mpesa
MPESA_ENVIRONMENT=sandbox          # or production
MPESA_CONSUMER_KEY=
MPESA_CONSUMER_SECRET=
MPESA_PASSKEY=
MPESA_EXPRESS_SHORTCODE=            # sandbox
MPESA_SHORTCODE=                   # production
MPESA_CALLBACK_BASE_URL=https://api.example.com   # must be HTTPS when DEBUG=False
MPESA_CALLBACK_MAX_BYTES=16384
MPESA_REQUEST_TIMEOUT_SECONDS=15
MPESA_CALLBACK_TTL_SECONDS=86400
```

`python manage.py check` surfaces a `payment.E003`-style error when the provider
is enabled but required values are missing.

## Security invariants

- Payment endpoints are throttled (`payment` scope on writes; the callback is
  throttled separately per token/checkout id and answers with an M-Pesa-shaped
  body on 429).
- Callback authentication is the unguessable UUID token plus provider request
  ID/amount/phone/receipt validation - not a shared secret in the URL.
- The callback view disables session/JWT authentication; it accepts only
  provider-shaped payloads.
- No code path fabricates a successful payment.

## Testing

```bash
make test-app APP=payment
```

The payment tests cover idempotency, ownership, callback validation, duplicate
callbacks, uncertain gateway responses and throttling.

## Before enabling collection in production

- Real M-Pesa credentials and a public HTTPS callback URL.
- A scheduled `reconcile_payment_intents` job plus monitoring for stuck
  `processing` intents.
- An approved escrow/refund policy.
- Keep `PAYMENT_PROVIDER=disabled` until all of the above are signed off.
