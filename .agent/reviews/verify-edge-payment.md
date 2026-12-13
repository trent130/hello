# Verify report - `edge-fix-payment`

- **Worktree:** `/home/desterio/.local/share/opencode/worktree/f82fd0/edge-fix-payment`
- **Branch:** `fix/edge-payment` (`820aba2 fix(payment): harden intent lifecycle, callbacks and ledger`) on base `ee15b51`
- **Reviewer:** independent subagent; did not write the changes
- **Date:** 2026-12-14
- **Verdict:** **FAIL** (2 findings; all other listed acceptance checks passed)

The acceptance behaviour holds in the ordinary paths, but the EP-60 fix has a
reproducible hole: a callback whose provider IDs the gateway **rejects** still
writes those IDs onto a no-ID intent, after which the genuine success callback
is rejected forever and the reconcile command cannot recover it. The OpenAPI
schema is also stale on the branch (`make schema-check` fails).

---

## Findings

### F1 - EP-60: a rejected callback poisons the intent's provider IDs, making the genuine success unrecoverable (Medium)

**Where:** `payment/views.py`, `mpesa_callback` - the success path persists
adopted IDs in the `not confirmed` branch:

```python
provider_id_fields = _store_callback_provider_ids(locked, callback)
...
if not confirmed:
    locked.failure_reason = "M-Pesa did not confirm the payment."
    locked.save(update_fields=["callback_payload", "failure_reason", *provider_id_fields, "updated_at"])
```

**Preconditions:** an intent left `processing` by an uncertain `start()` (no
`checkout_request_id` / `merchant_request_id`), and a callback that knows the
unguessable URL token (or a provider callback carrying mismatched IDs) with a
matching amount/phone/receipt. `confirm()` is what authenticates the IDs, and
it said **no**.

**Steps (harness: `/tmp/opencode/review_edge_payment.py`, check `EP-60sec`, run
against a throwaway DB with the gateway mocked):**

1. Create an accepted offer and POST an intent with `gateway.start()` raising
   `PaymentGatewayError(uncertain=True)` -> 202, intent `processing`, both IDs
   empty.
2. POST a success-shaped callback for that token with
   `CheckoutRequestID=ws_CO_BOGUS`, `MerchantRequestID=m_BOGUS`, the intent's
   amount and phone, and a receipt; mock `confirm()` to return `False`.
3. Observe the intent: `checkout_request_id == "ws_CO_BOGUS"`,
   `merchant_request_id == "m_BOGUS"` (response was 503, no Payment).
4. POST the genuine callback with the real
   `CheckoutRequestID=ws_CO_REAL` / `MerchantRequestID=m_REAL` (confirm returns
   `True` for the real ID).
5. Run `reconcile_payment_intents` with the same `confirm()` semantics.

**Expected:** the IDs from a callback the provider rejected are not stored as
authoritative (or a later, genuine callback can supersede them); the genuine
success is recoverable with no manual DB edit.

**Actual:**

```
bad callback=503; IDs stored after rejected callback=('ws_CO_BOGUS', 'm_BOGUS')
genuine callback=400 (confirm called with [])
reconcile stdout='Expired 0 stale payment intent(s).\nReconciled 0 payment intent(s).'
final status=processing; payments=0
```

The genuine callback is rejected by `_valid_callback_for_intent` (stored ID
mismatch), and reconcile keeps querying the bogus ID. Recovery needs a manual
DB edit. A callback whose `confirm()` **raises** has the same persistence
(harness `EP-60c`: `checkout='ws_CO_UNCERTAIN'` after a 503), although there
persistence is arguably needed for reconciliation - the `confirmed == False`
case is the clear defect because the provider explicitly rejected the IDs.

**Not a money-creation bug:** `confirm()` still gates the ledger write, and a
wrong `CheckoutRequestID` on an intent that already has IDs is correctly
rejected and not persisted (harness `EP-47`: 400, stored `ws_CO_REALID`, 0
payments).

---

### F2 - `make schema-check` fails: `docs/openapi.yaml` is stale (Low)

**Steps:**

```bash
cd /home/desterio/.local/share/opencode/worktree/f82fd0/edge-fix-payment
SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py spectacular --file /tmp/opencode/review-openapi.yaml
diff /tmp/opencode/review-openapi.yaml docs/openapi.yaml
```

**Expected:** no diff (`make schema-check` regenerates `docs/openapi.yaml` and
runs `git diff --exit-code`; the matrix requires it unchanged).

**Actual:** 11-line diff in two hunks:

1. `PaymentIntentCancelView` docstring (`payment/views.py`) changed to
   "...still processed by `mpesa_callback` and is flagged for review instead of
   being recorded as a second payment", but the committed schema still has the
   old description.
