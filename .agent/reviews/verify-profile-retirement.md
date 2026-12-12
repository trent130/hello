# Verify: retire legacy profile models (`fix-retire-profiles`)

Date: 2026-12-12
Reviewer: independent subagent (did not write the changes)
Scope reviewed: `user/**`, `listing/serializers.py`, `listing/tests.py`,
`listing/models.py`, `listing/views.py` (prefetch cleanup),
`frontend/app/Pages/profile/**`, `frontend/app/account/**`,
`docs/architecture.md`, `.agent/fixes/fix-retire-profiles.md`.
Commerce-retirement files (`order/**`, `payment/**`, `main/settings.py`,
`main/urls.py`, invoices frontend, `docs/api.md`, `docs/payments.md`) were not
reviewed or flagged.

**VERDICT: PASS**

## What was run

All backend commands used `.venv/bin/python` (Python 3.14.0, Django 5.2.20)
with `SECRET_KEY=dev-only DEBUG=True`.

| Check | Command | Result |
| --- | --- | --- |
| Django checks | `manage.py check` | `System check identified no issues (0 silenced).` |
| Migration drift (user) | `manage.py makemigrations --check --dry-run user` | `No changes detected in app 'user'` |
| Migration drift (all) | `manage.py makemigrations --check --dry-run` | `No changes detected` |
| Lint | `.venv/bin/ruff check .` | `All checks passed!` |
| Backend suite | `manage.py test user listing core` | `Ran 74 tests ... OK` (expected 74) |
| Payment suite | `manage.py test payment` | `Ran 36 tests ... OK` (expected 36) |

## Migration evidence

Fresh throwaway DB (`DB_NAME=/tmp/opencode/verify-profiles.sqlite3`): full
`migrate` applies `user.0009_retire_legacy_profile_models` cleanly.

Forward-with-data probe (second DB, seeded at `user 0008` with one row in each
of `Owner`, `Client`, `Agent`, `Tenant`, `Verification`, `Appointment` plus a
`CustomUser` and a `listing.Property`):

- reverse `0009 -> 0008` re-creates all six tables (`user_owner`, `user_client`,
  `user_agent`, `user_tenant`, `user_verification`, `user_appointment`);
- seeded rows at 0008: `{'Owner': 1, 'Client': 1, 'Agent': 1, 'Tenant': 1, 'Verification': 1, 'Appointment': 1}`;
- forward `0008 -> 0009` applies; none of the six tables remain
  (`user_customuser`, `user_customuser_groups`,
  `user_customuser_user_permissions`, `user_providerapplication` remain);
- the migration header documents the loss: it contains "drops their data",
  "backup", and "re-creates the empty tables only".

Reverse test on a copy of the post-forward DB: `migrate user 0008` restores the
schema (including `user_agent_listings`), but **all six tables have 0 rows** -
schema only, data is not restored - and re-applying `0009` succeeds. This
matches the migration header and the fix log.

`user/migrations/0009_retire_legacy_profile_models.py` contains exactly the six
`DeleteModel` operations (Agent, Appointment, Client, Owner, Tenant,
Verification) plus the FK `RemoveField` operations; no other migration was
edited.

## Runtime probes (throwaway DB, Django/DRF test clients)

- Registration `POST /user/api/v1/auth/register/` -> **201**; user created with
  `user_type=customer`, `provider_status=none`; `tenant_profile`, `owners`,
  `agents`, `clients` relations do not exist. Duplicate email -> **400** with the
  error keyed on `email` (field-scoped). The suite also covers common-password
  rejection keyed on `password`.
- Removed endpoints as an authenticated user -> **404** for
  `/user/profile/client/`, `/user/profile/agent/`, `/user/profile/owner/`,
  `/user/profile/tenant/`, `/user/profile/tenant` (no-slash alias),
  `/user/appointment/`, `/user/verify/`.
- Provider application flow: create -> **201**; staff review `PATCH .../review/`
  with `status=approved` -> **200**; applicant becomes
  `user_type=landlord`, `provider_status=approved`.
- Anonymous listing payload: `owners` = one entry
  `{'id': <creator UUID>, 'user': 'probe-provider', 'first_name': 'Pro', 'last_name': 'Vider'}`
  from the property's `created_by`; keys are exactly `id, user, first_name,
  last_name`; no `phone_number` key and no `+254` anywhere in the list body.
  Property detail (`/api/v1/listings/<slug>/`) -> **200** with the same
  phone-free owner payload.
- Admin: `/admin/` -> **200** for a staff session; registry contains no owner/
  client/agent/tenant/verification/appointment admin class.

## Residue probes

- `grep -rnE "\b(Owner|Client|Agent|Tenant|Verification|Appointment)\b" --include=*.py .`
  outside migrations: only `user/models.py:81` `("agent", "Agent")` - the
  human-readable provider-type choice label, which the acceptance criteria
  allow.
- `Tenant` in `payment/` and `order/`: none.
- `hasattr(user.models, name)` for all six names: `False`; importing them
  raises `AttributeError`. Removed serializers/views (`OwnerSerializer`,
  `ClientSerializer`, `AgentSerializer`, `TenantSerializer`,
  `VerificationSerializer`, `AppointmentSerializer`, `ChangeUserTypeSerializer`)
  are gone.
- `CustomUser.USER_TYPES` still present (`customer`, `agent`, `proplord`,
  `landlord`) plus `PROVIDER_STATUS_CHOICES` (`none`, `pending`, `approved`,
  `rejected`).
- No frontend file references the removed profile endpoints.
- `slug_in_any_model` no longer looks up `order.Order`, `order.Cart`,
  `order.OrderItem`, `order.CartItem`; only `Property`, `payment.Payment`,
  `payment.Transaction` remain.

## Frontend review (read only - execution not possible)

`frontend/node_modules` exists but is **empty** and network is down, so
`tsc`, ESLint and `next build` could not be run. Verified by reading:

- `frontend/app/Pages/profile/page.tsx` fetches
  `apiClient.get<AccountProfile>('/user/api/v1/auth/me/')`; `apiFetch` defaults
  to `authenticated = true` (`credentials: "include"`), so HttpOnly cookie auth
  is sent.
- `AccountProfile` (`id`, `username`, `email`, `first_name`, `last_name`,
  `user_type`, `provider_status`) matches the `/user/api/v1/auth/me/` response
  built in `user/views.py:auth_me`.
- `useAuth()` is used as `{ user, loading }`, matching
  `frontend/app/Pages/API/authCheck.tsx`; the fetch is skipped when `user` is
  null, and `roleLabels`/`providerStatusLabels` cover every `USER_TYPES` and
  provider-status value.
- `frontend/app/account/page.tsx` only renames the profile link to
  "Account profile".
- `frontend/app/type/api.ts` still declares unused `TenantProfileRecord` /
  old `PropertyOwner` shapes; the fix log records this as out of scope and no
  component uses `TenantProfileRecord` any more.

**Frontend execution was not possible** in this environment; the frontend
changes are verified by inspection only.

## Probes from the brief

- Removed model still importable anywhere? No.
- `CustomUser` still has `user_type` choices? Yes.
- Registration serializer references removed models? No.
- Admin registered for a removed model? No.
- Migration reverse cleanly? Yes - restores empty schema only, then re-applies.

## Environment note (not a finding)

`.venv/bin/python` resolves to Python 3.14.0 even though `.python-version` says
3.12; Django 5.2.20 is installed for it and every command above ran with it.
This is a pre-existing local environment quirk, not caused by this change.
