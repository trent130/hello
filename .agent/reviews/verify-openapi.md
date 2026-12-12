# Verification review - `fix-openapi` (A-11)

Reviewer: independent subagent. Date: 2026-12-12.
Scope: working-tree changes only (no commits made by the workstream). The
concurrent Playwright additions to `frontend/package.json` / lockfile were not
attributed to this workstream and are not reviewed here.

## Verdict

**PASS.** Every declared result and every A-11 acceptance criterion was
reproduced. Non-blocking observations are listed at the end; none of them
breaks the acceptance criteria or the declared results.

## What was run

Working directory `/home/desterio/Documents/projects/hello` unless noted.
No source file was modified by this review.

### 1. Schema generation, validation and freshness

```
SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py spectacular \
  --file /tmp/opencode/schema-check.yaml --validate
diff /tmp/opencode/schema-check.yaml docs/openapi.yaml
```

- Exit 0, `Warnings: 12 (11 unique)`, `Errors: 0 (0 unique)` - matches the
  declared 12 / 0.
- `diff` is empty: the committed `docs/openapi.yaml` is current.

Canonical-runtime check (CI uses Python 3.12): installed `requirements.txt`
into a throwaway 3.12 venv and regenerated:

- `SECRET_KEY=dev-only DEBUG=True /tmp/opencode/venv312/bin/python manage.py
  spectacular --file /tmp/opencode/schema-py312.yaml --validate` -> exit 0,
  same 12 warnings / 0 errors, and the output is byte-identical to
  `docs/openapi.yaml`. The CI drift check will pass on Python 3.12.

### 2. Schema contents

- `reverse("schema")` -> `/api/schema/`, `reverse("swagger-ui")` -> `/api/docs/`.
  With `DEBUG=True ALLOWED_HOSTS=testserver,...`, both return **200**
  (`/api/schema/` -> `application/vnd.oai.openapi` YAML, `/api/docs/` -> Swagger
  UI HTML that points at `/api/schema/`). `/health/` still 200.
- `securitySchemes`: `cookieAuth` = `apiKey` in cookie `realestate_access` -
  taken from `settings.AUTH_ACCESS_COOKIE` in `user/schema.py`, not hardcoded -
  plus `jwtAuth`.
- 56 operations, all with an `operationId`, no duplicate ids. Authenticated
  operations carry `cookieAuth` + `jwtAuth`; anonymous-allowed operations add
  the `{}` alternative (login, register, logout, ...), so `AllowAny` is
  represented correctly.
- Excluded views are absent: no path for `mpesa_callback`
  (`/payment/callback/mpesa/<uuid:token>/`), `check_authentification`, or
  `deprecated_token_endpoint` (`/api/token/`, `/api/token/refresh/`).
- Payment intent list/create and cancel operations are present with
  `PaymentIntentRequest` / `PaymentIntent` components.
- No secrets or callback tokens in examples: the only examples are the
  pagination `page`/`next`/`previous` examples; password fields are
  `writeOnly` with no example/default; the callback token never appears.

### 3. Frontend generated types

```
cd frontend
npx openapi-typescript ../docs/openapi.yaml -o /tmp/opencode/api-check.ts
diff /tmp/opencode/api-check.ts app/type/generated/api.ts   # identical
npx tsc --noEmit                                            # exit 0
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run lint # no warnings/errors
npm ci --dry-run                                           # exit 0 (lockfile in sync)
```

`openapi-typescript` 7.13.0 is a devDependency and the `types:api` script writes
the same path. The generated file is not git-ignored and is linted/type-checked
cleanly (it is not excluded, and does not need to be).

### 4. CI drift check and Make targets

`.github/workflows/quality.yml`:

- Backend job: job-level `SECRET_KEY`/`DEBUG`, `pip install -r requirements.txt`
  runs before the new step; the step regenerates `docs/openapi.yaml` with
  `--validate` then `git diff --exit-code -- docs/openapi.yaml` from the repo
  root. Correct.
- Frontend job: job-level `working-directory: frontend`, `npm ci` runs before
  the new step; it runs `npm run types:api` then
  `git diff --exit-code -- app/type/generated/api.ts`. Git pathspecs are
  resolved relative to the current directory (verified: from `frontend/`,
  `git ls-files -- app/libs/api.ts` lists the file), so the path is correct.

`make schema-check` -> exit 0 (12 warnings, 0 errors, no diff). `verify` now
depends on `schema-check`. Locally `docs/openapi.yaml` is still untracked, so
`git diff` cannot detect drift until it is committed - the CI check is correct
once the file is part of the change, as intended.

### 5. Backend checks

- `.venv/bin/ruff check .` -> "All checks passed!"
- `.venv/bin/ruff format --check` on all changed Python files -> 8 files
  already formatted.