2. `Transaction.transaction_type` gains `allOf: [$ref TransactionTypeEnum]`
   plus `default: ''`. This is caused by the new `Transaction.Meta` unique
   constraint (verified: removing only that `Meta` from `payment/models.py`
   makes the hunk disappear; removing only the `save()` overrides keeps it).

At base `ee15b51` the generated schema matches `docs/openapi.yaml` exactly, so
this is introduced by the branch. `docs/openapi.yaml` is outside the
`payment/**` workstream scope, so the orchestrator needs to decide whether to
regenerate it or avoid the docstring/schema change.

---

## What passed (verified by execution)

Environment: shared venv `/home/desterio/Documents/projects/hello/.venv/bin/python`,
`SECRET_KEY=dev-only DEBUG=True`, throwaway SQLite DBs under `/tmp/opencode/`,
Safaricom gateway always mocked, no network calls.

| Check | Result |
| --- | --- |
| `git status` | clean working tree |
| `git diff ee15b51..fix/edge-payment --name-only` | only `payment/**` + `.agent/fixes/edge-fix-payment.md` |
| `manage.py check` | `System check identified no issues` |
| `makemigrations --check --dry-run` | `No changes detected` |
| `manage.py test payment` | 55 tests, OK |
| `manage.py test` (full) | 141 tests, OK |
| Migration 0010 on fresh DB | applies |
| `migrate payment 0009` -> `migrate payment 0010` | reverses cleanly and re-applies |
| `ruff check payment/` | `All checks passed!` |
| `ruff format --check` (8 changed files) | 8 files already formatted |
| `git diff --check` | no whitespace errors |

Independent harness (`/tmp/opencode/review_edge_payment.py`): **20/21 checks
passed**. Per acceptance item:

- **EP-36 / EP-35 (both orders):** A cancelled then B created, success A then
  B: A `cancelled`, `requires_review=True`, reason recorded, no Payment for A;
  B `succeeded`; exactly 1 Payment for the offer. Reverse order (B succeeds,
  then A's late success) also 1 Payment. Expiry variant (A expired, B created,
  A late success): A `failed` + review, 0 Payments before B succeeds, 1 after.
- **EP-60:** uncertain start (202, no IDs) then genuine success callback: 200,
  `succeeded`, IDs adopted (`ws_CO_LATE`/`m_LATE`), 1 Payment, `confirm()` was
  called with the adopted ID. Reconcile path: unconfirmed callback (503,
  payload kept) then `reconcile_payment_intents`: `Reconciled 1 payment
  intent(s)`, `succeeded`, 1 Payment. `confirm()` raising: 503, intent not
  succeeded, payload stored, no Payment.
- **EP-20/EP-21:** `start()` raising `RuntimeError` and returning `None`:
  503 (no 500), intent `failed` with a reason, retry with a new key is 201.
- **EP-74:** same receipt on two intents: first `succeeded`; second
  `requires_review=True`, `provider_reference=""`, reason
  "M-Pesa receipt already recorded...", 1 Payment total.
- **EI-01:** reused key with `null` and `[]` -> 400 both.
- **EP-71/72/75:** `Payment.save()` and `Transaction.save()` on persisted rows
  raise `ValidationError`; `date_paid`/`price` unchanged; duplicate
  `(payment, transaction_type)` raises `IntegrityError`; `get_or_create` on
  the existing rows returns them without creating; a second
  `record_successful_payment` is idempotent (1 Payment, 1 Transaction).
- **EA-06:** with the real `payment` rate (5/minute), five GETs all 200 and the
  following POST is 201.
- **EP-16 / EP-32 / EP-41 / EP-54 / EP-88:** 409 for a different phone on a new
  key; second cancel 409 with the message; non-UUID callback token -> JSON 404
  with `ResultCode: 1`; malformed retry for a succeeded intent -> 200;
  `--limit -1` -> `CommandError: --limit must be zero or greater.`
- **EP-47 (probe):** wrong `CheckoutRequestID` on an intent that already has
  one -> 400, stored ID unchanged, no Payment.
- **New tests fail on the old code:** extracted `ee15b51` to
  `/tmp/opencode/review-base-ee15b51`, copied the branch's `payment/tests.py`,
  ran `test_idempotency_replay_with_non_object_body_is_a_400` and
  `test_unexpected_gateway_exception_is_controlled_and_releases_offer`:
  3 errors - `AttributeError: 'NoneType'/'list' object has no attribute 'get'`
  and a 500 for the `RuntimeError`. They pass on the branch.
- **Test edits:** the diff only replaces
  `test_transaction_date_paid_is_immutable` with a stricter version (now also
  asserts `transaction_desc` and `Payment.price` cannot be saved) and adds
  tests; no assertion was weakened. The expired-callback lifecycle test
  (`test_late_success_callback_after_expiry_is_reconciled`) is unchanged and
  still asserts that a late success is verified and recorded.

