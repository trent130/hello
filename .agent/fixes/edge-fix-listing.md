# Fix log - edge API input review (listing / core slice)

**Workstream:** `edge-fix-listing`
**Source review:** `.agent/reviews/edge-api-input.md` (2026-12-13/14)
**Date:** 2026-12-14
**Branch:** `fix/edge-listing`
**Files:** `listing/**`, `core/**`, this log. `main/settings.py`, `user/**`,
`payment/**`, `order/**`, `frontend/**`, docs and requirements were out of scope.

`EDGE-CASES.md` (WT-LISTING section) was not present in either checkout, so the
findings were taken from the review report itself.

## Findings

| ID | Status | What changed / reason |
| --- | --- | --- |
| **EI-02** | Fixed | New `PropertyModerationSerializer` (`moderation_status = ChoiceField`) validates the moderation request body in `PropertyModerationView.update`; JSON `null`, `[]` and a list-valued `moderation_status` now return 400 instead of 500. |
| **EI-04** | Fixed | `PropertyFilter.search` is capped at 100 characters, so an oversized term returns 400 with a `search` field error instead of reaching SQLite's LIKE-pattern limit (500). Applies to `/api/v1/listings/`, `/propertylist/` and the provider list. Other free-text icontains filters are unchanged (outside the finding). |
| **EI-05** | Documented only | Slashless `POST` behaviour is Django's `APPEND_SLASH`: 500 with `DEBUG=True`, 301 with a dropped body in production. Recommended follow-up: `APPEND_SLASH=False` plus explicit slashless API routes, or a 308-preserving middleware. Not implemented here because `main/settings.py` is owned by the auth workstream. |
| **EI-06** | Fixed | `PropertySerializer.validate_bedrooms` rejects values above 100 (the model is a `PositiveSmallIntegerField`; SQLite stored 99999, PostgreSQL would 500). Serializer-level, so no migration. |
| **EI-07** | Fixed | `PropertySerializer.validate_bathrooms` requires `0 <= bathrooms <= 100` (negative and oversized decimals are 400). |
| **EI-08** | Fixed | `PropertyDetailView.get_queryset` returns every listing to staff (matching the moderation permission) while anonymous users and other providers still only see published listings (or their own). |
| **EI-09** | Fixed | `core.views.health` uses `@require_safe` instead of `@require_GET`: `HEAD /health/` is 200 with an empty body and still performs the database check; `POST` remains 405. |
| **EI-10** | Fixed (FCM half) | `FCMDeviceSerializer.validate_registration_id` caps `registration_id` at 1024 characters. Enforced as a validator rather than a field `max_length` so `docs/openapi.yaml` stays unchanged (docs are out of scope and `schema-check` must stay green). The unbounded-password half lives in `user/**` and belongs to the auth workstream. |
| **EI-11** | Fixed | Rule implemented in `PropertySerializer.validate_status`: a provider may set `status` to `available` or `pending`; `sold` is staff-only (400 for providers). Staff keep full control. `moderation_status` stays read-only and is still forced to `pending_review` on provider create/update. |
| **EI-12** | Deferred | Optional fingerprinting nit. A generic 404 message would require touching every `get_object_or_404` call site, including `payment`/`user`/`order` (out of scope), for little value. The 404s leak no data, only model names. |

### EI-11 rule, in detail

`Property.status` has three choices (`available`, `pending`, `sold`). The
least-surprising split is: `available` and `pending` describe the day-to-day
state of a listing and stay writable by the owning provider; `sold` is a final
outcome that should be set by staff (moderation / closing a transaction).
Providers get `400 {"status": ["Only staff can mark a listing as sold."]}`;
staff can set any choice.

## Regression tests added

- `listing.tests.ListingInputHardeningApiTest` (8 tests): moderation rejects
  `null`/`[]`/list-valued status and accepts a valid one; 60,000-char search is
  400 while a normal search is 200; out-of-range bedrooms/bathrooms are 400 and
  in-range values 201; staff can read an unpublished detail that is 404 for
  anonymous and other providers (the owner still gets 200); oversized FCM
  registration ids are 400 (1024 is accepted); providers cannot set `sold` on
  update or create while staff can.
- `core.tests.HealthEndpointTest.test_health_accepts_head_requests` (HEAD 200,
  empty body); the existing `POST` 405 test was renamed
  `test_health_rejects_post_requests`.

## Test evidence

Run from the worktree with the shared venv
(`/home/desterio/Documents/projects/hello/.venv/bin/python`):

| Check | Command | Result |
| --- | --- | --- |
| Django checks | `manage.py check` | `System check identified no issues` |
| Migration drift | `manage.py makemigrations --check --dry-run` | `No changes detected` |
| Targeted tests | `manage.py test listing core` | 71 tests, OK |
| Full suite | `manage.py test` | 131 tests, OK |
| OpenAPI schema | `manage.py spectacular --file ... --validate` diffed against `docs/openapi.yaml` | identical |
| Lint | `ruff check listing core` | `All checks passed!` |
