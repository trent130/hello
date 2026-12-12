# Verification review - `fix-retire-commerce`

- **Repository:** `/home/desterio/Documents/projects/hello`
- **Reviewed as-is:** uncommitted working tree (no commits made by the fixer; nothing reverted).
- **Reviewer:** independent reviewer subagent; did not write these changes and made no fixes.
- **Date:** 2026-12-12
- **Environment:** local `.venv` (Python 3.14.0, Django 5.2.20 - `requirements.txt` pins 5.2.20; the canonical runtime is Python 3.12 per `AGENTS.md`, so no version-specific behavior was relied on).

## VERDICT: PASS

All acceptance criteria were verified by execution or, for the frontend only, by
reading (frontend execution was not possible - see below). One non-blocking
edge-case observation is recorded at the end (`/order` without a trailing slash).

## What was run

| Check | Command | Result |
| --- | --- | --- |
| Django checks | `SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py check` | `System check identified no issues (0 silenced).` |
| Migration drift | `... manage.py makemigrations --check --dry-run payment order` | `No changes detected in apps 'order', 'payment'` (exit 0) |
| Fresh DB migrate | `DB_NAME=/tmp/opencode/verify-commerce.sqlite3 ... manage.py migrate` | All migrations applied, exit 0 |
| Upgrade-path migrate | see below (`/tmp/opencode/verify-upgrade.sqlite3`) | All migrations applied, exit 0 |
| Payment suite | `... manage.py test payment` | `Ran 36 tests in 15.108s` - `OK` (exit 0) |
| Lint (scoped) | `.venv/bin/ruff check payment order main/settings.py main/urls.py` | `All checks passed!` |
| Format (changed files) | `.venv/bin/ruff format --check payment/models.py payment/services.py payment/views.py payment/tests.py order/urls.py order/apps.py main/settings.py` | `7 files already formatted` |

The local `.venv` ran without any `PYTHONHOME` workaround (unlike the fix log's
environment note).

## 1. Fresh database

`DB_NAME=/tmp/opencode/verify-commerce.sqlite3 manage.py migrate` applied every
migration including `order.0004_...` and `payment.0009_...`.

Post-migrate introspection:

```
order/payment tables: ['payment_payment', 'payment_paymentintent', 'payment_transaction']
PaymentIntent order fields: []
Payment.order fields: []
```

No `order_*` tables remain; `Payment`/`PaymentIntent` have no `order` field.

## 2. Upgrade path (pre-retirement data -> retired schema)

Second throwaway DB `/tmp/opencode/verify-upgrade.sqlite3`:

1. `migrate payment 0008` (pulls order.0001/0002 and the rest of the dependency chain).
2. `migrate order 0003`.
3. Inserted via raw SQL at that schema state: one `Order`, `OrderItem`, `Cart`,
   `CartItem`, one `Payment` with `order_id`, one `Transaction` under that
   payment, and one `PaymentIntent` with `order_id`
   (`payment=1`, `transaction=1`, `intent=1`).
4. Full `migrate` forward.

Result:

```
Applying payment.0009_remove_payment_order_remove_paymentintent_order... OK
Applying order.0004_remove_cartitem_cart_remove_cartitem_property_and_more... OK
order tables remaining: []
payment_payment     order cols: []  count: 1
payment_transaction order cols: []  count: 1
payment_paymentintent order cols: []  count: 1
payment row: (1, 'mpesa', 1000)
txn row:     (1, 1000, 1)
```

No errors; the four order tables are gone; all `order_id` columns are gone;
the pre-existing Payment/Transaction/PaymentIntent rows survive with their
values intact.

Dependency ordering: `order.0004` depends on `order.0003` **and**
`payment.0009`; `payment.0009` depends only on `payment.0008`. The chain is
acyclic (payment.0001 -> order.0001 ... payment.0009 -> order.0004), and on
PostgreSQL payment columns are dropped before the order tables, which is the
correct order.

## 3. Tombstone behavior

`django.test.Client(SERVER_NAME='localhost')` against the migrated DB:

| Path | GET | POST | DELETE | PUT | PATCH |
| --- | --- | --- | --- | --- | --- |
| `/order/order` | 410 | 410 | 410 | 410 | 410 |
| `/order/cart/` | 410 | 410 | 410 | 410 | 410 |
| `/order/anything/` | 410 | 410 | 410 | 410 | 410 |
| `/order/` | 410 | 410 | 410 | 410 | 410 |

Every response carries `Sunset: Sat, 12 Jun 2027 00:00:00 GMT` and the JSON body
`{"detail": "The cart and order endpoints are retired. Use the payment intent
API at /payment/intents/ and read receipts from /payment/transactions/."}` - no
redirects, no 500s. `reverse('order-retired')` resolves to `/order/`.

The tombstone is `csrf_exempt` and has no auth, so it answers for anonymous
clients too.