## Observations (not blocking, no action requested by me)

- `requires_review` exceptions are visible only in the Django admin (the model
  is registered; the field is not in the API serializer). `reconcile_payment_intents`
  deliberately excludes them, so an ops human must clear the flag after a
  refund. The fix log documents this; there is no command or endpoint for it.
- `Payment.objects.filter(...).update(price=...)` still bypasses the new
  `save()` guard (verified: price changed to 2.00). Model-level immutability,
  not a DB trigger. Likewise an admin edit of a Payment/Transaction now raises
  `ValidationError` out of `save_model` (an admin 500 page rather than a form
  error).
- Refunds: no refund flow exists. Creating a refund `Transaction` (a new row)
  is still possible; updating an existing ledger row's status is now blocked.
- The migration note in the fix log is right: the new
  `unique_transaction_payment_type` constraint will fail on a production DB
  that already contains duplicates; those rows must be reviewed before deploy.

---

# Round 2

- **Worktree:** same, branch `fix/edge-payment`
- **Head:** `a75d287 fix(payment): only persist callback provider IDs after confirmation` on top of `820aba2`
- **Round 2 verdict:** **PASS** - F1 is fixed; F2 (stale `docs/openapi.yaml`) is handled in the main checkout after merge and was ignored here. This supersedes the round 1 verdict.

## Re-verification of F1 (EP-60 ID poisoning)

Same independent harness (`/tmp/opencode/review_edge_payment.py`) plus the repo
checks, freshly re-run against `a75d287`. The harness now also asserts the
follow-up genuine callback for the `confirm()`-raising case and the exact
Payment/Transaction counts. **21/21 checks passed.**

1. **Bogus callback, `confirm()` returns False:** no-ID intent -> callback with
   `ws_CO_BOGUS`/`m_BOGUS`, matching amount/phone/receipt -> 503.
   IDs stored on the intent: `('', '')` (were `('ws_CO_BOGUS', 'm_BOGUS')` in
   round 1). The sanitized payload is stored. A following genuine callback with
   `ws_CO_REAL` is accepted (200, `confirm()` called with `ws_CO_REAL`), the
   intent becomes `succeeded`, IDs `ws_CO_REAL`/`m_REAL` are persisted, and
   exactly 1 Payment + 1 Transaction exist.
2. **`confirm()` raising uncertain:** same setup, 503. IDs on the intent stay
   `('', '')`; the payload keeps `ws_CO_UNCERTAIN`/`m_UNCERTAIN`. The following
   genuine callback succeeds (200, `succeeded`, 1 Payment).
3. **Genuine success path:** uncertain `start()` -> 202 with no IDs; genuine
   callback -> 200, `succeeded`, `checkout_request_id=ws_CO_LATE`,
   `merchant_request_id=m_LATE`, exactly 1 Payment and 1 Transaction.
   The reconcile path still recovers an unconfirmed callback:
   `Reconciled 1 payment intent(s)`, `succeeded`, 1 Payment (the IDs are
   derived from the stored payload, not from the intent).
4. **No regressions:** EP-36 A-then-B, B-then-A and the expiry variant each
   end with exactly 1 Payment for the offer, A `cancelled`/`failed` with
   `requires_review` and a reason, and no Payment for A. EP-47 (wrong
   `CheckoutRequestID` on an intent that already has IDs) is still 400 with
   the stored ID unchanged and 0 Payments. EP-74, EI-01, EP-71/72/75, EA-06,
   EP-16/32/41/54/88 all still pass.
5. **Repo checks:** `manage.py check` clean; `makemigrations --check --dry-run`
   `No changes detected`; `manage.py test payment` **57 tests, OK**;
   `manage.py test` (full) **143 tests, OK**; `ruff check payment/`
   `All checks passed!`; `ruff format --check` on the changed Python files
   `8 files already formatted` (`payment/apps.py` is unformatted but is
   pre-existing and untouched by the branch).
6. **Scope:** `git status` clean; `git diff ee15b51..fix/edge-payment
   --name-only` is `payment/**` (9 files) plus `.agent/fixes/edge-fix-payment.md`.

**The new regression tests fail on the previous commit `820aba2`**, confirming
they encode the defect: extracting `820aba2` with the current `payment/tests.py`
and running the two new tests gives `AssertionError: 'ws_CO_BOGUS' != ''` for
both `test_rejected_callback_ids_do_not_poison_an_intent_without_ids` and
`test_uncertain_confirmation_ids_do_not_poison_an_intent_without_ids`; both pass
on `a75d287`.

No new findings in round 2.
