# Verify: `edge-fix-auth` workstream (WT-AUTH)

**Date:** 2026-12-14
**Reviewer:** independent subagent (did not write these changes)
**Worktree:** `/home/desterio/.local/share/opencode/worktree/f82fd0/edge-fix-auth`, branch `fix/edge-auth`, commit `e336896` on base `ee15b51`
**Scope:** `user/**`, `main/settings.py`, `.env.example`, `.agent/fixes/edge-fix-auth.md`
**Owned findings:** EA-01, EA-02, EA-03, EA-04, EA-05, EI-03
**Verdict: FAIL** - EA-01 is only fixed for the cookie path; the same access token still
authenticates through the documented `Authorization: Bearer` path after logout. Every
other specified acceptance reproduction passed.

I did not modify the worktree (`git status`: clean before and after). Probes ran
against a throwaway SQLite DB (`/tmp/opencode/review-auth.sqlite3`) with the shared venv.
The only repository file written is this report.

---

## 1. Scope check

`git diff ee15b51..fix/edge-auth --stat` (9 files, +710/-15):

```
.agent/fixes/edge-fix-auth.md |  61 +++++++
.env.example                  |   4 +
main/settings.py              |   5 +
user/authentication.py        |  37 ++++-
user/models.py                |   5 +
user/serializers.py           | 108 +++++++++++-
user/tests.py                 | 374 ++++++++++++++++++++++++++++++++++++++++++
user/urls.py                  |  15 ++
user/views.py                 | 116 ++++++++++++-
```

Every changed file is inside the workstream scope. No migration changed
(`makemigrations --check` is clean; the model change is a manager method only).
`docs/openapi.yaml` was not touched - see section 7.

## 2. Baseline checks

| Check | Command | Result |
| --- | --- | --- |
| Django checks | `manage.py check` | PASS - `System check identified no issues (0 silenced).` |
| Migration drift | `manage.py makemigrations --check --dry-run` | PASS - `No changes detected` |
| User tests | `manage.py test user` | PASS - `Ran 46 tests ... OK` |
| Full suite | `manage.py test` | PASS - `Ran 146 tests ... OK` |
| Lint (changed Python files) | `ruff check user/*.py main/settings.py` | PASS - `All checks passed!` |
| Format (changed Python files) | `ruff format --check ...` | PASS - 7 files already formatted |

Environment for all commands: `SECRET_KEY=dev-only DEBUG=True
DB_NAME=/tmp/opencode/review-auth.sqlite3`, shared venv
`/home/desterio/Documents/projects/hello/.venv/bin/python`.

## 3. Test edits

`git diff ee15b51..fix/edge-auth -- user/tests.py` removes nothing (the only `-` line is
the `--- a/user/tests.py` header). Every hunk adds tests; no existing assertion was
weakened. The new tests assert real behaviour (revocation, stale-cookie tolerance,
case-insensitive login/registration, max length, reset single-use/expiry/validators,
change-password current-password requirement, non-object review bodies), and each
would fail on the base commit because the fixed code path did not exist there.

## 4. Reproduced acceptance criteria

All probes were executed independently with `APIClient` against the fixed tree
(59-check script plus follow-up probes; throttling disabled except in the throttle test).

| ID | Reproduction | Expected | Actual | Result |
| --- | --- | --- | --- | --- |
| EA-01 | login, capture `realestate_access`, `POST /user/logout/`, replay cookie on `/user/api/v1/auth/me/` | 401 | 401 | PASS (cookie path) |
| EA-02 | corrupt (`not-a-jwt`), expired and wrong-key access cookie against login / refresh / register / logout / `GET /api/v1/listings/` | not 401 | 200 / 200 / 201 / 200 / 200 for each cookie type | PASS |
| EA-02 | same bad cookies on `/user/api/v1/auth/me/` | 401 | 401 | PASS |
| EA-02 | corrupt access cookie + valid refresh cookie, refresh without CSRF header | 403 (no CSRF bypass) | 403 | PASS |
| EA-03 | register `User@Example.COM`, then login `USER@example.com` | 200, stored lowercase | 200, stored `user@example.com` | PASS |
| EA-03 | register `user@EXAMPLE.com` after `user@example.com` exists | 400 on `email` | 400 `{"email": [...]}` | PASS |
| EA-03 | legacy mixed-case DB row, login lowercase | 200 | 200 | PASS |
| EA-04 | reset request known vs unknown email | identical status/body, mail only for known | identical 200 body, 1 mail vs 0 | PASS |
| EA-04 | reset request for inactive user | 200, no mail | 200, no mail | PASS |
| EA-04 | token from e-mail: confirm once | 200, password changed | 200 | PASS |
| EA-04 | replay the same token | 400 `token` | 400 `token` | PASS |
| EA-04 | token with `PASSWORD_RESET_TIMEOUT=-1` | 400, password unchanged | 400, unchanged | PASS |
| EA-04 | weak new password | 400 `new_password` | 400 `new_password` | PASS |
| EA-04 | old password after reset / new password | old 400, new 200 | 400 / 200 | PASS |
| EA-04 | token with another user's uid | 400 | 400 | PASS |
| EA-04 | 6 reset requests in a row | 5x200 then 429 | 5x200 then 429 | PASS |
| EA-04 | change password: wrong current | 400 `current_password`, password unchanged | 400, unchanged | PASS |
| EA-04 | change password: weak new / valid new | 400 `new_password` / 200 | 400 / 200 | PASS |
| EA-05 | register with 10,000-char password / 129 chars / 128 chars | 400 / 400 / 201 | 400 / 400 / 201 | PASS |
| EI-03 | staff `PATCH .../review/` with `null`, `[]`, `{"status": ["approved"]}`, `{"status": "bogus"}`, `{"review_notes": null}` | 400 each, application unchanged | 400 each, still `pending` | PASS |
| EI-03 | staff `PATCH` with `{"status": "approved", "review_notes": "ok"}` | 200, application + applicant updated | 200, promoted | PASS |

