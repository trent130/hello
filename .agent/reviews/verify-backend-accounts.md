# Verify: `fix-backend-accounts` workstream

**Date:** 2026-12-12
**Reviewer:** independent subagent (did not write these changes)
**Scope:** `user/**`, `listing/**` (except `PropertyDetailView.destroy`), `core/**`,
`main/settings.py`, `main/urls.py`, `.env.example` additions; the three new
migrations `user/0008`, `listing/0008`, `core/0002`.
**Verdict: FAIL** - one owned acceptance criterion (B-38) is not met. Every other
item in the acceptance list passed verification (details below).

The frontend changes in the working tree (concurrent `fix-frontend` workstream)
and the `payment/`/`order/` changes (finished money workstream) were not reviewed.

---

## 1. Baseline checks

| Check | Command | Result |
| --- | --- | --- |
| Git status | `git status --short` | Starts with many modified/untracked files from all concurrent workstreams; scoped files are `user/`, `listing/`, `core/`, `main/settings.py`, `main/urls.py`, `.env.example`, plus the three new migrations |
| Django checks | `SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py check` | PASS - `System check identified no issues (0 silenced).` (exit 0) |
| Migration drift | `... makemigrations --check --dry-run` | PASS - `No changes detected` (exit 0) |
| Python lint | `.venv/bin/ruff check user listing core main/settings.py main/urls.py` | PASS - `All checks passed!` |

`ruff format --check` would reformat the changed files, but it also reformats
untouched files (`manage.py`, `main/wsgi.py`, `payment/models.py`): the backend was
never ruff-formatted (single-quote style throughout). Pre-existing project-wide
style debt, not a regression; `make lint` does not run the formatter.

## 2. Migrations

Fresh DB (`DB_NAME=/tmp/opencode/verify-accounts.sqlite3`): `manage.py migrate`
applies the full history including `user.0008`, `listing.0008` and `core.0002`
cleanly (exit 0).

`user.0008` dedupe probe (migrated to head, reversed to `user 0007`, seeded
duplicates, re-applied forward):

| Row | Before | After 0008 |
| --- | --- | --- |
| `Owner` (same user) | pk 1 phone ...0001, pk 2 phone ...0002 | keeps **pk 1**, deletes pk 2 |
| `Agent` (same user) | pk 1 phone ...0003, pk 2 phone ...0004 | keeps **pk 1**, deletes pk 2 |
| `Client` (same user) | pk 1 phone ...0005, pk 2 phone ...0006 | keeps **pk 1**, deletes pk 2 |
| `ProviderApplication` | pending pk 1 "first", pending pk 2 "second", approved pk 3 | keeps **pending pk 1** + approved pk 3, deletes pending pk 2 |

