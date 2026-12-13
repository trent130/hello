# Fix log - edge review: authentication, authorization and session handling

**Workstream:** `edge-fix-auth` (WT-AUTH)
**Date:** 2026-12-14
**Base:** `ee15b51`
**Files:** `user/**`, `main/settings.py`, `.env.example` (new settings only),
`.agent/fixes/edge-fix-auth.md`.

## Findings

### Fixed

| ID | What changed |
| --- | --- |
| **EA-01** (Low) | Logout now revokes the access token as well as blacklisting the refresh token: `denylist_access_token()` stores the token's `jti` in the cache until its own `exp`, and `CookieJWTAuthentication` treats a denylisted token as unauthenticated. `user/authentication.py`, `user/views.py` (`logout_view`). |
| **EA-02** (Low) | `CookieJWTAuthentication` catches `InvalidToken` for the access cookie and returns `None` (anonymous) instead of failing the request. Login, refresh, register, logout and public reads proceed with a stale/corrupt/expired cookie; protected views still return 401 through their permissions. CSRF is now checked after the cookie validates (an invalid cookie carries no authority; the unauthenticated views check CSRF themselves). |
| **EA-03** (Low) | `CustomUserManager.normalize_email` lowercases the whole address (not just the domain), and registration rejects a case variant of an existing email through a field-keyed `email` error. Login looks the stored spelling up with `email__iexact` before `authenticate()`, so legacy mixed-case rows still log in and the unknown-email dummy-hash timing is preserved. |
| **EA-04** (Medium) | Password reset and change password, end to end (backend): `POST /user/api/v1/auth/password/reset/` (always 200, identical body for known/unknown/inactive email, mail only for an active user with a usable password, throttled `password_reset` 5/hour), `POST /user/api/v1/auth/password/reset/confirm/` (Django `default_token_generator`, `uid` + `token` + `new_password`; the token dies on first use because the password hash changes, and after `PASSWORD_RESET_TIMEOUT`), `POST /user/api/v1/auth/password/change/` (authenticated, requires `current_password`, reuses `AUTH_PASSWORD_VALIDATORS`). The e-mail goes through the configured `EMAIL_BACKEND` and links to `FRONTEND_URL/reset-password?uid=...&token=...`; a backend failure is logged, never surfaced (no existence oracle). New settings: `FRONTEND_URL`, `PASSWORD_RESET_TIMEOUT` (default 3600 s) in `main/settings.py` and `.env.example`. |
| **EA-05** (Low) | `MAX_PASSWORD_LENGTH = 128` on the registration, reset-confirm and change-password fields (field error under `password`/`new_password`). Login intentionally stays uncapped so accounts created before the limit can still sign in and reset. |
| **EI-03** (Medium) | The staff review endpoint validates the body with `ProviderApplicationReviewSerializer` (`status` choice, optional `review_notes`) instead of `request.data.get(...)`. JSON `null`, arrays, list-valued `status` and unknown statuses are now 400 with field-keyed errors; the application is not modified. |

### Deferred

| ID | Status | Reason |
| --- | --- | --- |
| **EA-04** (email verification half) | Deferred | Verification needs a persisted confirmation state, an enforcement policy (block login? only provider actions?) and UI pages, none of which exist; shipping it half-way would change registration/login for every user without a contract. Password reset now covers the recovery half. The remaining risk - someone registering a victim's address before they do - needs verification plus a "claim an unverified address" rule. Recommended follow-up: an `EmailVerification` token model, a verify endpoint, and a policy decision from the operator. |
| **EA-03** (database-level uniqueness) | Documented | The case-insensitive duplicate check is application-level; two concurrent registrations with different case could still race past it. A `UniqueConstraint(Lower("email"))` needs existing case-variant duplicates cleaned/merged first (the review found such rows can exist), which is a data-migration decision, not a safe blind migration. |

### Not in this workstream

- **EA-06** (payment throttle shared by reads and writes) is fixed by WT-PAYMENT (`payment/**`).

## Follow-up outside this scope

- `docs/openapi.yaml` is now stale: the three password endpoints appear in the
  regenerated schema (`make schema`). `docs/**` is outside this workstream's
  file scope, so the docs workstream must regenerate it before `make verify`.

## Verification

Run in the worktree with the shared venv and `SECRET_KEY=dev-only DEBUG=True`:

| Check | Result |
| --- | --- |
| `manage.py check` | System check identified no issues |
| `manage.py makemigrations --check --dry-run` | No changes detected (no model fields changed) |
| `manage.py test user` | 46 tests OK (22 pre-existing + 24 new) |
| `manage.py test` (full suite) | 146 tests OK |
| `ruff check user main/settings.py` | All checks passed |
| `ruff format --check user main/settings.py` | 11 files already formatted |

New regression tests (`user/tests.py`): `AccessTokenRevocationTest` (access
cookie rejected after logout), `StaleAccessCookieTest` (corrupt/expired access
cookie on login, refresh, register, logout, public read; 401 on a protected
read), `EmailCaseInsensitivityTest` (registration normalizes and rejects case
variants, login accepts case variants including a legacy mixed-case row),
`PasswordLengthTest` (129 rejected, 128 accepted), `PasswordResetApiTest`
(unknown/inactive email gets the same 200 and no mail, single-use token, token
expiry, weak password rejected, malformed uid is 400, old password stops
working after reset, change requires the current password and enforces
validators) and the `ProviderApplicationApiTest` non-object/invalid-body case.
