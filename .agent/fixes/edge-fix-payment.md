# Fix log - edge cases: payments

Workstream: `edge-fix-payment` (`.agent/reviews/EDGE-CASES.md`, WT-PAYMENT).
Scope: `payment/**` only. Branch `fix/edge-payment`, worktree
`/home/desterio/.local/share/opencode/worktree/f82fd0/edge-fix-payment`.

## Status per finding

| ID | Status | What changed |
| --- | --- | --- |
| EP-36 | fixed | `record_successful_payment` never writes a second `Payment` for one offer. A genuine late success that cannot own the offer's single slot (intent cancelled, another attempt active or already succeeded, or a `Payment` already exists for the offer) is stored as an exception: `requires_review=True`, a reason in `failure_reason`, the sanitized payload kept, and **no** `Payment`/`Transaction`. The DB partial unique constraint on the active intent is the final backstop; an `IntegrityError` rolls the partial ledger write back and flags review. Regression tests cover A-then-B and B-then-A, plus the expiry variant. |
| EP-60 | fixed | A callback for an intent without provider IDs is now matched by the unguessable URL token plus the provider payload: `CheckoutRequestID`/`MerchantRequestID` are validated when the intent has them and adopted **in memory** when it does not, so `confirm()` can query them. They are persisted on the intent only after confirmation succeeds; a rejected or uncertain confirmation stores the sanitized payload but leaves the intent's IDs untouched (round 2). `PaymentGatewayError` can carry `provider_data`, and the create view persists any IDs read before a failure. `reconcile_payment_intents` considers intents whose stored success payload carries the IDs even when `checkout_request_id` was empty, and derives the IDs from that payload before querying M-Pesa. A genuine success is recoverable without manual DB edits. |
| EP-20 | fixed | An unexpected exception from `gateway.start()` is caught broadly: the intent is marked `failed` with a generic reason, the offer is released, and the API returns a controlled 503 (never 500). A retry with a new key starts a new attempt. |
| EP-21 | fixed | A `None`/malformed gateway result (non-dict or missing checkout id) is handled the same way: `failed` with a reason and a controlled 503 instead of a `TypeError` 500. |
| EP-35 | fixed | Cancel is final for ledgering. The cancel response now carries a `detail` saying the M-Pesa push cannot be revoked and a late success may still arrive and be reviewed for refund. A late success after cancel keeps the intent `cancelled`, sets `requires_review`, and writes no ledger row. |
| EP-74 | fixed | The receipt is checked before any `Payment` is written; a receipt already recorded on another intent is a review exception, not a silently un-referenced second `Payment`. The existing partial unique constraint on non-empty `provider_reference` remains the DB backstop, and the callback catches the constraint race via the ledger savepoint. |
| EI-01 | fixed | `POST /payment/intents/` with a reused `Idempotency-Key` and a JSON `null`/array body now returns 400 `Invalid request body.` instead of `AttributeError` at `request.data.get`. |
| EP-16 | fixed | A new idempotency key for the same offer with a different phone number now returns 409 (cancel first) instead of silently returning the old intent with the old phone. Same phone still returns 200. |
| EP-32 | fixed | A second cancel of an already-cancelled intent returns 409 with `This payment attempt was already cancelled.` (cancel of a failed intent stays the documented 200 no-op). |
| EP-41 | fixed | The callback route accepts a string token; a non-UUID token returns the M-Pesa-shaped JSON 404 (`ResultCode: 1`). The callback throttle validates the token before querying, so it cannot raise `ValidationError`. |
| EP-54 | fixed | A succeeded intent is looked up and answered with 200 before the callback body is parsed, so a malformed provider retry for a final intent is accepted instead of 400 forever. |
| EP-71 | fixed | `Transaction.save()` refuses updates to persisted rows (`ValidationError`) - `date_paid` can no longer be rewritten. |
| EP-72 | fixed | `Payment.save()` refuses updates to persisted rows (`ValidationError`) - price and every other ledger field are immutable. |
| EP-75 | fixed | New DB constraint `unique_transaction_payment_type` on `Transaction(payment, transaction_type)` backs the `get_or_create` idempotency. |
| EP-88 | fixed | `reconcile_payment_intents --limit -1` raises a clean `CommandError` (`--limit must be zero or greater.`) instead of an unhandled `ValueError`. |
| EA-06 | fixed | `PaymentIntentView.get_throttles()` returns no throttles for safe methods, so listing intents no longer consumes the 5/minute `payment` write budget. The cancel view (a write) now declares `throttle_scope = "payment"`. |
| EP-61 | documented | Four concurrent identical callbacks on SQLite can answer `database is locked` 500s; the ledger still stays (1 Payment, 1 Transaction) and the `unique_transaction_payment_type` constraint is now an additional backstop. On PostgreSQL `select_for_update()` serializes the intent row. Accepted as a SQLite concurrency limitation, not papered over. |
| EP-96 | documented | Offer accept races are SQLite-only (`select_for_update` is a no-op there); PostgreSQL serializes on the property row. `listing/**` is outside this workstream's scope. |
| EP-97 | documented | Withdraw-vs-accept races are SQLite-only; on PostgreSQL the offer row lock serializes them. `listing/**` is out of scope. |
| EP-95 | documented | Offer expiry stays lazy (list views) by design; the accept path independently refuses expired offers, so this is cosmetic/ops. `listing/**` is out of scope. |
| EP-34 | documented | Cancelling a `failed` intent remains a 200 no-op (status stays `failed`); a `cancelled` intent is the only "already cancelled" 409 case. |
| EP-53 | documented | A success callback after a failure callback still flips the intent to `succeeded` and replaces the stored payload. The success is the authoritative provider outcome, and the intent keeps no separate audit trail of the earlier failure; `callback_payload` is sanitized and only the last provider result is stored. |

