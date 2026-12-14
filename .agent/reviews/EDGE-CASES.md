# Edge-case campaign - consolidated findings

Four adversarial passes on 2026-12-14, each in an isolated environment
(throwaway DBs under `/tmp/opencode`, mocked payment gateway, no repo data
touched). Detailed reports: `.agent/reviews/edge-{payments,auth,api-input,frontend}.md`.

| Pass | Checks | Findings | Report |
| --- | --- | --- | --- |
| Payments & offers | 75 | 20 (2 High, 4 Med, 11 Low, 3 Info) | `edge-payments.md` |
| Auth & authz | 212 | 6 (1 Med, 5 Low) | `edge-auth.md` |
| API input abuse | 671 requests | 12 (3 Med, 6 Low, 3 Info) | `edge-api-input.md` |
| Frontend runtime | 13 routes + probes | 8 (1 High, 3 Med, 4 Low) | `edge-frontend.md` |

## Fix workstreams (one git worktree each)

### WT-PAYMENT - `payment/**`

Acceptance: every listed case is either fixed with a regression test or
documented as accepted with a reason. The ledger can never double-record a
payment for one offer, an intent is never unrecoverable, and a 500 is never
returned for gateway misbehavior.

- **High:** EP-36 (double payment after cancel/expiry + late success), EP-60
  (uncertain `start()` leaves no provider IDs -> success callback rejected and
  reconcile skips it).
- **Medium:** EP-20/EP-21 (unexpected gateway exception / malformed result ->
  500, intent stuck `pending`), EP-35 (cancel is not final), EP-74 (same M-Pesa
  receipt recorded on two intents), EI-01 (idempotency replay with `null`/array
  body -> 500).
- **Low:** EP-16 (new key, same offer, different phone returns old intent),
  EP-32 (cancel twice), EP-41 (non-UUID callback token -> HTML 404), EP-54
  (malformed body for a succeeded intent), EP-71/EP-72/EP-75 (ledger not
  immutable at the model/DB level), EP-88 (`--limit -1` traceback), EA-06
  (payment throttle shared by reads and writes).
- **Document, don't force-fix:** EP-61/EP-96/EP-97 (SQLite `database is locked`
  under concurrency; verify on PostgreSQL or document), EP-95 (lazy offer
  expiry), EP-34/EP-53 (info: decide and document the state semantics).
- Constraint: no `main/settings.py` edits (WT-AUTH owns it). `payment/**` only.

### WT-AUTH - `user/**`, `main/settings.py`, `.env.example`

Acceptance: account recovery exists and is tested; an invalid access cookie
never locks a client out of login/refresh/register/logout/public reads.

- **Medium:** EA-04 (no password reset / email verification / change-password
  flow), EI-03 (staff review endpoint 500 on `null`/array body).
- **Low:** EA-01 (access token survives logout), EA-02 (stale access cookie ->
  401 everywhere), EA-03 (email local-part case sensitivity), EA-05 (no max
  password length).
- EA-06 is fixed in WT-PAYMENT (it owns `payment/views.py`); do not touch it.
- Scope note: EA-04 is the largest item - implement password reset + change
  password end to end (backend endpoints, token expiry, no account
  enumeration, console/SMTP email through the configured backend, minimal
  frontend is out of scope here and goes to WT-FRONTEND if needed). Email
  verification may be deferred with a written reason.

### WT-LISTING - `listing/**`, `core/**`

Acceptance: no endpoint returns 500 for any JSON body shape; stored numeric
fields respect their DB ranges.

- **Medium:** EI-02 (moderation 500 on `null`/array/list-valued status).
- **Low:** EI-04 (60k search -> SQLite error 500), EI-06 (`bedrooms=99999`),
  EI-07 (negative bathrooms), EI-08 (staff 404 on unpublished detail), EI-09
  (`HEAD /health/` -> 405).
- **Info decisions:** EI-10 (unbounded FCM `registration_id`), EI-11 (provider
  can write `status`), EI-12 (404 exposes model names). Fix EI-10; for EI-11
  propose the least-surprising rule and document it; EI-12 is optional.
- **Document, don't force-fix:** EI-05 (slashless POST 500/301 is Django
  `APPEND_SLASH` behavior; a settings-level fix would conflict with WT-AUTH's
  ownership of settings - note the recommended 308 middleware for a later
  change).
- Constraint: no `main/settings.py` edits.

### WT-FRONTEND - `frontend/**`

Acceptance: `safeRedirectPath` rejects every scheme-relative variant; no page
overflows horizontally at 320/375/768/1440; long unbroken content wraps.

- **High:** EF-01 (open redirect via `/\evil.example`).
- **Medium:** EF-02 (320px header overflow), EF-03 (768px footer overflow),
  EF-04 (unbreakable provider content stretches offers to 7241px).
- **Low:** EF-05 (long title expands card), EF-06 (`text-subtle` fails WCAG AA
  in both themes), EF-07 (detail error state has no heading/back/retry), EF-08
  (list error double period + raw backend text, no retry).
- Verify with Playwright at the named widths; add a regression spec for the
  redirect and the overflow cases.

## Decisions needed from the operator

- **Payment semantics for cancel vs late success** (EP-35/EP-36): either
  cancel is final and a late success becomes a "needs refund/review" record,
  or cancel keeps the intent open until the TTL and the client is told so.
  The fixer will implement "cancel is final; late success is recorded as a
  review-required exception, never as a second successful Payment".
- **EI-11 provider-writable `status`**: proposed rule - providers may only set
  draft/pending states; sold/rented/archived is staff-only.

## Accepted / not fixable here

- SQLite concurrency lock errors (EP-61/96/97) are a database limitation;
  PostgreSQL is the production target and should serialize with row locks.
  Documented rather than papered over.
- EI-05 slashless POST is framework behavior; documented with a recommended
  follow-up.

## Outcome

All four workstreams passed the fix-review loop (auth and payment needed a
second round) and were merged:

| Workstream | Verdict | Merge |
| --- | --- | --- |
| `fix/edge-listing` | PASS (round 1) | `16ccd3c` |
| `fix/edge-auth` | PASS (round 2: Bearer denylist gap, session revocation, throttle split) | `c443614` |
| `fix/edge-payment` | PASS (round 2: rejected callbacks no longer poison provider IDs) | `897cd57` |
| `fix/edge-frontend` | PASS (round 1) | `8caded2` |

Integrated verification after the merges: backend `check`, migration drift,
ruff, OpenAPI schema and **181 tests OK at 85% coverage** (ratchet 80);
frontend typecheck, lint, **29 unit tests and 15/15 Playwright** (clean `.next`,
no dev server). The OpenAPI schema and generated client types were regenerated.

Residuals after the follow-up pass (`4108f51`): the `?city=` search crash is
closed (all `icontains` filters length-bounded); a `sold` listing can no longer
be reopened by its provider (staff only); the access-token denylist is now
DB-backed and survives a cache flush; `manage.py email_duplicates` reports
case-variant email conflicts and normalizes only unambiguous addresses
`--normalize` (the DB unique constraint waits for a clean report).

Still open, non-blocking: password-reset timing (the known-email path sends
mail synchronously; the proper fix is queued/outbox delivery), inactive-user
cookie handling, and the EF-05/1440px/contrast e2e coverage gap.