## 5. Blocking finding

### F-1 - EA-01 is incomplete: a logged-out access token still authenticates as `Bearer`

The denylist is only consulted in the cookie branch of
`CookieJWTAuthentication.authenticate`; when an `Authorization` header is present the
method returns `super().authenticate(request)` before the check
(`user/authentication.py:33-51`). Bearer auth is a documented supported path
(`docs/api.md:19`, `docs/architecture.md:35`), so the revocation added for EA-01 can be
bypassed with the same token.

**Steps (throwaway DB, APIClient):**

1. `POST /user/api/v1/auth/login/` with valid credentials (cookie flow).
2. Read the `realestate_access` cookie value.
3. `POST /user/logout/` -> 200.
4. `GET /user/api/v1/auth/me/` with `Authorization: Bearer <that value>`.

**Expected:** 401 (the access token was revoked by logout).
**Actual:** 200 with the authenticated user's profile.
(Using the token as a cookie in step 4 returns 401, so only the header path is affected.)

A related corollary: `POST /user/logout/` with only a Bearer header (no cookie) denylists
nothing, since `raw_access` is read from the cookie only.

## 6. Observations (reproduced, not blocking)

- **Denylist durability.** The entry is keyed by `jti` (`auth:access-denylist:<jti>`) with
  a TTL equal to the token's remaining life (measured 299 s of a 5-minute token) - both
  correct. After `cache.clear()` (or a Redis restart/flush) the entry is gone and the
  logged-out access cookie works again until `exp`. Inherent to a cache-based denylist;
  the window is <= 5 minutes.
- **EA-02 residual for inactive/deleted users.** A correctly signed access cookie whose
  user is inactive or deleted still returns 401 on login/refresh/register/logout/public
  reads: `get_user()` raises `AuthenticationFailed`, which the new `except InvalidToken`
  does not catch. Narrower than the original EA-02 and arguably correct for protected
  endpoints, but the login lockout is the same UX class. Repro: log in, deactivate the
  user, keep the cookie, `POST .../login/` -> 401.
- **No session revocation on password reset/change.** `CHECK_REVOKE_TOKEN` is not set, so
  tokens issued before the change stay valid. Repro: log in, capture the refresh cookie,
  reset the password through the new flow, then refresh with the old cookie -> 200.
- **Timing side channel on reset.** Status and body are identical, but a known address
  takes measurably longer than an unknown one (12.9 ms vs 7.3 ms per request with the
  locmem backend, 15 iterations, same process). With SMTP the gap grows with the
  network round-trip. Message-based enumeration is closed; timing is not.
- **Legacy case-variant duplicate rows.** `LoginSerializer` resolves the stored spelling
  with `email__iexact...first()`; with two existing rows for one mailbox only the chosen
  row's password works (probe: 200/400). The DB-level uniqueness constraint is
  documented as deferred in the fix log.
- **Shared throttle scope.** `password_reset` (5/hour) applies to both the request and
  the confirm endpoint, so failed confirmations consume the request budget from the same
  IP.
- **Reset endpoints and CSRF.** `/password/reset/` and `/password/reset/confirm/` do not
  call `enforce_csrf` (they need no cookie authority; the token in the body is the
  credential). Impact is limited to unsolicited reset e-mails, already throttled.
- **`FRONTEND_URL` default.** If not configured in production, reset links point at
  `http://localhost:3000`. It is documented in `.env.example`, but the default is a
  deployment footgun, not a safe production value.
- **Public API only.** The production code uses documented APIs (`CsrfViewMiddleware.process_view`,
  `get_validated_token`, `AccessToken`, `cache`, `SAFE_METHODS`); no private attribute is touched.

## 7. Follow-up outside this workstream (not fixed)

`docs/openapi.yaml` is stale: the regenerated schema
(`manage.py spectacular --file /tmp/opencode/schema.yaml`) contains
`/user/api/v1/auth/password/change/`, `/password/reset/` and `/password/reset/confirm/`,
while the committed `docs/openapi.yaml` contains none of them. The main checkout must
regenerate it (`make schema`) after merge, before `make verify`.

## 8. Verification environment

