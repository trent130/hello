# Verification - backend money workstream

Reviewer: independent subagent. I did not write these changes.
Scope reviewed: `payment/**`, `order/**`, `listing/views.py` (only
`PropertyDetailView.destroy`), `payment/tests.py`, plus the new migrations
`order/migrations/0003_alter_order_user.py` and
`payment/migrations/0008_alter_payment_price_alter_payment_property_paid_for_and_more.py`.
Files concurrently edited by the accounts workstream (`main/settings.py`,
`user/**`, `core/**`, other `listing/**`) were not judged.

Owned findings: B-01, B-02, B-03, B-05, B-07, B-11, B-13, B-14, B-18, B-20,
B-21, B-24, B-35, B-45, B-06 (payment test), S-03, S-04, S-05, S-06, S-13,
S-17, S-35.

## Verdict

**VERDICT: PASS**

All owned findings met their acceptance criteria in code and in executed
checks. The full suite is green and the new migrations apply, roll back and
re-apply cleanly on a fresh database. The observations at the end are residual
risks outside the owned findings, not blockers.

## What I ran

Environment: `/home/desterio/Documents/projects/hello`, no `.env`;
`SECRET_KEY=dev-only DEBUG=True` supplied inline. SQLite.

| Check | Command | Result |
| --- | --- | --- |
| Django checks | `manage.py check` | `System check identified no issues (0 silenced).` |
| Migration drift | `manage.py makemigrations --check --dry-run` | `No changes detected` |
| Fresh DB migrate | `DB_NAME=/tmp/opencode/verify-money.sqlite3 manage.py migrate` | all migrations applied, exit 0 |
| Rollback | `migrate payment 0007` then `migrate order 0002` | both unapplied cleanly (reversible) |
| Re-apply | `manage.py migrate` | both re-applied |
| Payment/order tests | `manage.py test payment order` | 49 tests, OK |
| Full backend suite | `manage.py test` | 119 tests, OK |
| Lint | `ruff check payment order listing/views.py` | `All checks passed!` |
| Format | `ruff format --check` | would reformat files, but untouched files (`core/models.py`, `user/views.py`, `listing/serializers.py`) also fail: repo-wide pre-existing, not introduced here |

### Fresh-DB schema check

Inspected with Django introspection and `PRAGMA` on
`/tmp/opencode/verify-money.sqlite3`:

- `Payment.property_paid_for` -> `PROTECT` (FK to `listing_property`,
  `NO ACTION` at the DB level).
- `PaymentIntent.property_paid_for` -> `PROTECT`.
- `Order.user` is a `ForeignKey` (`order_order.user_id`, indexed, not unique).
- `Payment.price` = decimal, `Transaction.amount` = decimal
  (`DecimalField(12, 2)`), `Transaction.date_paid` = `auto_now_add`
  (no `auto_now`).
- `OrderItem.property` is still `CASCADE` (see observations).

### Independent edge-case probes

Run in a throwaway test database via `/tmp/opencode/probe_money.py` (not added
to the repo), with `PAYMENT_PROVIDER=mpesa` where the payment path is
exercised. All passed:

1. **Late success after real expiry, with a newer active intent.** Expire an
   intent, create a new active intent for the same offer, post a valid success
   callback for the old one (confirm mocked true), then replay it. Result:
   exactly one `Payment`/`Transaction` for the old intent, old intent stays
   `failed` with the "Late successful payment recorded" reason, the new intent
   stays `processing`, replay returns 200 and does not double-record.
2. **Late success after expiry with no other active intent.** Intent becomes
   `succeeded`, reason cleared, one Payment.
3. **Double cancel (sequential).** First and second cancel both return 200;
   intent `cancelled`; constraint released. True concurrency cannot be
   exercised reliably on SQLite; the view uses `select_for_update()`.
4. **Delete a property that has only a failed intent.** `ProtectedError`
   raised, property and intent survive (API maps this to 409).
5. **12-digit amount.** `9999999999.99` round-trips through callback into
   `Payment.price` and `Transaction.amount`.
6. **Late success for a cancelled intent.** Still recorded (`succeeded`, one
   Payment), matching the documented design.
7. **Reconcile command with the provider disabled.** Skips provider calls,
   leaves the intent `processing`, creates no Payment.
8. **Reconcile command idempotency.** Two runs create exactly one
   Payment/Transaction.
9. **Checkout with an empty cart.** 400, no Order created.

## Code review of the critical invariants

- **B-01 / S-03.** `_expire_stale_intents` releases expired `pending`/
  `processing` intents before the active-intent lookup in
  `PaymentIntentView.create`. The callback no longer rejects on TTL: token,
  checkout/merchant identifiers and (for success) receipt/amount/phone are
  validated, `confirm()` authenticates success, and the result is applied under
  a fresh `select_for_update()` re-check. A success while the provider is
  disabled is kept `processing` with the payload recorded for reconciliation
  instead of being dropped. No code path sets `succeeded` without a prior
  positive `confirm()` (`record_successful_payment` has exactly two callers:
  `mpesa_callback` and the reconcile command, both after `confirm()`).