- `manage.py check` -> "System check identified no issues (0 silenced)."
- `manage.py makemigrations --check --dry-run` -> "No changes detected".
- `python -m pip check` -> no broken requirements; installed drf-spectacular
  0.30.0 and the transitive pins match `requirements.txt`.

### 6. Behaviour review of the annotations

The Python diff is decorators, imports and docstrings only, plus:

- `ProviderPropertyListCreateView.get_queryset`: anonymous guard returning
  `none()`. `permission_classes = [IsApprovedProvider]`, which requires
  `is_authenticated`, so unauthenticated requests still get 401 before the
  queryset; only schema generation (which inspects with `AnonymousUser`) is
  affected.
- `PropertyModerationView.serializer_class`: `serializers.Serializer` ->
  `PropertySerializer`. The custom `update()` still reads `request.data`
  directly and renders with an explicit `PropertySerializer(...)`, so status
  codes, permissions and the response are unchanged.
- `CreateDeviceAPIView.serializer_class = FCMDeviceSerializer`: `create()`
  already instantiated `FCMDeviceSerializer` manually.
- `@extend_schema` / `@extend_schema_field` only attach metadata attributes;
  they do not change request handling. `UserConfig.ready()` only imports
  `user.schema`.

No permission, throttle, status-code or queryset change is reachable for real
requests.

### 7. Probes

- **Are the 12 warnings honestly out of scope?** Yes: 11 unique hints are all
  `SerializerMethodField` return-type hints in `listing/serializers.py`
  (`get_owners`, `get_created_by_name`, `get_seeker_name`), a file outside the
  declared scope, and 1 is the intentional `payment_transactions_list`
  operationId collision between `/payment/transactions` and its deprecated
  `/payment/transactions/` alias (suffixed `_2`, so the final schema has no
  duplicate ids). `--validate` passes regardless.
- **cookieAuth cookie name from settings?** Yes -
  `settings.AUTH_ACCESS_COOKIE` (`.env.example` default `realestate_access`),
  no literal in `user/schema.py`.
- **Generated TS excluded from lint/build issues?** Not excluded, and not
  needed: `next lint` and `tsc --noEmit` both pass with it.
- **`verify` still passes with the new target?** Dependency list is
  `check migrate-check lint schema-check test frontend-check`; `schema-check`
  was executed successfully. The rest of `verify` was not re-run (out of
  scope), but no other target changed.
- **README links API docs (A-11 acceptance)?** `README.md` already links
  `docs/api.md`, which now links `/api/docs/`, `/api/schema/`, `openapi.yaml`
  and the generated types.
- **Docs/AGENTS row:** `docs/api.md` links resolve; the single
  `make schema-check` row is in the AGENTS.md verification matrix.
- **Fix log:** `.agent/fixes/fix-openapi.md` matches what was reproduced (no
  commits, 12/0 warnings/errors, 3050-line schema, 2660-line TS).

## Non-blocking observations (not acceptance failures)

1. `POST /payment/intents/{id}/cancel/` documents a required
   `PaymentIntentRequest` body, but `PaymentIntentCancelView.post` never reads
   `request.data`. Generated clients will ask for an unused body; `request=None`
   on the view would fix it.
2. `POST /payment/intents/` requires an `Idempotency-Key` header (400 without
   it) but the operation does not document that header.
3. The schema is generated in development settings, so `cookieAuth` shows the
   unprefixed cookie name (`realestate_access`); with secure cookies the
   runtime name is `__Host-`-prefixed. Cosmetic for docs.
4. Node 20 (CI) was not available locally (only 24), so the TS generation was
   reproduced on Node 24 with the lockfile-pinned `openapi-typescript` 7.13.0;
   output is a pure text transform of the schema, and the regenerate-and-diff
   check itself passed.
5. The "before" metrics in the fix log (76 warnings / 40 errors) cannot be
   reproduced without disturbing the working tree; the "after" state is
   verified above.
6. `.agent/reviews/MASTER-FINDINGS.md` is modified in the working tree by
   bookkeeping ("In progress (`fix-openapi`)"), not by this workstream's code
   changes; it is outside the reviewed file scope.

## Files reviewed

`main/settings.py`, `main/urls.py`, `requirements.txt`, `user/schema.py`,
`user/apps.py`, `user/views.py`, `listing/views.py`, `payment/views.py`,
`payment/serializers.py`, `docs/openapi.yaml`, `docs/api.md`,
`frontend/package.json`, `frontend/package-lock.json`,
`frontend/app/type/generated/api.ts`, `Makefile`,
`.github/workflows/quality.yml`, `AGENTS.md`, `.agent/fixes/fix-openapi.md`.
