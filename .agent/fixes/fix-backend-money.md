# Fix log - backend money (payments, orders)

Workstream: `fix-backend-money` (merged from `.agent/reviews/backend.md` and
`.agent/reviews/security.md`). Scope: `payment/**`, `order/**`,
`listing/views.py::PropertyDetailView.destroy`.

## Status per finding

| ID | Status | What changed |
| --- | --- | --- |
| B-01 / S-03 | fixed | `PaymentIntentView.create` expires stale `pending`/`processing` intents before the active-intent lookup (`_expire_stale_intents`). The callback no longer rejects a valid callback on TTL alone: token + checkout/merchant IDs are validated, `confirm()` authenticates the success, and the result is applied under a fresh row lock. |
| B-02 / S-04 | fixed | `Payment.property_paid_for` is now `PROTECT`; `PropertyDetailView.destroy` maps `ProtectedError` to `409` and deletes nothing. |
| B-03 | fixed | Checkout writes `OrderItem`s with `create()` (slug generated per row) instead of `bulk_create()`. |
| B-05 / S-05 | fixed | The Safaricom `confirm()` HTTP call runs outside every transaction/row lock; identifiers are re-validated and the intent re-locked/re-checked before recording. |
| B-06 (payment test only) | fixed | `test_uncertain_gateway_response_remains_reconcilable` now patches the M-Pesa environment so the mocked timeout reaches the uncertain path; it also asserts the replay returns the same intent without a second gateway call. |
| B-07 | fixed | `cart/update/<slug>/`, `order/cancel/<slug>/` (ordered before the detail route), and `OrderItemDetailView.lookup_field = 'id'` now match their URLs. Regression tests for all three. |
| B-11 | fixed | `Order.user` is a `ForeignKey` (migration below); checkout is atomic, creates a new order per checkout, and only clears the cart after the items are written. |
| B-13 | fixed | `Transaction.date_paid` is `auto_now_add` (immutable). |
| B-14 / S-13 | fixed | `Payment.price` and `Transaction.amount` are `DecimalField(max_digits=12, decimal_places=2)`; the callback stores `intent.amount` instead of `int(...)`; order `price_each`/`property_price` are `DecimalField` (no integer truncation). |
| B-18 / S-06 | fixed (throttle class) | `payment/throttles.py` keys valid callbacks per intent token and invalid tokens per client IP, and returns a `{"ResultCode", "ResultDesc"}` 429 body. Settings rates/`NUM_PROXIES` are owned by the accounts workstream; the proxy behaviour is documented in the throttle docstring. |
| B-20 | fixed | Added `payment/management/commands/reconcile_payment_intents.py` (expire stale intents, confirm unresolved ones outside transactions, record `Payment`/`Transaction` idempotently) and `POST /payment/intents/<uuid>/cancel/`. |
| B-21 | fixed | The expired-callback test now encodes the fixed lifecycle: late success is reconciled, expired failure marks the intent failed. |
| B-24 | fixed (quantity/merge) | `CartItemSerializer.quantity` has `min_value=1`; adding the same property merges into one line. The unpublished-listing half (S-15) belongs to the accounts workstream. |
| B-35 | fixed | Throttle cache is cleared in the payment/order test set-ups; `user/tests.py` now clears it too (accounts workstream). |
| B-45 | fixed | Deleted the unused `payment/filters.py` (it filtered a field that does not exist on `Payment`). |
| S-17 | fixed | `TransactionSerializer.payment` is read-only (no arbitrary Payment ID). |
| S-31 | deferred | No existing setting/env var can carry a Safaricom IP allowlist, and `main/settings.py`/`.env.example` are out of scope for this workstream. The callback keeps token + identifier + `confirm()` as primary controls; an allowlist remains defense-in-depth only. |
| S-35 | fixed | Gateway/configuration error text is logged server-side; the payer gets a stable message and the stored `failure_reason` is generic. |

B-40 (`listing/admin.py` dead `PaymentAdmin`/`TransactionAdmin`): left in place
because `listing/admin.py` is owned by the accounts workstream. They should be
removed there.

## Design notes / deviations

- **Provider disabled on a successful callback:** the intent is kept
  `processing` with the sanitized payload and a reconciliation reason instead of
  being marked `failed`. A successful callback proves the customer may have
  paid; marking it failed would hide the money. The reconcile command resolves
  it once the provider is enabled. The create path still marks an intent
  `failed` when the provider is disabled (unchanged behaviour, covered by a
  test).
- **Expiry does not drop late successes:** expiring only releases the
  one-active-intent constraint; a late success still runs `confirm()` and is
  recorded. If another attempt is active, the money record is kept and the old
  intent stays `failed` with an explanatory reason.
- **Concurrent duplicate callbacks:** the row lock + status re-check make the
  second callback a no-op; the test suite covers sequential duplicates because
  threaded SQLite tests are unreliable. True concurrency is guarded by
  `select_for_update()`.
- **Docs:** `docs/**` is out of scope for this workstream, so the payment
  lifecycle docs were not updated. They should mention the new command and
  cancel endpoint.
- **DB-level cart uniqueness:** not added; the view merge covers the reported
  bug. A `UniqueConstraint(cart, property)` with a data-merge migration is a
  possible follow-up.

## Migrations created

- `order/migrations/0003_alter_order_user.py` - `Order.user` OneToOne -> ForeignKey.
- `payment/migrations/0008_alter_payment_price_alter_payment_property_paid_for_and_more.py`
  - `Payment.price` max_digits 10 -> 12
  - `Payment.property_paid_for` CASCADE -> PROTECT
  - `Transaction.amount` IntegerField -> DecimalField(12, 2)
  - `Transaction.date_paid` auto_now -> auto_now_add

No already-applied migration was edited.

## Tests added / updated

`payment/tests.py`:
- uncertain gateway response reconciles and replays without a second gateway call
- late success callback after expiry is reconciled exactly once
- expired failure callback marks the intent failed
- expired intent is released before a new attempt
- success callback while provider disabled is kept for reconciliation
- cancel endpoint: owner cancel + retry, succeeded intent 409, ownership 404
- `Transaction.date_paid` immutable
- decimal transaction amount is not truncated
- property delete blocked; `Payment`/`Transaction` survive; API returns 409;
  history-free property still deletes
- `TransactionSerializer` ignores an arbitrary `payment` id
- callback throttle: M-Pesa-shaped 429, valid callbacks keyed per token, flood
  of one intent throttled
- reconcile command: expiry + confirmed payment, idempotency, disabled-provider
  callback, provider-disabled skip

`order/tests.py`:
- multi-item checkout creates unique-slug items and empties the cart
- checkout keeps previous orders
- checkout is atomic and keeps the cart on failure
- empty-cart checkout rejected
- cart quantity 0 rejected, duplicate lines merged, cart update by slug,
  decimal cart price
- order detail/item list/item detail by id/cancel by slug/ownership

## Verification

Run in `/home/desterio/Documents/projects/hello` (no `.env`; `SECRET_KEY` and
`DEBUG` supplied inline):

```
$ SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py check
System check identified no issues (0 silenced).

$ SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py makemigrations --check --dry-run
No changes detected

$ SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py test payment order
Ran 49 tests ... OK

$ SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py test
Ran 119 tests ... OK

$ .venv/bin/ruff check payment order listing/views.py
All checks passed!
```

Full suite was green at the end of this workstream (119 tests).
