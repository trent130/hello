# Fix log - OpenAPI schema quality, generated TypeScript types, CI staleness

Workstream: `fix-openapi` (A-11). No commits were made; changes stay in the
working tree.

## Status

### `.agent/reviews/architecture.md`

| ID | Status | What was done |
| --- | --- | --- |
| A-11 | fixed | drf-spectacular wired into settings/URLs; schema regenerated and validated; cookie auth documented as an OpenAPI security scheme; TypeScript types generated from the schema and committed under `frontend/app/type/generated/`; CI and `make schema-check` fail on drift. |

## Before / after

| Metric | Before | After |
| --- | --- | --- |
| Schema warnings | 76 (47 unique) | 12 (11 unique) |
| Schema errors | 40 (8 unique) | 0 |
| `openapi.yaml` lines | 2799 | 3050 |
| Generated TS lines | - | 2660 |

`manage.py spectacular --file docs/openapi.yaml --validate` exits 0 in both
cases, but the "before" schema was missing most operation request/response
shapes (the errors caused views to be dropped).

## Changes

### Backend

- `user/schema.py` (new): `CookieJWTAuthenticationScheme`, an
  `OpenApiAuthenticationExtension` for `user.authentication.CookieJWTAuthentication`.
  It emits `cookieAuth` as `apiKey` in the cookie named by
  `settings.AUTH_ACCESS_COOKIE` (`realestate_access` in development).
- `user/apps.py`: `UserConfig.ready()` imports `user.schema`; drf-spectacular
  does not auto-discover extensions, and the generated schema now lists
  `cookieAuth` under `securitySchemes` and on the affected operations.
- `user/views.py`:
  - `auth_me`: `@extend_schema(responses=CustomUserSerializer)`.
  - `logout_view`: `@extend_schema(request=None, responses=LogoutResponse)`.
  - `CookieTokenRefreshView.post`: `@extend_schema(request=None, ...)` with
    200/401 inline response shapes (the refresh token comes from a cookie).
  - `check_authentification` and `deprecated_token_endpoint`: excluded from the
    public schema (`@extend_schema(exclude=True)`); they are legacy aliases.
- `payment/views.py`: `mpesa_callback` excluded from the public schema - it is
  a provider callback authenticated by an opaque URL token, not a user API.
- `payment/serializers.py`: `@extend_schema_field(PaymentSummarySerializer)` on
  `TransactionSerializer.get_payment_details` (was an untyped method field
  defaulting to string).
- `listing/views.py`:
  - `PropertyModerationView`: `serializer_class` is now the real
    `PropertySerializer` and `update` has an inline request schema
    (`PropertyModerationRequest`) plus a `PropertySerializer` response. The
    previous generic `serializers.Serializer` produced an empty component name.
  - `MarkAllAsReadView.post`: `@extend_schema` with an inline 200 response.
  - `CreateDeviceAPIView`: `serializer_class = FCMDeviceSerializer` (the view
    already instantiated it manually).
  - `ProviderPropertyListCreateView.get_queryset`: returns `none()` for an
    anonymous user so schema generation does not crash on
    `AnonymousUser` not being a valid UUID.
- `main/settings.py`: `ENUM_NAME_OVERRIDES` names the colliding choice sets:
  `InquiryStatusEnum`, `PaymentIntentPaymentModeEnum`, `PaymentPaymentModeEnum`.

### Frontend

- `frontend/package.json`: dev dependency `openapi-typescript` and script
  `"types:api": "openapi-typescript ../docs/openapi.yaml -o app/type/generated/api.ts"`.
- `frontend/package-lock.json`: updated. `npm install` hits a **pre-existing**
  peer conflict (`vitest@5.1.2` wants `@types/node` ^22 or >=24, the project
  pins `@types/node@^20`), so the install used `npm install --force`.
  The resulting lockfile is consistent: `npm ci --dry-run` exits 0.
  (An earlier `--legacy-peer-deps` attempt pruned vitest's peer packages and
  broke `npm ci`; that attempt was discarded.)
- `frontend/app/type/generated/api.ts` (new): generated types. Existing
  hand-written types in `frontend/app/type/api.ts` were not touched.

### Tooling / docs

- `Makefile`: `schema` (regenerate + validate) and `schema-check` (regenerate,
  then `git diff --exit-code -- docs/openapi.yaml`); `schema-check` added to
  `verify`.
- `.github/workflows/quality.yml`:
  - backend job: regenerate `docs/openapi.yaml` with `--validate`, then
    `git diff --exit-code`;
  - frontend job: `npm run types:api`, then
    `git diff --exit-code -- app/type/generated/api.ts`.
- `docs/api.md`: links `/api/docs/`, `/api/schema/`, the checked-in schema and
  the generated types, with regeneration commands.
- `AGENTS.md`: one verification-matrix row for `make schema-check`.

## Remaining warnings (12, 11 unique) and why

All remaining warnings are non-fatal; `--validate` passes.

1. **11 hints for `SerializerMethodField` return types** in
   `listing/serializers.py` (`get_owners`, `get_created_by_name` on
   `PropertySerializer`; `get_seeker_name` on `InquirySerializer` and
   `PropertyOfferSerializer`). drf-spectacular defaults them to `string`.
   `listing/serializers.py` is outside this workstream's file scope; the fix is
   `@extend_schema_field(...)` or a return type hint on each method.
2. **operationId collision** for `/payment/transactions` and
   `/payment/transactions/` (same `TransactionView`, one is the deprecated
   alias). Resolving it would mean dropping the legacy alias from the schema
   via a preprocessing hook, which changes the documented surface; it is
   documented as deprecated instead (`docs/api.md`).

## Commands run

Verified successfully:

- `manage.py check` -> "System check identified no issues (0 silenced)."
- `manage.py makemigrations --check --dry-run` -> "No changes detected"
- `manage.py spectacular --file docs/openapi.yaml --validate` -> exit 0,
  Warnings: 12 (11 unique), Errors: 0
- `make schema-check` -> schema regenerated, `git diff --exit-code` passed
- `cd frontend && npm run types:api` -> regenerated `api.ts`; checksum unchanged
  when re-run
- `cd frontend && npx tsc --noEmit` -> passed
- `cd frontend && NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run lint` ->
  "No ESLint warnings or errors"
- `cd frontend && npm ci --dry-run` -> passed (lockfile/package.json in sync)
- `ruff check .` -> "All checks passed!"
- `ruff format --check` on every changed Python file -> all formatted
- `manage.py test user payment core` -> 80 tests, OK

## Not verified (and why)

- Full backend suite (`make test`): not run - schema-only change, per the brief.
- `npm run build` / `make frontend-build`: not run; type-check, lint and the
  generated module were verified instead.
- CI workflow: edited but not executed locally.