- Keeps the **lowest PK**, does **not** reassign dependent rows (an `Agent`'s M2M
  listings or an `Owner.properties` target on the discarded row are lost; the
  discarded application's message/organization are lost).
- Reverse migration (`migrate user 0007`) succeeds and re-applying succeeds; the
  `RunPython` reverse is `noop`, so deleted rows are not restored (schema only).
- No-duplicate case: with exactly one `Owner`/`Agent`/`Client`, all rows are
  preserved with their phone numbers after 0008.
- Caveat, not a blocker: the deletion is silent (no log of discarded PKs) and is
  inherently lossy for users who legitimately had several profile rows (e.g. one
  `Owner` row per owned property). Take a backup before running this in production.

## 3. Test suites

| Check | Command | Result |
| --- | --- | --- |
| Targeted | `manage.py test user listing core` | PASS - `Ran 70 tests ... OK` |
| Full | `manage.py test` | PASS - `Ran 119 tests ... OK` |

## 4. Independent behavioural probes (`/tmp/opencode/verify_probe.py`, temp DB)

35/35 probes passed. Each one is an API call against a migrated throwaway DB,
not the workstream's own tests.

| Item | Probe | Result |
| --- | --- | --- |
| B-15/S-02 | anon `GET /api/v1/listings/` | `owners[0].phone_number = null` |
| B-15 | owner `GET /user/profile/owner/` | returns own `+254700999888` |
| B-15 | staff listing payload | sees `+254700999888` |
| B-15 | other authenticated user | `phone_number = null` |
| B-16/S-07 | admin change/add form fields | `ReadOnlyPasswordHashField`; add form has `password1`/`password2`, no raw `password` |
| B-16 | superuser GET `/admin/user/customuser/<pk>/change/` and `/add/` | both 200 |
| B-17/S-11 | 5 provider-application GETs, then POST | `[200,200,200,200,200]`, POST 201 |
| B-17/S-11 | `REST_FRAMEWORK['NUM_PROXIES']` | present (`None` by default, `2` when set) |
| B-25 | duplicate pending application via ORM | `IntegrityError` (DB constraint) |
| B-08 | agent/client/owner profile with no row | all 404, never 500 |
| B-08 | duplicate `Tenant` row for one user | `IntegrityError` |
| B-09 | agent profile | nested `user.username = provider` |
| B-09 | `AppointmentSerializer()` | instantiates |
| B-10/B-06 | weak password registration | 400 `{'password': ['This password is too common.']}` |
| B-10 | duplicate-email registration | 400 `{'email': ['custom user with this email already exists.']}` |
| B-06 | valid registration | 201, user + `Tenant` created |
| B-23 | favorite POST twice | 201 then 200, exactly one row |
| B-26 | tenant GET with no row | 404, row count unchanged (0 before/after) |
| B-28/S-20 | PNG header declaring 20000x20000 | serializer invalid, `image` error (400 path), not an exception |
| B-31/S-18 | cookie login, then POST without CSRF header | 403 |
| B-31/S-18 | same POST with `X-CSRFToken` | 400 (validation reached, not CSRF-rejected) |
| B-31/S-18 | valid token + `Origin: https://evil.example.com` | 403 |
| B-33/S-10 | `Set-Cookie` paths | refresh `/user/api/v1/auth/refresh/`, access `/` |
| B-36/S-14 | other user's notification GET/DELETE | 404/404, row survives |
| B-36 | `POST /api/v1/notifications/read/` | 200 `{'detail': ...}` object |
| B-36 | verification error | `{'detail': ...}` |
| B-38/A-07 | `POST /create/device/` on migrated DB | 201 (row stored) |
| S-22 | same user repeats, other user uses same token | 200 idempotent; other user 400 generic; one row total |
| B-04 | provider offer PATCH with only `provider_response` | 200, response persisted, status unchanged |

A valid PNG still passes `ImageSerializer` and is renamed to `upload.png`; a
decompression bomb is rejected.

## 5. Settings / production matrix

| Probe | Result |
| --- | --- |
| `DEBUG=False CACHE_URL= manage.py check` | FAILS as intended with `core.E001` (exit 1) |
| `DEBUG=True CACHE_URL= manage.py check` | PASS (exit 0) |
| `DEBUG=False CACHE_URL=redis://localhost:6379/0` | PASS except intended `core.W001` proxy/TLS warning |
| `DEBUG=False USE_X_FORWARDED_PROTO=True` + Redis URL | no warnings at all |
| `DEBUG=False ALLOWED_HOSTS='*'` | `ImproperlyConfigured` (exit 1); `DEBUG=True` accepts `*` |
| `DEBUG=False SECRET_KEY=short` | `ImproperlyConfigured` (min 32 chars) |
| `NUM_PROXIES=2` / `NUM_PROXIES=abc` | `2` in DRF settings / `ImproperlyConfigured` |
| `JWT_SIGNING_KEY` unset / set | equals `SECRET_KEY` / overrides `SIMPLE_JWT['SIGNING_KEY']` |
| `EMAIL_BACKEND` default, `DEBUG=False` / `True` | SMTP / console |
| Renderer classes, `DEBUG=False` / `True` | JSON only / JSON + browsable |
| Cookie flags, `DEBUG=False` | auth/session/csrf `Secure=True`, session `HttpOnly=True`, all `SameSite=Lax` |
| Media route, `DEBUG=True` | `/media/...` resolves to `django.views.static.serve`; real GET returns 200 with file bytes |
| Media route, `DEBUG=False` | `Resolver404` (not mounted) |
| S3 branch | media route only added when `settings.DEBUG and not settings.USE_S3` (code inspection) |

## 6. Removed code / layout

- `grep` finds no references to `listing.viewset`, `listing.forms`, `PaymentAdmin`,
  `TransactionAdmin`; the files `listing/viewset.py`, `listing/forms.py`,
  `listing/drf.txt`, `user/npm.txt`, `user/permissions.py` are deleted.
- `core_timestampedmodel` is absent from the migrated DB (`core%` tables: `[]`);
  `TimeStampedModel._meta.abstract` is True and `core.0002` drops the table.
- `/api-auth/login/` now 404s; `main/urls.py` no longer includes
  `rest_framework.urls`. The only `_check_token` mention left is a docstring.
- `apps.is_installed('frontend')` is False; `fcm_django` is installed and migrated.
- `listing/models.py` slug generation uses `secrets.choice` (bandit B311 source gone).

## 7. Findings

### V1 - B-38 is not fixed: no FCM push is ever sent, and the device feature was not removed

**Where:** `listing/views.py:460-480`, `listing/serializers.py:139-152`, no
`send_message`/Firebase call anywhere in the backend.

**Steps:** register an FCM device (`POST /create/device/`), then have a seeker send
an inquiry or an offer to that device's owner.

**Expected** (B-38 acceptance in `.agent/reviews/backend.md`): "a new inquiry sends
an FCM push in a test, or the dead device feature is removed".

**Actual:** the inquiry/offer paths create a `Notification` row and send email
only. `grep -rn "send_message|messaging|firebase"` over the backend returns
nothing outside the device registration serializer/view. The fix log marks B-38
as fixed while stating "No push is sent yet ... delivery remains open", and
`main/settings.py` comments that delivery is not wired. B-38 was not listed among
the declared partials/deferrals.

Note: the A-07 half of the combined item is fully done - `fcm_django` is
installed and migrated and `/create/device/` works against a migrated DB with
tests, which satisfies A-07's acceptance ("covered by a passing test against a
migrated test DB, or removed").

## 8. Notes (non-blocking)

- **S-19 documented decision** is as described: duplicate email/username still
  produce field-scoped errors (accepted UX tradeoff). The new password validation
  does not add enumeration - it performs no DB lookup - and returns only password
  policy messages.
- **B-19 `TESTING` guard:** `core.E001` is skipped when `'test' in sys.argv`. It
  works for `manage.py test`/`python -m django test` (what this repo uses) but is
  runner-dependent; a different test runner would hit `core.E001` in the suite.
- **S-27 "no code change":** the working tree actually changes
  `SECURE_HSTS_INCLUDE_SUBDOMAINS`/`SECURE_HSTS_PRELOAD` defaults from `not DEBUG`
  to `False`. That matches the review's stated intent, but it is an undeclared
  production-default change (attribution across concurrent workstreams is not
  provable from the shared tree).
- **Deferred halves are honestly still open:** `PaymentIntentView` still has
  `throttle_scope = 'payment'` and `order/serializers.py` still accepts every
  `Property` in the cart - both were declared as out-of-scope halves and are not
  claimed as fixed.
- **Not verifiable here:** the admin UI and any visual rendering in a browser.
  I verified the admin pages return 200 and inspected the form fields
  programmatically instead.
