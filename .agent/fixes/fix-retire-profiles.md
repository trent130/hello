# Fix: retire legacy profile models

Date: 2026-12-12
Scope: `user/**`, `listing/models.py`, `listing/serializers.py`, `listing/views.py` (invalid prefetch only), `listing/tests.py`, `frontend/app/Pages/profile/**`, `frontend/app/account/page.tsx`, `docs/architecture.md`.

Operator decision: retire `Owner`, `Client`, `Agent`, `Tenant`, `Verification`,
`Appointment`. `CustomUser.user_type` + `provider_status` remain the role model.

## Findings

| ID | Status | What changed |
| --- | --- | --- |
| A-14 | fixed | All six legacy profile models deleted; serializers, views, URLs and admin registrations removed. `CustomUser`, `ProviderApplication` and the provider application flow remain the only user-domain models. |
| B-08 | fixed | Profile endpoints that could 500 on duplicate rows no longer exist. |
| B-09 | fixed | `AgentSerializer`, `ClientSerializer`, `AppointmentSerializer` removed with their models. |
| B-12 | fixed | `AppointmentView`, `VerificationView` and the unrouted `ChangeUserTypeView`/`ChangeUserTypeSerializer` removed. |
| B-15 | fixed | `PropertySerializer.owners` no longer comes from `Owner`; it returns only public `CustomUser` data (`id`, `user`, `first_name`, `last_name`). No phone number is exposed to anyone. The invalid `owned_properties__owner` prefetches in `listing/views.py` were removed (favorites now select-related `property__created_by`). |
| B-26 | fixed | `TenantProfileView` (GET that created rows) removed. |
| B-34 | fixed | `VerificationSerializer` removed with the model. |
| A-08 | partial | `listing.models.slug_in_any_model` no longer looks up the retired `order` models. It still looks up `payment.Payment`/`payment.Transaction`, and `listing.Notification` still points at `CustomUser`. Moving slug generation into `core` remains the proper fix. |
| A-13 | partial | Removed the unrouted type-change view and the appointment/verification/profile stubs. Other unrelated dead code listed in A-13 (e.g. `payment/filters.py`) remains. |

## Removed endpoints (docs/api.md is owned by another workstream)

- `GET /user/profile/agent/`
- `GET /user/profile/client/`
- `GET /user/profile/owner/`
- `GET /user/profile/tenant/` (both the slash and no-slash aliases)
- `/user/appointment/`
- `POST /user/verify/`
- `ChangeUserTypeView` was never routed; it is deleted.

All of the above now return 404 (covered by `user.tests.RemovedProfileEndpointsTest`).

## Migration

`user/migrations/0009_retire_legacy_profile_models.py` (generated, then renamed
and given a data-loss header). It contains `RemoveField` operations for the FKs
of the deleted models plus `DeleteModel` for `Agent`, `Appointment`, `Client`,
`Owner`, `Tenant`, `Verification`.

- The data is intentionally dropped. A backup is required before applying.
- Reversing (`migrate user 0008`) re-creates the empty tables only; Django does
  not restore rows.
- Verified on a throwaway SQLite DB: migrate to 0009, reverse to 0008, forward
  again - all OK.

## Tests

Backend (`manage.py test user listing core`): 74 tests, OK.
`manage.py test payment`: 36 tests, OK (payment was stable at the time).

Added/updated coverage:

- registration creates only the `CustomUser` (default `customer` / `none`) and
  no profile rows;
- every removed profile endpoint returns 404;
- provider application create/approve flow is unchanged;
- anonymous listing payload exposes only public owner fields and no phone
  number;
- owner-profile phone test removed with the endpoint.

Commands used (the checked-in `.venv/bin/python` points at a mismatched 3.14
interpreter, so the working 3.14 packages were used explicitly):

```bash
PYTHONPATH=.venv/lib/python3.14/site-packages SECRET_KEY=dev-only DEBUG=True \
  /usr/bin/python3.14 manage.py makemigrations user
PYTHONPATH=.venv/lib/python3.14/site-packages SECRET_KEY=dev-only DEBUG=True \
  /usr/bin/python3.14 manage.py makemigrations --check --dry-run user   # No changes detected
PYTHONPATH=.venv/lib/python3.14/site-packages SECRET_KEY=dev-only DEBUG=True \
  /usr/bin/python3.14 manage.py check                                   # no issues
PYTHONPATH=.venv/lib/python3.14/site-packages SECRET_KEY=dev-only DEBUG=True \
  /usr/bin/python3.14 manage.py test user listing core                 # OK
```

## Deferred / not verified

- Frontend lint/tsc/build were not run: `frontend/node_modules` was empty and
  `npm ci` timed out (no output, exit 143). The changed TSX only uses existing
  `apiClient`, `useAuth`, Next and lucide imports.
- `frontend/app/type/api.ts` still declares `TenantProfileRecord` and the old
  `PropertyOwner` shape. They are unused by the profile page now but the file
  is outside this workstream's scope.
- The `Agent` string remaining in `ProviderApplication.PROVIDER_TYPES` is a
  human-readable choice label, not a reference to the removed model.
- Concurrent commerce workstream: after the order models were deleted,
  `listing` failed with `LookupError: App 'order' doesn't have a 'Order' model`.
  Removed those four lookups from `slug_in_any_model`; listing and payment tests
  now pass.