## Round 2 - reviewer finding EP-60

The independent reviewer found that a success-shaped callback with **bogus**
provider IDs (`ws_CO_BOGUS`, `m_BOGUS`) for an intent that had none still
persisted those IDs when `confirm()` rejected the callback (503). The genuine
callback with the real IDs was then rejected with 400 forever and reconcile
kept querying the bogus ID.

Fix: callback IDs are adopted on the intent **in memory only** until
`confirm()` returns True. The rejected and uncertain-confirmation branches,
the failure-callback branch and the provider-disabled branch now store the
sanitized payload without touching `checkout_request_id`/`merchant_request_id`.
The success branch adopts them immediately before `record_successful_payment`.
Reconcile still recovers a genuine unconfirmed callback by deriving the IDs
from its stored payload. Regression tests: `confirm()` returns False and
`confirm()` raises uncertain, each followed by a genuine callback that
succeeds.

## Semantics chosen

- **Cancel is final for the ledger, not for the provider.** M-Pesa has no STK
  cancel API. A cancelled intent that later receives a genuine success is
  flagged (`requires_review`) with the payload and reason, and no money row is
  written. Ops refunds or records it by hand.
- **One successful `Payment` per offer.** The intent that owns the active slot
  gets the ledger rows; every other genuine success becomes a review exception.
  This also covers the reverse delivery order (B succeeded before A's late
  success).
- **`requires_review`** is a new model field (admin-visible, not exposed in the
  API serializer to avoid an OpenAPI change). The reconcile command excludes
  review rows so it does not loop on them; a human clears the flag after
  resolving the refund.
- **Uncertain gateway start stays `processing`** (202) so a possible push is
  reconcilable; an unexpected exception or malformed result is `failed` (503)
  so the offer is released. Either way a late genuine callback can still
  complete the payment.

## Migrations created

- `payment/migrations/0010_paymentintent_requires_review_and_more.py`
  - `PaymentIntent.requires_review` (BooleanField, default False)
  - `Transaction` unique constraint `unique_transaction_payment_type`

No already-applied migration was edited. Note for deployment: the Transaction
constraint will fail to apply if a production database already holds duplicate
`(payment, transaction_type)` rows; they must be reviewed before deploying.

## Tests added / updated

`payment/tests.py` (36 -> 57 tests):

- intent create: non-object replay body 400 (EI-01); unexpected gateway
  exception and `None` result are controlled 503 and release the offer
  (EP-20/EP-21); uncertain error persists partial provider IDs; new key with a
  different phone is 409 (EP-16); reads do not consume the payment write
  throttle (EA-06)
- cancel: second cancel 409 and the cancel response notice (EP-32); late
  success after cancel is reviewed with no ledger (EP-35)
- double payment: cancel + retry, A-then-B and B-then-A (EP-36); expiry +
  retry late success (EP-36 expiry variant)
- callback: no-ID intent completed from the callback payload (EP-60);
  no-ID intent recovered by the reconcile command after an unconfirmed
  callback (EP-60); rejected and uncertain callback IDs are not persisted on a
  no-ID intent, and a following genuine callback succeeds (EP-60 round 2);
  shared receipt is reviewed, not a second payment (EP-74); non-UUID token
  JSON 404 (EP-41); succeeded intent accepts a malformed retry (EP-54)
- ledger: `Payment`/`Transaction` update refusal (EP-71/EP-72); duplicate
  `(payment, transaction_type)` raises `IntegrityError` (EP-75)
- reconcile: negative `--limit` raises `CommandError` (EP-88)

## Verification

Run in the worktree with the shared venv and inline development settings:

```
$ SECRET_KEY=dev-only DEBUG=True .../python manage.py check
System check identified no issues (0 silenced).

$ SECRET_KEY=dev-only DEBUG=True .../python manage.py makemigrations --check --dry-run
No changes detected

$ SECRET_KEY=dev-only DEBUG=True .../python manage.py test payment
Ran 57 tests ... OK

$ SECRET_KEY=dev-only DEBUG=True .../python manage.py test
Ran 143 tests ... OK

$ ruff check .
All checks passed!
```

Harness: `/tmp/opencode/edge_payments.py` was copied to
`/tmp/opencode/edge_payments_fixed.py`, pointed at this worktree and a throwaway
DB, with the static severity labels for EP-36/EP-60/EP-71/EP-72/EP-75 replaced by
real pass/fail checks (the original script always labels those findings, fixed or
not). The run completed with `findings=75 held=60 harness_errors=0`; notably:

```
EP-36  held  Two successful payments for one offer
       actual: A status=cancelled review=True has_payment=False; B status=succeeded has_payment=True; Payments for A+B=1
EP-60  held  Callback for an uncertain-start intent (no provider ids)
       actual: 200; status=succeeded; checkout id stored=True; payload stored=True; ledger=(1, 1)
EP-35  actual: callback 200; status=cancelled; ledger=(0, 0)
EP-71  held  date_paid is immutable (save refused with=ValidationError)
EP-72  held  Payment rows are mutable (save refused with=ValidationError)
EP-75  held  Transaction duplicates are only prevented in code
```

The remaining harness labels are static strings in the original script (for
example EP-20 is always printed as `medium`); their printed `actual` lines show
the fixed behaviour (503/`failed`/201 retry, 409 for EP-16/EP-32, JSON 404 for
EP-41, 200 for EP-54, `CommandError` for EP-88).