## 4. Grep / references

- `order.models`, `from order`, `Order` / `Cart` imports outside migrations: **none**.
  The only remaining `Order` / `order` references are historical ones in
  `order/migrations/0001-0004` and `payment/migrations/0001-0009`, which is expected.
- `order/admin.py` deleted; no admin module registers `Order`/`Cart`.
- `payment/views.py` `PaymentView` now uses `select_related("user", "property_paid_for")`; no `order` in any `select_related`.
- `payment/serializers.py` has no `order` field; `payment/services.py` no longer reads `intent.order`.
- `main/urls.py` is unchanged but still mounts `path("order/", include("order.urls"))`; URL resolution of `/order/...` works (`manage.py check` passes, `resolve()` verified).
- `INSTALLED_APPS` comment in `main/settings.py` accurately says `order` is kept only so its final `DeleteModel` migrations run.

## 5. Frontend - NOT EXECUTED

`frontend/node_modules` is empty (0 entries) and the network is unavailable, so
`tsc`, `eslint` and `next build` **could not be run**. This is a read-only
verification:

- `frontend/app/Pages/invoices/table.tsx` now calls `apiClient.get('/payment/transactions/', { query: { page } })`; no `/order` reference remains in the invoices page.
- The `TransactionRecord` interface matches `payment.serializers.TransactionSerializer` exactly: `id, amount, date_paid, transaction_desc, status, transaction_type, payment, payment_details`.
- `PaymentSummary` matches `PaymentSummarySerializer`: `id, price, payment_mode, description, added_at`.
- The response handling covers both a bare array and DRF `PageNumberPagination` (`{results, count}`); `TransactionView` is a `ListAPIView` with the global `PageNumberPagination` (`PAGE_SIZE=12`), which reads `?page=`, so the request shape is correct.
- `apiClient.get<TResponse>(endpoint, options)` exists and `query` accepts `Record<string, string>`, so the call is type-compatible by inspection.

Frontend execution is therefore unverified; only the read-through above is evidence.

## 6. Docs claims vs code

- `docs/api.md`: the retired-orders section matches behavior (410 + `Sunset` + JSON `detail` for paths under `/order/`); the payment table paths `/payment/intents/`, `/payment/callback/mpesa/<token>/`, `/payment/`, `/payment/transactions/` all resolve in `payment/urls.py`.
- `docs/payments.md`: `PaymentIntent` is described as the source of truth and `Payment`/`Transaction` as an append-only ledger. Grep confirms the only non-test writes to `Payment`/`Transaction` are in `payment/services.py::record_successful_payment`, called from the validated M-Pesa callback view and the reconcile command (which confirms with the gateway). Model table and lifecycle text agree with the code; the intent lifecycle tests pass.

## Probes

- **`/order` without a trailing slash:** not caught by the tombstone directly. With `APPEND_SLASH=True` (default):
  - `GET /order` -> **301** `Location: /order/` (which then returns 410);
  - `POST /order` -> `RuntimeError` from `CommonMiddleware` ("called this URL via POST, but the URL doesn't end in a slash") -> **500** response in production. This is standard Django `APPEND_SLASH` behavior for any slash-terminated include and does not affect `/order/...` paths, but a legacy client posting to exactly `/order` would see a 500 rather than 410. Non-blocking; if desired, an extra `path("", retired)` mount outside the slash include (or `APPEND_SLASH=False`) would close it.
- **Sunset date:** `Sat, 12 Jun 2027 00:00:00 GMT` is a valid RFC 1123 HTTP date, is a real Saturday, and is 182 days (~6 months) from today - reasonable for a deprecation window.
- **Admin:** no admin references `Order`/`Cart` (order/admin.py deleted; payment/admin.py only registers `Payment`, `PaymentIntent`, `Transaction`).
- **`Payment.order` remnants:** none in the model, serializer fields, `select_related`, services, admin or tests; a test asserts `FieldDoesNotExist` for both `Payment` and `PaymentIntent`.
- **Tombstone detail text:** points at `/payment/intents/` and `/payment/transactions/`, both real routes.

## Non-blocking observations

1. `/order` (no trailing slash) returns 301 on GET and raises the `APPEND_SLASH` `RuntimeError` on POST (500 in production) instead of 410. The stated acceptance paths (`/order/...`) all behave correctly.
2. `frontend/app/type/api.ts` still exports `OrderRecord` / `OrderItemRecord`, now unused (no importers). That file is outside this workstream's file scope; dead types could be removed in a follow-up.

## Out of scope

`user/**`, `listing/**` and `docs/architecture.md` belong to the concurrent
profile-retirement workstream and were not reviewed or flagged here. Note only
that the payment suite passes in the current tree because that workstream has
already removed the `apps.get_model("order", ...)` lookups the commerce fix log
listed as a blocking handoff.