- **B-02 / S-04.** `Payment.property_paid_for` is `PROTECT`; the
  `PropertyDetailView.destroy` hunk catches `models.ProtectedError` and returns
  409. Tests cover both the blocked and the history-free delete.
- **B-05 / S-05.** Read the callback top to bottom: no `ATOMIC_REQUESTS` in
  settings; the `confirm()` HTTP call at `payment/views.py:341` happens before
  the `with transaction.atomic()` / `select_for_update()` block at line 351.
  All HTTP calls in `MpesaPaymentGateway` are inside the standalone
  `confirm()`/`start()` methods, never while a lock is held. Duplicate
  callbacks are serialized by the lock and the `succeeded` re-check; the suite
  covers sequential duplicates (true concurrency is not tested).
- **B-03 / B-11.** Checkout is inside `transaction.atomic()`, creates a new
  `Order` per checkout (`Order.user` is now `ForeignKey`), writes items with
  `OrderItem.objects.create()` (per-row slug), and deletes cart items only
  after the order is written. Tests cover unique slugs, preserved previous
  orders, rollback on forced `IntegrityError` (order gone, cart intact) and
  empty cart.
- **B-07.** URL ordering puts `order/cancel/<slug>/` before
  `order/<slug>/`; `cart/update/<slug>/` supplies the lookup; order item detail
  uses `lookup_field='id'`. Tests hit all three routes.
- **B-13 / B-14 / S-13.** `Transaction.date_paid` is `auto_now_add` (test
  edits the description and checks the timestamp). Money fields are
  `(12, 2)` on Payment/Transaction/order serializers; the callback stores
  `intent.amount` and compares `Decimal(str(metadata Amount))` to it exactly.
- **B-18 / S-06.** `MpesaCallbackThrottle` keys resolved tokens by callback
  token and unknown tokens by client IP with a separate scope; the 429 body is
  `{"ResultCode": 1, "ResultDesc": ...}` (tested, numeric ResultCode). The
  actual rate values and `NUM_PROXIES` live in settings (other workstream).
- **B-20.** `reconcile_payment_intents` expires stale intents, confirms
  unresolved ones outside transactions, and records idempotently; the cancel
  endpoint is owner-scoped (`get_object_or_404` on `user=request.user`), 409s
  on a succeeded/paid intent, and releases the active-intent constraint.
- **B-21.** The old "expired callback is rejected and stays processing" test
  was replaced by two tests asserting the fixed lifecycle (late success
  reconciled, expired failure marked failed). The expectation is correct, not a
  weakening: the genuine success is recorded and the failure is closed.
- **B-06 (payment test).** `test_uncertain_gateway_response_remains_reconcilable`
  patches the M-Pesa env vars and makes `Session.get` raise `requests.Timeout`,
  so it reaches `start()`'s `uncertain=True` branch for the right reason
  (previously it failed on missing configuration before the mocked session).
  It asserts 202, then a replay with the same key returns 200 with the same
  intent id and `Session.get` was called once (no second gateway call).
- **B-24.** `quantity = IntegerField(min_value=1)`; adding the same property
  merges into one line and sums quantity. Both tested.
- **B-35.** `cache.clear()` in the payment/order-related test set-ups (and
  `user/tests.py`, accounts-owned). Full suite passes with no throttle bleed.
- **B-45.** `payment/filters.py` is deleted and nothing references it
  (grepped the repo).
- **S-17.** `TransactionSerializer.payment` is read-only; the test verifies it
  never lands in `validated_data`.
- **S-35.** Configuration/gateway text is logged; the stored
  `failure_reason` and API detail are stable generic messages (test asserts no
  `MPESA` in the response detail).

## Residual observations (not owned findings, not blocking)

- `OrderItem.property` is still `CASCADE`, so deleting a property with no
  payment/offer history deletes its order items. Not part of B-02/S-04 (which
  targeted money records) and not changed by this workstream.
- `Transaction.payment` remains `CASCADE` and `Payment.user` remains
  `CASCADE`: deleting a Payment (or a user) would still remove ledger rows.
  No application code path deletes a Payment, but this is the deepest
  remaining cascade risk on money records.
- `payment_callback` is `60/minute` in settings (settings are another
  workstream's file). The throttle class is correct, but a single intent
  receiving more than 60 callbacks/minute would still be throttled.
- Duplicate-callback tests are sequential, not concurrent; SQLite makes
  threaded tests unreliable. The row lock is the concurrency guard.
- The reconcile command's `--dry-run` still performs `confirm()` network
  calls before deciding what it would write.
- Docs for the new lifecycle (cancel endpoint, reconcile command) are a known
  deferral; S-31 and B-40 are known deferrals.

## Not verifiable here

- Frontend build/lint/types and anything visual (no frontend changes in
  scope).
- Docker image builds.
