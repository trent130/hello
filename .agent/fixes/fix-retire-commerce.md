# Fix log - retire the legacy commerce stack

Workstream: `fix-retire-commerce` (wave 2). No commits were made; changes stay
in the working tree. Operator decision: **`PaymentIntent` is the single source
of truth for money**; `Payment`/`Transaction` stay as an append-only ledger
written only from validated callbacks; the cart/order stack is retired.

## Scope

`order/**`, `payment/**`, `main/settings.py` (order entry only), `main/urls.py`,
`frontend/app/Pages/invoices/**`, `docs/api.md`, `docs/payments.md`.
`user/**`, `listing/**`, other frontend pages, `docs/architecture.md`,
`docs/deployment.md`, `CHANGELOG.md` and CI were not touched.

## Status per finding

| ID | Status | What was done |
| --- | --- | --- |
| A-05 | fixed (order stack) | The cart/order commerce path is retired. `PaymentIntent` is the documented source of truth; `Payment`/`Transaction` remain an immutable ledger written only by `record_successful_payment` from a validated callback. `PaymentIntent.order` and `Payment.order` are gone. |
| A-09 | partial | `/order/...` is now a single 410 tombstone with a `Sunset` header instead of a duplicated legacy API surface. The other legacy aliases (listing/user/payment) are owned by other workstreams. |
| B-11 | fixed by retirement | `CheckoutView` (non-atomic checkout that wiped the previous order) no longer exists. |
| B-39 | partial | The order half of the duplicate legacy routes is retired behind an explicit deprecation window; remaining duplicates are outside this scope. |
| B-24 | fixed by retirement | Cart quantity/merge bugs no longer exist with the cart. |
| B-45 | fixed by retirement | `payment/filters.py` was already removed by the money workstream. |

## Migrations

| App | Migration | Contents |
| --- | --- | --- |
| `payment` | `0009_remove_payment_order_remove_paymentintent_order.py` | `RemoveField` `Payment.order`, `PaymentIntent.order`. No dependency on `order` (it only drops columns). |
| `order` | `0004_remove_cartitem_cart_remove_cartitem_property_and_more.py` | `RemoveField` for the remaining FKs, then `DeleteModel` `Cart`, `CartItem`, `Order`, `OrderItem`. Depends on `payment.0009`, so the payment columns are dropped before the order tables (required on PostgreSQL, where the FKs would otherwise block `DROP TABLE`). |

`order` stays in `INSTALLED_APPS` (with a comment) only so these migrations run;
it can be removed in a later release.

## Code changes

- `order/`: `models.py`, `views.py`, `serializers.py`, `admin.py`, `tests.py`
  deleted. `urls.py` is a catch-all tombstone (`re_path(r"^.*$")`, CSRF-exempt)
  returning HTTP 410, `Sunset: Sat, 12 Jun 2027 00:00:00 GMT` and a JSON
  `detail` pointing at `/payment/intents/` and `/payment/transactions/`.
  `apps.py` documents the migrations-only state.
- `payment/models.py`: removed both `order` FKs.
- `payment/views.py`: `PaymentView` no longer `select_related("order")`.
- `payment/services.py`: `record_successful_payment` no longer copies
  `intent.order` onto the ledger `Payment`.
- `frontend/app/Pages/invoices/table.tsx`: repointed from `/order/order` to
  `/payment/transactions/`, typed against `TransactionSerializer`
  (`amount`, `date_paid`, `transaction_desc`, `status`, `transaction_type`,
  `payment`, `payment_details`). No other page links to invoices.
- `docs/api.md`: order section is now the tombstone; cart/checkout removed.
- `docs/payments.md`: states the source-of-truth decision and that the ledger is
  written only from validated callbacks.

## Tests

- `order/tests.py` deleted with the app.
- `payment/tests.py`: removed the `Order` import/creation from the payment
  fixture; added `CommerceRetirementTest`:
  - `/order/order`, `/order/cart/`, `/order/checkout`, `/order/` return 410 with
    the `Sunset` header and a JSON detail;
  - a POST to `/order/order` also returns 410;
  - `Payment`/`PaymentIntent` have no `order` field.

## Deferred / handoff (blocking)

`listing/models.py:20-34` (`slug_in_any_model`, used by
`generate_unique_slug`) still calls `apps.get_model("order", "Order" ...)` for
`Order`, `Cart`, `OrderItem`, `CartItem`. Once the order models are gone this
raises `LookupError` on every `Property`/`Payment`/`Transaction` save. The file
is owned by the concurrent `listing` workstream, so it was **not edited here**;
that workstream (or a follow-up) must remove the four order lookups (A-08). The
payment suite passes in full once that lookup is patched (verified in a
throwaway copy, see below).

## Verification

Environment note: the checkout's `.venv` points `python` at a 3.14 runtime while
`pyvenv.cfg` records a 3.12 home, so commands ran with
`PYTHONHOME=/home/desterio/.local/share/uv/python/cpython-3.14.0-linux-x86_64-gnu`
(local workaround, no repo change).

```bash
manage.py makemigrations payment   # No changes detected in app 'payment'
manage.py makemigrations order     # No changes detected in app 'order'
manage.py check                   # System check identified no issues (0 silenced).
manage.py makemigrations --check --dry-run payment order  # No changes detected
ruff check payment order main/settings.py                 # All checks passed!
ruff format --check <changed files>                       # clean (payment/apps.py was already unformatted)
grep -rn "order.models\|Order\b" --include='*.py' payment | grep -v migrations  # no matches
```

`manage.py test payment` in this working tree: 36 tests, 33 errors, all
`LookupError: App 'order' doesn't have a 'Order' model` raised from
`listing/models.py:20` during property creation - i.e. the handoff above, not a
payment failure.

Same suite in a throwaway copy (`/tmp/opencode/verify-retire`) with only the
four order lookups removed from `listing/models.py`: **36 tests, OK**.

Migration upgrade test in the same copy: migrated a fresh DB to the pre-change
state (order tables present, `payment.order_id` present), restored these
migrations, then ran `migrate`:

```
Applying payment.0009_remove_payment_order_remove_paymentintent_order... OK
Applying order.0004_remove_cartitem_cart_remove_cartitem_property_and_more... OK
order tables: []            # order_cart, order_cartitem, order_order, order_orderitem dropped
payment.order_id: absent
paymentintent.order_id: absent
```

A fresh database also migrates cleanly from zero.