- Shared venv: `/home/desterio/Documents/projects/hello/.venv/bin/python`
- Throwaway DB: `/tmp/opencode/review-auth.sqlite3`
- Probe script: `/tmp/opencode/review_auth_probe.py` (not part of the repository)
- The main checkout was not modified; the worktree was left clean.

---

# Round 2

**Date:** 2026-12-14 (same day, re-verification)
**Commit under review:** `1d947b0` "fix(auth): reject revoked access tokens on the Bearer path" on top of `e336896`, base `ee15b51`
**Round-2 verdict: PASS** - F-1 is fixed and verified by execution; nothing regressed.

Round 2 supersedes the round-1 FAIL for F-1. The round-1 observations that were not
owned findings (cache-flush denylist durability, inactive/deleted-user cookie, reset
timing, legacy duplicate rows) are unchanged and still tracked there.

## R2-1. Scope

`git diff e336896..1d947b0 --stat` (5 files, +99/-7): `user/authentication.py`,
`user/views.py`, `user/tests.py`, `main/settings.py`, `.agent/fixes/edge-fix-auth.md`.
The whole branch (`git diff ee15b51..fix/edge-auth --name-status`) is still the same
9 allowed files (7 Python/settings plus `.env.example` and the fix log); `git status`
is clean. `user/tests.py` again only gains tests (no removed assertion).

## R2-2. F-1 re-verified by execution

Probe script `/tmp/opencode/review_auth_round2.py` (29 checks, all passed), throwaway DB
`/tmp/opencode/review-auth2.sqlite3`, shared venv.

| Check | Expected | Actual | Result |
| --- | --- | --- | --- |
| `GET /user/api/v1/auth/me/` with `Bearer <access>` before logout | 200 | 200 | PASS |
| logout, then the same token as `Bearer` | 401 | 401 `{"detail": "Token has been revoked."}` | PASS |
| another user's non-revoked Bearer token after the first user's logout | 200 | 200 | PASS |
| revoked token as cookie | 401 | 401 | PASS |
| valid Bearer token on an unsafe authenticated endpoint (`POST /user/api/v1/provider/applications/`) | 201 | 201 | PASS |

**Fail-closed interaction with the second auth class.** `DEFAULT_AUTHENTICATION_CLASSES`
is `(CookieJWTAuthentication, JWTAuthentication)`. Calling the plain
`JWTAuthentication` directly with the revoked Bearer token returns the user
(`r2-a@example.com`), i.e. if the first class returned `None` the chain would
authenticate the revoked token. With the fix the first class raises
`AuthenticationFailed`, so the chain returns 401 and the second class is never
consulted. The choice is correct and does not affect valid Bearer tokens (checked
above) or the cookie path.

## R2-3. Refresh-token revocation after reset / change

| Check | Expected | Actual | Result |
| --- | --- | --- | --- |
| refresh with session 1's pre-reset cookie after reset | 401 | 401 | PASS |
| refresh with session 2's pre-reset cookie after reset (all sessions) | 401 | 401 | PASS |
| refresh with a rotated (post-rotation) cookie after reset | 401 | 401 | PASS |
| refresh with session's pre-change cookie after change password | 401 | 401 | PASS |
| another user's refresh cookie after the first user's reset | 200 | 200 | PASS |
| new login + refresh after reset | 200 | 200 | PASS |
| documented limitation: pre-reset access token on `/me/` before expiry | 200 | 200 | PASS |

The access-token limitation is documented in the fix log (stateless access tokens,
<= 5 minutes). `revoke_refresh_tokens` blacklists every `OutstandingToken` of the user,
so other devices are logged out as intended.

## R2-4. Throttle split

`PasswordResetRequestView.throttle_scope == "password_reset"` and
`PasswordResetConfirmView.throttle_scope == "password_reset_confirm"` (both configured,
confirm at 10/hour). Behaviour with the real rates:

- request bucket: 5 x 200 then 429; a confirm with the token from the last e-mail still returns 200.
- confirm bucket: 10 x 400 (invalid token) then 429; the request endpoint still returns 200.

## R2-5. Regression re-check (round-1 PASS areas)

Corrupt access cookie (`not-a-jwt`): login 200, refresh 200, logout 200, public listing
read 200, protected `/me/` 401. No regression. The new Bearer behaviour does not change
the cookie tolerance (an *invalid* header token still raises 401, as before; only the
cookie path treats invalid tokens as anonymous).

## R2-6. Round-2 baseline checks

| Check | Command | Result |
| --- | --- | --- |
| Django checks | `manage.py check` | PASS - no issues |
| Migration drift | `manage.py makemigrations --check --dry-run` | PASS - `No changes detected` |
| User tests | `manage.py test user` | PASS - `Ran 51 tests ... OK` |
| Full suite | `manage.py test` | PASS - `Ran 151 tests ... OK` |
| Lint | `ruff check` on changed Python files | PASS - `All checks passed!` |
| Format | `ruff format --check` on changed Python files | PASS - 7 files already formatted |

Environment as in round 1 (`SECRET_KEY=dev-only DEBUG=True`, DB under `/tmp/opencode`,
shared venv). The worktree was left clean; the only repository file written is this report.

