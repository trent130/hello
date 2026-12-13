# Adversarial edge-case review: payments, offers and ledger

- **Date:** 2026-12-13
- **Scope:** `payment` (intent lifecycle, M-Pesa callback, ledger, reconcile command)
  and the `listing.PropertyOffer` state machine.
- **Method:** standalone harness (`/tmp/opencode/edge_payments.py`) against a
  throwaway SQLite DB (`/tmp/opencode/edge-payments.sqlite3`), Django 6.1.4,
  `APIClient`, the Safaricom gateway fully mocked
  (`payment.views.get_payment_gateway` / the reconcile command's gateway).
  Raw results: `/tmp/opencode/edge-findings.json`. No repository source was
  modified.
- **Coverage:** 75 checks: 55 held up, 20 findings (2 High, 4 Medium,
  11 Low, 3 Info).

## Environment caveat: SQLite vs PostgreSQL

The local database is SQLite, where Django's `select_for_update()` is a no-op.
Every concurrency result marked **SQLite-only** below is therefore a statement
about SQLite deployments (development, and any production deployment still on
SQLite), not necessarily about PostgreSQL, whose row locks should serialize the
same requests. The harness could not exercise the PostgreSQL path. Concurrency
was run with 2-4 threads, each with its own DB connection (WAL mode).

## Summary

| ID | Sev | Area | Scenario | Bottom line |
| --- | --- | --- | --- | --- |
| EP-36 | **High** | cancel / ledger | Cancel A, create B, late success for both | **Double payment for one offer**: 2 Payments; A is `failed` but has a Payment |
| EP-60 | **High** | callback / reconcile | Uncertain gateway start leaves no provider IDs, then a success callback | Callback rejected, not stored, excluded from reconcile: **intent unrecoverable** |
| EP-20 | Medium | intent create | Gateway raises an unexpected exception | 500, intent stuck `pending` with no reason; blocks the offer 24h |
| EP-21 | Medium | intent create | Gateway returns `None`/malformed result | 500, intent stuck `pending`, no checkout id |
| EP-35 | Medium | cancel | Late success callback after cancel | Cancelled intent flips to `succeeded` and money is recorded |
| EP-74 | Medium | ledger | Same M-Pesa receipt on two intents | 2 Payments; second intent silently loses the receipt reference |
| EP-16 | Low | intent create | New key, same offer, different phone | 200 returns the old intent with the old phone |
| EP-32 | Low | cancel | Cancel twice | Second call is a 200 no-op |
| EP-41 | Low | callback | Non-UUID token | HTML 404 instead of M-Pesa-shaped JSON |
| EP-54 | Low | callback | Malformed body for a succeeded intent | 400 forever; the succeeded short-circuit is after body parsing |
| EP-61 | Low (SQLite-only) | callback | 4 concurrent identical successes | 3x500 `database is locked`; ledger stayed (1 Payment, 1 Transaction) |
| EP-71 | Low | ledger | `date_paid` rewritten and saved | Timestamp changed: the ledger is not immutable |
| EP-72 | Low | ledger | `Payment.price` rewritten and saved | Price changed: the ledger is not immutable |
| EP-75 | Low | ledger | Transaction uniqueness | No DB constraint on `(payment, transaction_type)` |
| EP-88 | Low | reconcile | `--limit -1` | Unhandled `ValueError` traceback |
| EP-96 | Low (SQLite-only) | offer | Two accepts for one property concurrently | 200 + 500 `database is locked`; one accepted offer |
| EP-97 | Low (SQLite-only) | offer | Withdraw races accept | 200 + 500 `database is locked`; final row is whichever won |
| EP-34 | Info | cancel | Cancel a failed intent | 200 no-op |
| EP-53 | Info | callback | Success after a failure callback | Flips to `succeeded`; the failure payload is overwritten |
| EP-95 | Info | offer | Offer expiry | Lazy only (list views); no background job |

## High findings

### EP-36 - Double payment for one offer after cancel + late success

- **Severity:** High
- **Endpoint / scenario:** `POST /payment/intents/`,
  `POST /payment/intents/<uuid>/cancel/`, `POST /payment/callback/mpesa/<token>/`
- **Exact steps:**
  1. Accepted offer owned by the seeker.
  2. Create intent A (processing, with `checkout_request_id` /
     `merchant_request_id`).
  3. Cancel A: `200`, A becomes `cancelled`.
  4. Create intent B for the same offer with a new Idempotency-Key: `201`.
  5. Deliver a genuine success callback for A (valid token/ids/amount/phone,
     `confirm()=True`).
  6. Deliver a genuine success callback for B.
- **Expected:** one payable attempt per offer. If a late success arrives while
  another attempt is active, the money must be flagged for refund/ops - and a
  Payment must never sit under a `failed` intent without an obvious marker.
- **Actual:** A = `failed` **with a Payment**, B = `succeeded` with a Payment,
  `Payment.objects.filter(payment_intent__in=[A, B]).count() == 2`.
- **Impact:** the seeker can be charged twice for one property. There is no
  refund path and no duplicate-offer guard. The `failed` status of A makes the
  first payment easy to miss in support tooling. The same sequence works when
  A expires (`callback_expires_at`) instead of being cancelled.

### EP-60 - Intent from an uncertain gateway start is unrecoverable

- **Severity:** High
- **Endpoint / scenario:** intent create with an uncertain gateway error, then
  the M-Pesa callback and `reconcile_payment_intents`.
- **Exact steps:**
  1. `get_payment_gateway().start()` raises `PaymentGatewayError(uncertain=True)`
     (for example a read timeout after Safaricom already accepted the STK push).
     The view stores `processing` but has **no** `checkout_request_id` /
     `merchant_request_id`.
  2. The customer pays, and Safaricom posts a success callback to the token
     with valid `CheckoutRequestID`/`MerchantRequestID`/amount/phone/receipt.
- **Expected:** the callback is authenticated by the unguessable token and the
  provider payload, so it should at least be stored for reconciliation.
- **Actual:** `400 {"ResultCode": 1, "ResultDesc": "Callback did not match payment intent"}`.
  `callback_payload` is empty. The reconcile candidate query requires
  `checkout_request_id__gt=""`, so the intent is never selected
  (`selected by reconcile=False`), and `MpesaPaymentGateway.confirm()` returns
  `False` when there is no checkout id. Ledger stays empty; the intent is
  eventually expired to `failed`.
- **Impact:** a real customer payment can be lost with no automatic recovery -
  only manual DB intervention. This is the worst kind of stuck intent:
  unrecoverable.

## Medium findings

### EP-20 - Unexpected gateway exception: 500 and a dangling pending intent

- **Severity:** Medium
- **Endpoint:** `POST /payment/intents/`
- **Steps:** mocked `gateway.start()` raises `RuntimeError` (any non-
  `PaymentGatewayError`).
- **Expected:** no 500; the intent should be marked uncertain/failed with a
  generic reason (503/202), as for a `PaymentGatewayError`.
- **Actual:** `500`. The intent is left `pending`, with no `failure_reason` and
  no provider IDs. A retry with a **new key** returns `200` with that same
  active intent (no new STK push).
- **Impact:** the offer is blocked until the 24h TTL or a manual cancel; the
  seeker sees a broken retry. If the gateway had actually started the push, the
  payment falls into the EP-60 hole.

### EP-21 - Malformed/None gateway result: 500 and a dangling pending intent

- **Severity:** Medium
- **Endpoint:** `POST /payment/intents/`
- **Steps:** mocked `gateway.start()` returns `None`.
- **Expected:** treat a malformed provider result as uncertain (202) and record
  a reason.
- **Actual:** `500` (`TypeError` on `provider_result["status"]`), intent
  `pending`, `checkout_request_id=''`.
- **Impact:** same as EP-20.

### EP-35 - Cancel is not final: a late success callback flips it to succeeded

- **Severity:** Medium (design risk)
- **Endpoint:** `POST /payment/intents/<uuid>/cancel/` + callback
- **Steps:** cancel a processing intent (`200 cancelled`), then deliver a valid
  success callback.
- **Expected:** the cancel response should be a guarantee, or the API must say
  it is only a local closure. At minimum the status should not silently become
  `succeeded` with money recorded.
- **Actual:** callback `200`; intent `succeeded`; ledger (1 Payment, 1
  Transaction).
- **Impact:** documented in the cancel docstring, but the response semantics
  mislead clients/support. It is the first half of EP-36.

### EP-74 - One M-Pesa receipt recorded on two intents

- **Severity:** Medium (reachability is low: requires a duplicate/misrouted
  provider callback; not attacker-reachable without the callback token)
- **Endpoint:** callback
- **Steps:** two intents for the same seeker; success callbacks carrying the
  same `MpesaReceiptNumber`.
- **Expected:** the receipt should be unique across money records; the second
  intent should be rejected or flagged, never silently ledgered without a
  reference.
- **Actual:** both intents `succeeded`; 2 Payments; intent 3
  `provider_reference='SHARED...'`, intent 4 `provider_reference=''` (the
  `receipt_is_available` check silently skips the assignment).
- **Impact:** reconciliation and refunds cannot reliably match the second
  payment to a provider receipt. If the callback is duplicated across intents,
  the ledger records money twice for one receipt.

## Low / Info findings

- **EP-16 (Low) - different phone, same active intent.** A new key for the same
  offer but another phone returns `200` with the old intent and old phone. The
  caller may tell the user to expect an STK push on the new number.
- **EP-32 (Low) - cancel twice.** Second cancel returns `200` although nothing
  changed; a 409 (or documented idempotency) would be clearer.
- **EP-41 (Low) - malformed token.** `/payment/callback/mpesa/not-a-uuid/`
  returns Django's HTML 404, not the M-Pesa-shaped JSON used for unknown UUID
  tokens. A provider retry loop sees a non-JSON error.
- **EP-54 (Low) - malformed body for a succeeded intent.** Body validation runs
  before the `succeeded` short-circuit, so a malformed provider retry gets `400`
  forever even though the intent is final.
- **EP-61 (Low, SQLite-only) - concurrent identical callbacks.** Four threads
  delivered the same valid callback: HTTP `[500, 500, 500, 200]`, all
  `database is locked`; the ledger stayed exactly (1 Payment, 1 Transaction).
  On PostgreSQL the intent row lock should serialize them, but `Transaction`
  `get_or_create` has no DB uniqueness backstop.
- **EP-71 (Low) - `date_paid` is mutable.** Assigning an older value and calling
  `save()` persisted it (`auto_now_add` only sets on insert). The documented
  immutable ledger is not enforced.
- **EP-72 (Low) - Payment rows are mutable.** `payment.price = 1.00; save()`
  succeeded. Any ORM caller/admin can rewrite financial history.
- **EP-75 (Low) - Transaction uniqueness is code-only.** No unique constraint
  on `(payment, transaction_type)`; `get_or_create` is a SELECT-then-INSERT.
- **EP-88 (Low) - negative `--limit`.** `reconcile_payment_intents --limit -1`
  raises an unhandled `ValueError: Negative indexing is not supported`.
- **EP-96 (Low, SQLite-only) - concurrent accepts.** Two threads accepted two offers of the same property: every round was `[500, 200]` (`database is locked`), exactly one accepted offer. No double acceptance was observed, but SQLite answered one caller with a 500; PostgreSQL should serialize on the property row. There is no DB constraint as a final backstop.
- **EP-97 (Low, SQLite-only) - withdraw races accept.** One run: withdraw `200 withdrawn`, accept `500`; another: accept `200 accepted`, withdraw `500`. The final row is consistent with the winner, but one caller gets a 500. The harness auto-tagged this Medium because a response disagreed with the final row; it is downgraded here because it is SQLite-only.
- **EP-34 (Info) - cancel a failed intent.** `200` no-op, status stays
  `failed`.
- **EP-53 (Info) - success after failure.** A success callback delivered after
  a `ResultCode=1` callback flips the intent to `succeeded` and records the
  payment; the earlier failure payload is overwritten (no audit trail).
- **EP-95 (Info) - lazy offer expiry.** Expired submitted offers stay
  `submitted` in the DB until a list view runs `expire_property_offers`. The
  accept path independently refuses expired offers, so this is cosmetic/ops.

## Additional observations from the code (not part of the 75 checks)

- `PaymentIntentCancelView` has no `throttle_scope = "payment"`, although
  `docs/payments.md` says payment writes use the `payment` scope. Cancel is a
  write POST and is only covered by the default user throttle.
- `_phones_match` compares the last 9 digits, so any two numbers sharing those
  digits match (e.g. a different country code). Intentional for
  `0712...` vs `254712...`, but it also accepts unrelated 9-digit numbers.
- `reconcile_payment_intents --dry-run` still calls M-Pesa `confirm()` and
  prints "Reconciled 1 payment intent(s)" (it means "would reconcile"). No DB
  writes were observed, which is the important invariant.

## Every 500 observed

| ID | Where | Cause | State after |
| --- | --- | --- | --- |
| EP-20 | intent create | unexpected `RuntimeError` from `gateway.start()` | intent `pending`, no reason, offer blocked |
| EP-21 | intent create | `gateway.start()` returned `None` | intent `pending`, no checkout id |
| EP-61 | callback x3 of 4 | SQLite `database is locked` (concurrent writes) | ledger still (1,1), intent succeeded |
| EP-73 | callback (forced) | `Transaction.get_or_create` raised (atomicity test) | **no** partial Payment, intent processing - rollback worked |
| EP-96 | offer accept x1 per round | SQLite `database is locked` | one accepted offer |
| EP-97 | withdraw or accept x1 | SQLite `database is locked` | final row = winner |

No unique-constraint violation leaked as a 500: the `(user, idempotency_key)`
and one-active-intent-per-offer races were handled (`201/200`, 409), and the
`provider_reference` collision is silently skipped rather than raised (EP-74).
The only 500s are the two unguarded gateway-result cases and SQLite lock
contention.

## Double payment / stuck intent summary

- **Double payment:** EP-36 (definite, two Payments for one offer). EP-74 is a
  second Payment for one provider receipt (not necessarily a double charge).
- **Stuck unrecoverable:** EP-60 (no callback storage, no reconcile candidate,
  no confirm possible).
- **Stuck but recoverable:** EP-20/EP-21 (pending, no provider ids) - the owner
  can cancel, or the TTL expires it; a retry before that returns the same dead
  intent.

## Held up (55)

Behaviour that matched the documented invariant, grouped by area.

### intent-create (20)

- **EP-01** another seeker's accepted offer - 404, no intent
- **EP-02** submitted offer - 400, no intent, no gateway call
- **EP-03** rejected offer - 400, no intent, no gateway call
- **EP-04** expired offer - 400, no intent, no gateway call
- **EP-05** fractional KES amount - 400, no intent, no gateway call
- **EP-06** missing phone - 400
- **EP-07** non-numeric phone - 400
- **EP-08** too-short phone - 400
- **EP-09** missing Idempotency-Key - 400
- **EP-10** key length: 129 chars -> 400; 128 chars -> 201
- **EP-11** replay same key/payload - 201 then 200, same id, 1 row
- **EP-12** replay same key with another offer/phone - 409 both
- **EP-13** same key, different user - allowed (per-user scope)
- **EP-14** second intent while active - 200 with the existing intent
- **EP-15** retry after TTL - stale becomes `failed`, new intent 201
- **EP-17** `PAYMENT_PROVIDER=disabled` - 503, intent `failed`, no config leak
- **EP-18** definite gateway error - 503, `failed`, offer released
- **EP-19** uncertain gateway error - 202, `processing`, reconcilable
- **EP-22** concurrent same-key creates - `[201, 200]`, 1 row
- **EP-23** concurrent different-key creates - `[201, 200]`, 1 row

### intent-cancel (3)

- **EP-30** owner cancel - 200 cancelled, new intent allowed afterwards
- **EP-31** other user cancel - 404, unchanged
- **EP-33** cancel succeeded intent - 409, payment untouched

### callback (17)

- **EP-40** unknown token - 404 M-Pesa-shaped JSON
- **EP-42** success after callback TTL - still verified and recorded
- **EP-43** malformed bodies (list, no stkCallback, non-dict, invalid JSON) - 400, unchanged
- **EP-44** oversized body - 413, unchanged
- **EP-45** missing ResultCode - 400, unchanged
- **EP-46** non-zero ResultCode - 200, `failed`, no ledger
- **EP-47** wrong CheckoutRequestID - 400, no ledger
- **EP-48** wrong MerchantRequestID - 400, no ledger
- **EP-49** wrong amount - 400, no ledger
- **EP-50** wrong phone - 400, no ledger
- **EP-51** missing receipt - 400, no ledger
- **EP-52** duplicate success - 200/200, exactly 1 Payment + 1 Transaction
- **EP-55** `confirm()` False - 503, no ledger, later retry succeeds
- **EP-56** `confirm()` uncertain - 503, payload kept, reconcilable
- **EP-57** `confirm()` definite error - 503, intent kept
- **EP-58** success while provider disabled - 503, payload kept, reconcile records it
- **EP-59** SQL-ish and unicode receipts - stored safely, table intact

### ledger (2)

- **EP-70** exact Decimal amounts (1000.00 at intent, Payment and Transaction)
- **EP-73** forced ledger write failure - 500 but **no** orphan Payment (atomic rollback)

### reconcile (8)

- **EP-80** `--dry-run` - no DB writes (still queries M-Pesa)
- **EP-81** provider disabled - expires stale intents, no gateway call
- **EP-82** run twice - first records, second reconciles 0, no duplicates
- **EP-83** `--limit 1` - one gateway query, one reconciliation
- **EP-84** stuck processing + confirm - recorded and succeeded
- **EP-85** confirm False - expired becomes `failed`, live stays `processing`
- **EP-86** expired pending - `failed` ("Payment attempt expired.")
- **EP-87** failed intent carrying a success payload - payment recorded

### offer (5)

- **EP-90** accept twice - 200 then 409
- **EP-91** withdraw after accept - 409
- **EP-92** another approved provider accepts - 404
- **EP-93** accept expired offer - 409 and marked `expired`
- **EP-94** accept a second offer for an accepted property - 409, one accepted offer

## Reproduction

```bash
cd /home/desterio/Documents/projects/hello
.venv/bin/python /tmp/opencode/edge_payments.py
# raw results: /tmp/opencode/edge-findings.json
```

The harness deletes and recreates `/tmp/opencode/edge-payments.sqlite3` on
every run and never touches the repository database. The two untracked
`frontend/e2e/*.spec.ts` files present in the working tree were not created or
modified by this review.
