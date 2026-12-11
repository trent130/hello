# Architecture & agentic-readiness review

- **Repository:** `/home/desterio/Documents/projects/hello`
- **Reviewed as-is:** uncommitted work included; nothing reverted or modified.
- **Method:** full tree walk, config/app sampling, URL resolution, `manage.py check`, `makemigrations --check`, `tsc --noEmit`, `next lint`, targeted app test runs (not the full suite).
- **Date:** 2026-12-12

---

## 1. Repository map

| Path | Intended role | Actual state |
| --- | --- | --- |
| `main/` | Django project config (`settings.py`, `urls.py`, `wsgi/asgi`) | Single 357-line settings module; mixed URL mounting |
| `listing/` | Property, images, features, favorites, inquiries, offers, notifications | The core domain, but also houses notification/device endpoints and cross-app slug logic |
| `user/` | Custom user, provider applications, auth | Also contains legacy Client/Agent/Owner/Tenant/Verification/Appointment models and half-wired endpoints |
| `order/` | Cart/order checkout | Legacy commerce flow, disconnected from the payment-intent flow |
| `payment/` | M-Pesa payment intents + legacy Payment/Transaction | Two money stacks in one app; the new intent flow has a real service layer |
| `core/` | Shared infrastructure | Health endpoint + system checks; `TimeStampedModel` is unused |
| `frontend/` | Next.js 14 App Router UI | Also (incorrectly) registered as a Django app; contains two parallel app trees |
| `templates/` | Django templates | One orphan file (`frontend/chatbot.html`), rendered by nothing |
| `scripts/` | Ops scripts | `backup_postgres.sh` (legitimate) |
| `.github/` | CI + issue template | `quality.yml` is broad; only one generic issue template; no PR template |
| `.agent/` | Review artifacts | Untracked review output (this file) |
| Root | Project docs/config | `README`, `SECURITY`, `CONTRIBUTING`, `CODE_OF_CONDUCT`, `AGENTS.md` (placeholder), `Dockerfile`, `docker-compose.yml`, `requirements.txt`, `.env.example` |

**Premise corrections from the brief (verified):**

- `db.sqlite3` is **not committed**. A zero-byte local copy exists and is ignored.
- `__pycache__/` and `frontend/.next/` are **not tracked**; they are ignored build artifacts.
- `templates/` is **not empty**; it contains `templates/frontend/chatbot.html`, which nothing references.
- `listing/drf.txt` and `user/npm.txt` are tracked junk files (notes / Windows PATH snippets).

**Verified baseline**

| Check | Result |
| --- | --- |
| `manage.py check` | Passes |
| `makemigrations --check --dry-run` | Passes ("No changes detected") |
| `npx tsc --noEmit` (frontend) | Passes |
| `next lint` (frontend) | Passes **only** when `NEXT_PUBLIC_API_BASE_URL` is set |
| Backend tests | 50 tests across 5 apps; **2 fail** (identified below) |
| Frontend tests | None exist; no test runner in `package.json` |

Failures confirmed with targeted runs:

1. `payment.tests.PaymentApiTest.test_uncertain_gateway_response_remains_reconcilable` (`payment/tests.py:323`) - expected 202, got 503.
2. `user.tests.RegistrationApiTest.test_registration_rejects_common_passwords` (`user/tests.py:143`) - expects a `password` key, DRF returns `non_field_errors`.

---

## 2. Findings index (severity order)

| ID | Severity | Area | Summary |
| --- | --- | --- | --- |
| A-01 | blocker | Agentic readiness | `AGENTS.md` is an unfilled template and is untracked |
| A-02 | high | Tests | Baseline suite is red (2 named failures); CI runs the same suite |
| A-03 | high | Tooling | No Python linter/formatter/type-check config or pre-commit |
| A-04 | high | Tests | Frontend has zero tests and no test infrastructure |
| A-05 | high | Boundaries | Two parallel commerce/payment stacks and duplicate money models |
| A-06 | high | Structure | `frontend` is registered as a Django app but is a Next.js tree |
| A-07 | high | Boundaries | `fcm_django` models are used but the app is not installed |
| A-08 | high | Boundaries | Cross-app model coupling and a circular dependency via `generate_unique_slug` |
| A-09 | high | Structure | Fragmented, duplicated, unversioned URL surface |
| A-10 | high | Boundaries | Business logic lives in views; no service layer except payment |
| A-11 | medium | Structure | No API schema/contract or generated client types |
| A-12 | medium | Dead/duplicate | Duplicate frontend app trees and many orphan components/mock data |
| A-13 | medium | Dead/duplicate | Dead and half-finished backend modules/endpoints |
| A-14 | medium | Dead/duplicate | Legacy user-domain models are half-wired |
| A-15 | medium | Hygiene | Tracked orphan artifacts and boilerplate assets |
| A-16 | medium | Consistency | Monolithic settings, two env loaders, inconsistent config access |
| A-17 | medium | Consistency | Requirements hygiene: unpinned, duplicated, and unused dependencies |
| A-18 | medium | Consistency | Runtime version drift (Python/Node) between local, CI, and Docker |
| A-19 | medium | Consistency | Frontend dependency drift and unused/suspicious packages |
| A-20 | medium | Consistency | `authenticated` option in the frontend API client is a no-op |
| A-21 | medium | Hygiene | `frontend/.env.example` is ignored and untracked |
| A-22 | medium | Hygiene | `.gitignore` has gaps and a lot of noise |
| A-23 | medium | Structure | Documentation drift: no `docs/`, README mixes concerns, frontend README is boilerplate |
| A-24 | medium | Agentic readiness | No Makefile/justfile; no single self-verification entrypoint |
| A-25 | medium | Agentic readiness | CI is broad but missing coverage, Python lint, frontend tests/e2e |
| A-26 | medium | Tests | Test organization/quality gaps: no factories, no coverage, legacy-model tests |
| A-27 | medium | Consistency | Naming and error-handling conventions are inconsistent |
| A-28 | low | Consistency | Unregistered admin classes and invalid admin field references |
| A-29 | low | Consistency | Duplicate imports, manual serializer validation, unrouted views |
| A-30 | low | Hygiene | Missing PR template, dependabot, CODEOWNERS (issue template exists) |

---

## 3. Structure

### A-01 · BLOCKER · `AGENTS.md` is an unfilled template and is untracked
**Location:** `AGENTS.md`
**Issue:** The file contains only headings and placeholder prose ("Describe the purpose, architecture, and major modules..."). It is also untracked (`git status` shows `?? AGENTS.md`), so any agent cloning the repo will not see it at all.
**Evidence:** `AGENTS.md` content; `git status --short`.
**Recommendation:** Fill it using the outline in §11 and commit it. Treat it as a maintained contract, reviewed when commands or boundaries change.
**Acceptance criteria:** `AGENTS.md` is tracked; every command in it runs from a clean checkout; it lists the known baseline test failures; it names the canonical apps/models and the verification matrix.

### A-06 · HIGH · `frontend` is registered as a Django app but is a Next.js tree
**Location:** `main/settings.py:74` (`'frontend'` in `INSTALLED_APPS`)
**Issue:** Django resolves `frontend` as a namespace package pointing at the Next.js directory (`frontend/` has no Django code, no `apps.py`, no models). The only Django-side reference is a commented-out URL include at `main/urls.py:16`. This makes the app registry lie about the project structure and confuses tooling that walks `INSTALLED_APPS`.
**Evidence:** Resolved app config: `frontend -> /home/desterio/Documents/projects/hello/frontend | module: frontend`; `frontend/` contains `app/`, `Dockerfile`, `package.json`, etc.
**Recommendation:** Remove `'frontend'` from `INSTALLED_APPS`. If a Django-served frontend is intended, create a real Django app (e.g. `web/`) with `apps.py`, `urls.py`, and templates.
**Acceptance criteria:** `INSTALLED_APPS` contains only importable Django apps; `manage.py check` still passes; no namespace-package app configs remain.

### A-09 · HIGH · Fragmented, duplicated, unversioned URL surface
**Location:** `main/urls.py:6-16`, `listing/urls.py:6-30`, `user/urls.py:8-24`, `payment/urls.py:4-10`, `order/urls.py`
**Issue:** APIs are mounted inconsistently: listing at the root, order under `/order/`, payment under `/payment/`, user under `/user/`; some endpoints live under `api/v1/` inside those prefixes and some do not. The same view is exposed twice or more, and two routes share a name.
**Evidence:**
- `propertylist/` and `api/v1/listings/` → same view (`listing/urls.py:7,9`).
- `notifications` + `api/v1/notifications/`; `notification/read` + `api/v1/notifications/read/` (`listing/urls.py:24-28`).
- `register/` + `api/v1/auth/register/`; `login/` + `api/v1/auth/login/` (`user/urls.py:9-12`).
- `payment/` + `payment/payment`; `transactions/` + `transactions` (`payment/urls.py:7-10`).
- `tenant-profile` is defined twice (`user/urls.py:8,20`), once without a trailing slash, with `APPEND_SLASH=True` (`main/settings.py:249`).
- `order/order` and `order/cart/...` expose a legacy flow that nothing else consumes.
**Recommendation:** Define one canonical API surface under `/api/v1/` with resource-oriented paths. Keep legacy aliases only behind an explicit deprecation window (or delete them), and give every route a unique name. Move admin/auth/health out of the API namespace deliberately.
**Acceptance criteria:** A documented URL policy; no duplicated view registrations; no duplicate URL names; frontend calls only canonical paths; a `manage.py`-level test asserts the URL names are unique.

### A-11 · MEDIUM · No API schema/contract or generated client types
**Location:** whole repo; `frontend/app/type/api.ts` is hand-maintained
**Issue:** There is no OpenAPI schema, no API documentation endpoint, and no generated TypeScript types. The frontend duplicates backend serializer shapes by hand, so every serializer change risks silent frontend drift.
**Evidence:** No `drf-spectacular`/`drf-yasg` in `requirements.txt`; no schema URL in `main/urls.py`; `frontend/app/type/api.ts` (203 lines) mirrors serializers manually.
**Recommendation:** Add `drf-spectacular`, expose `/api/schema/` and `/api/docs/`, and generate frontend types (`openapi-typescript`) into a checked-in file with a CI drift check.
**Acceptance criteria:** Schema builds in CI; generated types are committed and verified up to date; README links the API docs.

### A-23 · MEDIUM · Documentation drift and mixed concerns
**Location:** `README.md`, `CONTRIBUTING.md`, `frontend/README.md`
**Issue:** The root README is a 200+ line mix of product pitch, setup, production ops, payment lifecycle, and a full PostgreSQL installation tutorial; it advertises an "Interactive Map" that does not exist and calls messaging "TBD". `CONTRIBUTING.md` references a `/docs` folder that does not exist. `frontend/README.md` is untouched create-next-app boilerplate.
**Evidence:** `README.md:11,13`; `CONTRIBUTING.md` docs reference; `frontend/README.md`.
**Recommendation:** Create `docs/` (`architecture.md`, `api.md`, `payments.md`, `deployment.md`) and keep the README to overview + quickstart + links. Replace the frontend README with project-specific notes.
**Acceptance criteria:** README under ~100 lines; no links to non-existent directories; advertised features match the codebase.

---

## 4. Boundaries

### A-05 · HIGH · Two parallel commerce/payment stacks and duplicate money models
**Location:** `order/models.py:5-70`, `payment/models.py:8-158`, `order/views.py`, `payment/views.py`
**Issue:** The product has two unrelated transaction paths: (a) cart → `Order`/`OrderItem` → checkout, with no payment creation; and (b) accepted `PropertyOffer` → `PaymentIntent` → M-Pesa callback → `Payment` + `Transaction`. `PaymentIntent` and `Payment` overlap (both store amount/currency/mode/status), and `Payment.order` exists but is never populated by the order flow. `Order` and `Cart` are `OneToOneField(CustomUser)`, so a user can only ever have one of each.
**Evidence:** `order/views.py` `CheckoutView` creates order items but never a payment; `payment/views.py` creates payments only from callbacks; `payment/models.py:85` `Payment` and `payment/models.py:8` `PaymentIntent`; `order/models.py:14,41` one-to-one user fields.
**Recommendation:** Decide the product's source of truth. Either make offers/intents the only commerce path and delete/retire cart-order, or integrate orders into the intent flow (intent references order, order status updated on callback). Collapse `Payment`/`Transaction` into the intent lifecycle or clearly label them as an immutable ledger.
**Acceptance criteria:** One documented checkout lifecycle; no orphan `Order` payment status; one model owns "money received"; tests cover the full happy path end-to-end.

### A-07 · HIGH · `fcm_django` models are used but the app is not installed
**Location:** `listing/serializers.py:9`, `listing/views.py:20`, `main/settings.py:53-76`
**Issue:** `FCMDevice` is imported and used by `/create/device/`, but `fcm_django` is absent from `INSTALLED_APPS`, so its migrations/table don't exist. `manage.py check` does not catch this; the endpoint will fail at runtime with a missing-table error.
**Evidence:** `grep fcm_django main/settings.py` → no match; both Python imports exist; `fcm_django` is in `requirements.txt`.
**Recommendation:** Either add `fcm_django` to `INSTALLED_APPS` (plus required config and a migration) and test the endpoint, or delete the endpoint/serializer/dependency if push notifications are out of scope.
**Acceptance criteria:** `create/device/` is covered by a passing test against a migrated test DB, or it is removed together with its serializers and dependency.

### A-08 · HIGH · Cross-app model coupling and circular dependency via `generate_unique_slug`
**Location:** `listing/models.py:8-32`, `order/models.py:2-3`, `payment/models.py:5`, `user/models.py:153-173`
**Issue:** `listing.models.generate_unique_slug()` reaches into `order` and `payment` models via `apps.get_model`, while `order` and `payment` import that function from `listing`. `user.Tenant` points at `payment.Payment`, `listing.Notification` points at `user.CustomUser`, and `listing.serializers` imports `user.serializers`. Model ownership is therefore bidirectional across apps, with a runtime import cycle masked by `apps.get_model`.
**Evidence:** `listing/models.py:18-23`; `order/models.py:3`; `payment/models.py:5`; `user/models.py:159`.
**Recommendation:** Move slug generation to `core` (or use a UUID/`SlugField` populated by a shared mixin) and remove cross-app queries from slug generation. Define an ownership table: listing owns property/offer/inquiry; user owns identity; payment owns money. Notifications belong in a notifications module, not listing.
**Acceptance criteria:** `core` has no imports from domain apps; `listing.models` imports no `order`/`payment` models; dependency graph is acyclic (enforce with a test or `import-linter`).

### A-10 · HIGH · Business logic lives in views; no service layer except payment
**Location:** `listing/views.py` (470 lines), `user/views.py` (290 lines), `order/views.py`
**Issue:** `listing/views.py` contains property CRUD, moderation, favorites, inquiries, offer expiry/acceptance/withdrawal, notifications, and FCM device registration. Offer state transitions, notification creation, and email side effects are inline in view methods. Only `payment/` has a `services.py`, so the layering is inconsistent.
**Evidence:** `listing/views.py:250` (`expire_property_offers`), `:354-411` (offer acceptance transaction), `:169-202` (inquiry + notification + email), `user/views.py:43-65` (provider approval mutates user state).
**Recommendation:** Extract `listing/services/` (properties, offers, inquiries, notifications) and `user/services/`. Views should parse/authorize/serialize only; state transitions should be one transactional service function each.
**Acceptance criteria:** Views under ~150 lines each; offer accept/withdraw/expire covered by service-level tests; no view sends email or mutates multiple models directly.

### A-14 · MEDIUM · Legacy user-domain models are half-wired
**Location:** `user/models.py:119-230`
**Issue:** `Owner`, `Client`, `Agent`, `Tenant`, `Verification`, and `Appointment` overlap with `CustomUser.user_type`/`provider_status`. Only `Tenant` is created on registration; `Owner` is used in tests and a profile endpoint; `Client`/`Agent` are exposed but never created; `Appointment` is registered to a view that has no `get`/`post`; `Verification` has a token flow but no issuance endpoint.
**Evidence:** `user/views.py:166` `AppointmentView` only defines `get_objects`; `user/serializers.py:46` creates `Tenant`; `ChangeUserTypeView` (`user/views.py:20`) is not routed.
**Recommendation:** Decide whether these are live domain concepts. If yes, wire them fully (creation endpoints, permissions, tests). If not, remove the models, serializers, admin registrations, and endpoints in one migration.
**Acceptance criteria:** Every model in `user/models.py` is reachable from a tested endpoint or admin workflow; no unrouted view classes remain.

---

## 5. Dead / duplicate / half-finished

### A-13 · MEDIUM · Dead and half-finished backend modules/endpoints
**Location/evidence:**
- `listing/viewset.py` and `listing/forms.py`: 100% commented out (0 non-comment lines), imported nowhere.
- `payment/filters.py`: `PaymentFilters` is never used.
- `core/models.py:3` `TimeStampedModel`: never subclassed.
- `user/permissions.py`: empty file.
- `user/views.py:20` `ChangeUserTypeView`: built but not routed.
- `user/views.py:166` `AppointmentView`: stub with `get_objects` (not a DRF handler).
- `listing/admin.py:21,27` `PaymentAdmin`/`TransactionAdmin`: defined but never registered (and reference a non-existent `amount` field).
- `frontend/app/Pages/API/register.js`, `frontend/app/Pages/Lib/Api.tsx`, `frontend/app/Pages/Lib/Utils.js`: 0-byte files.
- `frontend/app/Pages/Search/Property-search.tsx`: only consumer of `Input-search`, `Buttonsearch`, `checkbox`; itself unreferenced.
**Issue:** Dead code increases navigation cost and makes agents edit the wrong copy.
**Recommendation:** Delete the listed files/classes (see §13 "remove" list). For `AppointmentView`/`ChangeUserTypeView`, either route and implement or delete.
**Acceptance criteria:** No 0-byte source files; no fully commented modules; no unrouted view classes; `grep` for each removed symbol returns nothing.

### A-12 · MEDIUM · Duplicate frontend app trees and orphan components
**Location:** `frontend/app/`
**Issue:** There are two parallel app trees. The modern one (`login/`, `register/`, `properties/`, `saved/`, `offers/`, `provider/`, `account/`) coexists with a legacy `Pages/` tree that mixes routes, components, and helpers (`Pages/API`, `Pages/Lib`, `Pages/Search`, `Pages/login`, `Pages/propertypage`). Four legacy pages are 5-line redirects. Many components are unreferenced.
**Evidence (unreferenced, verified by import scan):** `Components/Pagination.tsx`, `Components/property/PropertyList.tsx`, `Components/property/filters.tsx`, `Components/ui/Cardproperties.tsx`, `Components/ui/PropertyCard.tsx`, `Components/ui/alert.tsx`, `Components/ui/label.tsx`, `Components/ui/select.tsx`, `Pages/Search/Property-search.tsx`, `data/properties.ts`, `type/property.ts` (only used by the dead mock data).
**Recommendation:** Keep one route tree. Move non-route code to `components/`, `lib/`, `types/`. Delete the legacy redirect pages once bookmarks are handled, or keep them but consolidate components.
**Acceptance criteria:** No duplicated route concepts; every component is imported by a page or another component; one canonical `PropertyCard`, `Input`, `Button`, and API/type module.

### A-15 · MEDIUM · Tracked orphan artifacts and boilerplate assets
**Location:** `listing/drf.txt`, `user/npm.txt`, `listing/rental_system.png`, `templates/frontend/chatbot.html`, `frontend/public/{file,globe,next,vercel,window}.svg`, `frontend/app/fonts/Lusitana-Regular.ttf`
**Issue:** Notes, a Windows PATH snippet, a 70 KB diagram, an orphan chatbot template (no view references it), and starter assets are committed.
**Evidence:** `grep -rn chatbot` returns no Python/TS references; `Lusitana` and the default SVGs are unused.
**Recommendation:** Delete unless they are deliberately documentation; if the chatbot is planned, implement the view/route as well.
**Acceptance criteria:** No tracked file that is neither source, config, docs, nor a referenced asset.

---

## 6. Consistency

### A-16 · MEDIUM · Monolithic settings, two env loaders, inconsistent config access
**Location:** `main/settings.py`
**Issue:** One 357-line settings module mixes dev/prod concerns. Both `python-dotenv` (`:16,21`) and `python-decouple` (`:17`) load the environment. Some code reads `os.getenv` directly (`payment/services.py:25-37`, `payment/checks.py:34`) while the rest uses `settings`.
**Recommendation:** Pick one env library (`django-environ` or `decouple`), centralize all configuration in settings, and split into `settings/base.py`, `dev.py`, `prod.py`, `test.py`. Services should read `settings.*`, not `os.environ`.
**Acceptance criteria:** One env-loading mechanism; no `os.getenv` outside settings; `DJANGO_SETTINGS_MODULE` documented for dev/prod/test.

### A-17 · MEDIUM · Requirements hygiene
**Location:** `requirements.txt`
**Issue:** `django-phone-field[phonenumbers]` (line 1) and `gunicorn` are unpinned. Both `django-phone-field` and `django-phonenumber-field` are installed (duplicate phone stack). `django-crispy-forms`, `django-widget-tweaks`, and `channels` are unused in code and settings.
**Evidence:** `grep -rli crispy/widget_tweaks/channels` over `*.py` → no matches (outside `.venv`); both phone packages present in site-packages.
**Recommendation:** Keep one phone library, pin every dependency, delete unused ones, and add a lockfile (pip-tools/uv/poetry).
**Acceptance criteria:** `requirements.txt` fully pinned + hashes or a lockfile; `pip-audit` passes; no unused top-level packages.

### A-18 · MEDIUM · Runtime version drift
**Location:** local `.venv` vs `Dockerfile`, `.github/workflows/quality.yml`, `frontend`
**Issue:** The local venv is Python 3.14, while Docker and CI use Python 3.12. Local Node is v24, while CI uses Node 20. Behavior can differ (the two failing tests are a good reminder).
**Evidence:** `.venv/bin/python --version` → 3.14.0; `Dockerfile:1` `python:3.12-slim`; CI `python-version: '3.12'`, `node-version: '20'`; local `node --version` → v24.15.0.
**Recommendation:** Pin versions in `.python-version` and `frontend/.nvmrc`, and make CI/Docker/local agree. Add `engines` to `package.json` and `requires-python` to `pyproject.toml`.
**Acceptance criteria:** One documented Python and Node version; CI and Docker use them; README states them.

### A-19 · MEDIUM · Frontend dependency drift and unused/suspicious packages
**Location:** `frontend/package.json`
**Issue:** `next` is `^14.2.23` but `eslint-config-next` is `15.0.0`. `next-auth` is declared but referenced nowhere. `heroicon`, `heroicons`, and `lib-utils-ts` are not imported (only `@heroicons/react` is used); `heroicon@0.0.2` and `lib-utils-ts@0.0.0-test` look like accidental installs.
**Evidence:** `package.json:16-21,28,34`; import scan across `frontend/app`.
**Recommendation:** Align Next and its ESLint config on one major; remove unused packages (`npm uninstall`); verify `npm audit`.
**Acceptance criteria:** `npm ls` clean, no unused deps, Next/ESLint versions match.

### A-20 · MEDIUM · `authenticated` option is a no-op
**Location:** `frontend/app/libs/api.ts:13,101-102`
**Issue:** Callers pass `authenticated: true/false`, but the implementation discards it (`void _authenticated`) and always sends `credentials: "include"`. Public pages therefore silently send cookies, and the option is misleading.
**Recommendation:** Either honor the flag (`credentials: authenticated ? "include" : "omit"`) or remove it from the type and all callers.
**Acceptance criteria:** One behavior, documented; no discarded parameters.

### A-27 · MEDIUM · Naming and error-handling inconsistency
**Location:** backend broadly
**Issue:** Models use mixed styles (`Property` singular, `status_choices`, `PaymentModes`, `Status_Types`, `PROVIDER_STATUS_CHOICES`, `PROVIDER_TYPES`). Apps mix plural/singular concerns (`user` is identity + profiles; `listing` owns notifications). Views mix `Response({...}, status=...)`, raised DRF exceptions, and manual `serializer.is_valid()` checks. Frontend files mix PascalCase and kebab-case (`Input-search.tsx`, `PropertCard.tsx`, `Homeservice.tsx`), and `Pages/` is an uppercase URL segment.
**Recommendation:** Adopt a short conventions doc (PEP 8 + DRF exceptions + `snake_case` module names, PascalCase React components, lowercase route folders) and enforce with `ruff`.
**Acceptance criteria:** Documented conventions in `AGENTS.md`; linter covers Python; naming review checklist for frontend.

### A-28 · LOW · Unregistered admin classes and invalid admin field references
**Location:** `listing/admin.py:21-33`
**Issue:** `PaymentAdmin`/`TransactionAdmin` are dead, and `PaymentAdmin.search_fields` references `amount`, which `Payment` does not have. If registered later, admin checks would fail.
**Recommendation:** Delete them (payment admin already registers its models) or move/fix them in `payment/admin.py`.
**Acceptance criteria:** No admin class references fields that don't exist; no unregistered admin classes.

### A-29 · LOW · Duplicate imports, manual serializer validation, unrouted views
**Location:** `user/views.py:4,14`
**Issue:** The serializer import block is duplicated with a `# noqa: F811`. Registration manually branches on `is_valid()` instead of `raise_exception=True`, producing a different error shape than other endpoints (this is exactly why the registration test fails).
**Recommendation:** One import list; use `is_valid(raise_exception=True)` consistently (or a shared error envelope).
**Acceptance criteria:** No `noqa` for duplicate imports; all write endpoints return the same validation-error shape.

---

## 7. Tests

### A-02 · HIGH · Baseline suite is red
**Location:** `payment/tests.py:323-337`, `user/tests.py:143-161`
**Issue:** The current tree fails 2 of 50 backend tests. CI runs `python manage.py test`, so it is expected to be red as well (CI has no M-Pesa env either).
**Evidence:**
- `test_uncertain_gateway_response_remains_reconcilable`: `PaymentGatewayError.uncertain` is never reached because the test omits the `MPESA_*` env patch used by the neighboring test; `_required_mpesa_environment()` (`payment/services.py:24`) raises `PaymentProviderNotConfigured` (uncertain=False) → view returns 503 (`payment/views.py:175`), test expects 202.
- `test_registration_rejects_common_passwords`: response contains `non_field_errors: ['This password is too common.']`, test asserts `'password' in response.data`; DRF's `validate_password` raises a non-field error.
**Recommendation:** Fix the payment test (add the env patch; assert the uncertain path) and decide the registration error contract (map password errors to a `password` field key or update the test). Do not leave a red baseline.
**Acceptance criteria:** `manage.py test` is green on the documented Python version; if anything is knowingly red, it is skipped with a linked issue and listed in `AGENTS.md`.

### A-04 · HIGH · No frontend tests or test infrastructure
**Location:** `frontend/package.json`
**Issue:** There is no `test` script, no runner (Vitest/Jest), no React Testing Library, no Playwright. The most intricate UI (auth refresh, offers/payment creation, provider listings) is untested; CI only lints, type-checks, and builds.
**Recommendation:** Add Vitest + Testing Library for components/API client and Playwright for the critical flows (login → browse → offer → payment intent). Start with the auth provider and `apiFetch`.
**Acceptance criteria:** `npm test` runs in CI; at least the auth refresh and one marketplace happy path are covered.

### A-26 · MEDIUM · Test organization and quality
**Location:** `*/tests.py`
**Issue:** Tests live in one `tests.py` per app (466 lines in listing), use hand-built `setUp` instead of factories, share no fixtures/helpers, and have no coverage measurement. `order/tests.py` tests legacy cart/order models rather than API behavior. Tests sometimes assert implementation details (e.g. error keys) that don't match the API contract.
**Recommendation:** Split into `tests/test_<area>.py`, add `factory_boy` factories, enable coverage with a minimum threshold for critical apps (`payment`, `user`, `listing`), and test APIs through the client rather than model internals.
**Acceptance criteria:** Coverage reported in CI; factories reused; no legacy-model-only test file without an API counterpart.

### A-25 · MEDIUM · CI gaps
**Location:** `.github/workflows/quality.yml`
**Issue:** Strong breadth (pip-audit, migration drift, checks, tests, npm audit, lint, tsc, build, Docker builds) but no Python lint/format, no coverage, no frontend tests/e2e, and only one Python/Node version. `npm audit` may fail for reasons unrelated to the change (see the lockfile drift risk).
**Recommendation:** Add `ruff check`/`ruff format --check`, coverage upload with a threshold, frontend tests, and optionally a nightly e2e job. Pin action versions to SHAs for supply-chain safety.
**Acceptance criteria:** One required "verify" job that mirrors the documented local commands.

---

## 8. Agentic readiness

### A-24 · MEDIUM · No single self-verification entrypoint
**Location:** repo root
**Issue:** Commands are scattered across `README.md`, `CONTRIBUTING.md`, and CI. There is no `Makefile`/`justfile`, and `next lint` fails unless `NEXT_PUBLIC_API_BASE_URL` is exported (because `next.config.mjs` throws when `NODE_ENV=production`).
**Evidence:** `next lint` without the env var errors at `frontend/next.config.mjs:4`; with it, it passes.
**Recommendation:** Add a `Makefile` (or `justfile`) with `make check`, `make test`, `make lint`, `make fmt`, `make frontend-check`, `make verify`, and document it in `AGENTS.md`. Make `next.config.mjs` not throw for lint-only runs (or set the env in the script).
**Acceptance criteria:** `make verify` runs everything an agent needs and matches CI.

### A-30 · LOW · Repository collaboration templates are incomplete
**Location:** `.github/`
**Issue:** Only `ISSUE_TEMPLATE/custom.md` exists (a generic template). There is no PR template, no `dependabot.yml`, no `CODEOWNERS`, and no release/changelog process.
**Recommendation:** Add `PULL_REQUEST_TEMPLATE.md` (what changed, how verified, risk), `dependabot.yml` (pip + npm + actions), and `CODEOWNERS` if there is more than one maintainer.
**Acceptance criteria:** PRs get a checklist that mirrors the verification matrix.

---

## 9. Overreach vs missing

### Overreach (more than the product needs)
- **Payment/legacy commerce duplication:** a full M-Pesa intent flow plus a separate cart/order flow plus a legacy `Payment`/`Transaction` ledger. The intent flow is well built; the other two should be retired or integrated (A-05).
- **Legacy profile domain:** `Client`, `Agent`, `Owner`, `Tenant`, `Verification`, `Appointment` overlap with `CustomUser` roles and are mostly unwired (A-14).
- **Two frontend app trees:** legacy `Pages/` routes and components duplicate the modern App Router pages (A-12).
- **A Django `frontend` app entry:** there is no Django frontend code (A-06).
- **Misc artifacts:** `drf.txt`, `npm.txt`, `rental_system.png`, orphan chatbot template, default Next SVGs, unused font, unused npm/python deps.

### Missing (needed for the repo to be workable)
- A filled `AGENTS.md` and a `docs/` set (architecture, API, payments, deployment).
- OpenAPI schema + generated frontend types.
- Python lint/format config and pre-commit.
- Frontend tests (unit + e2e) and coverage reporting.
- A single `Makefile`/`just` verification entrypoint.
- A canonical URL policy and a service layer for listing/user/order.
- An ownership/dependency-direction rule enforced in CI.
- PR template, dependabot, and a documented baseline (green tests).

---

## 10. Hygiene

### A-21 · MEDIUM · `frontend/.env.example` is ignored and untracked
**Location:** `frontend/.env.example`, `frontend/.gitignore` (`.env*`)
**Issue:** The README tells contributors to `cp .env.example .env.local` in `frontend/`, but the example file is caught by `.env*` and is not tracked. A fresh clone cannot follow the documented setup.
**Recommendation:** Add `!.env.example` to `frontend/.gitignore` (and root `.gitignore` if needed), commit the file, and keep real env files ignored.
**Acceptance criteria:** `git ls-files frontend/.env.example` returns the file; no real `.env` is tracked.

### A-22 · MEDIUM · `.gitignore` gaps and noise
**Location:** `.gitignore`
**Issue:** It repeats `__pycache__`/app paths many times, ignores `.venv` without a trailing slash, and misses `.agent/`, `staticfiles/`, `media/` (only `media/media/product_images/` is covered), coverage/cache outputs (`.coverage`, `htmlcov/`, `.pytest_cache/`, `.ruff_cache/`), logs, and editor files. `AGENTS.md`/`.agent/` are currently untracked, so a `git add .` would silently commit review artifacts.
**Recommendation:** Replace with a concise standard Python + Node ignore set; decide explicitly whether `.agent/` is committed (review artifacts) or ignored; add `!.env.example` exceptions.
**Acceptance criteria:** `git status --ignored` contains only real generated artifacts; no accidental review/agent files staged.

### Additional hygiene notes
- No secrets are tracked. `.env.example` contains placeholders only; no private keys or cloud credentials were found in tracked files.
- `db.sqlite3` is a zero-byte ignored local file, not committed.
- `frontend/.next/`, `node_modules/`, and `__pycache__/` are ignored and untracked.
- Largest tracked files are the frontend lockfile and image/font assets (all reasonable except the unused ones listed in A-15).

---

## 11. Proposed target for `AGENTS.md`

Outline, not final text:

1. **Product in one paragraph** - Kenyan real-estate/rental marketplace; roles (seeker, provider, staff); offers → M-Pesa payment intents.
2. **Stack and supported versions** - Python 3.12, Django 5.2, DRF, SQLite dev/PostgreSQL prod, Next.js 14, Node 20.
3. **Repository map** - table like §1, one line per directory, marking generated/ignored dirs.
4. **Setup** - `python -m venv .venv`, activate, `pip install -r requirements.txt`, `cp .env.example .env`, `manage.py migrate`, `cd frontend && npm ci && cp .env.example .env.local`.
5. **Run** - backend `runserver`, frontend `npm run dev`, full stack `docker compose up --build`.
6. **Verification matrix** - exact commands + expected result:
   - fast check: `manage.py check`
   - migration drift: `manage.py makemigrations --check --dry-run`
   - targeted test: `manage.py test listing.tests.PropertyPermissionsApiTest`
   - full backend: `manage.py test`
   - frontend lint: `cd frontend && NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run lint`
   - frontend types: `npx tsc --noEmit`
   - frontend build: `npm run build`
   - known baseline failures (until fixed): the two named tests.
7. **Architecture constraints** - app ownership table; dependency direction (domain apps must not import each other's models; shared utilities in `core`); service-layer rule; URL policy (`/api/v1/` canonical, no duplicate registrations); payment invariants (idempotency key, callback token, state machine, never fabricate success); auth invariants (HttpOnly cookies + CSRF on unsafe methods).
8. **Frontend conventions** - one route tree; `components/{ui,property,layouts}`, `lib/`, `types/`; API calls through `libs/api.ts`; no mock data in production paths.
9. **Task rules** - keep changes scoped; don't edit migrations unless changing models; update `.env.example` when adding settings; add regression tests for bug fixes; run the verification matrix; don't commit `.next`, `node_modules`, `db.sqlite3`, `__pycache__`, or `.env`.
10. **Where to read more** - `README`, `SECURITY`, `CONTRIBUTING`, `docs/`, `.agent/reviews/`.

## 12. Tooling files worth adding

| File | Purpose |
| --- | --- |
| `pyproject.toml` | `[tool.ruff]` (lint + format), `[tool.coverage]`, `requires-python`; optionally `[tool.pytest.ini_options]` |
| `.pre-commit-config.yaml` | ruff, ruff-format, frontend eslint/prettier, trailing whitespace |
| `Makefile` or `justfile` | `check`, `test`, `lint`, `fmt`, `frontend-check`, `verify` |
| `.editorconfig` | LF, UTF-8, 4-space Python / 2-space TS |
| `.python-version`, `frontend/.nvmrc` | Pin runtimes to match CI/Docker |
| `docs/architecture.md`, `docs/api.md`, `docs/payments.md`, `docs/deployment.md` | Replace README sprawl |
| `.github/PULL_REQUEST_TEMPLATE.md` | Change summary + verification checklist |
| `.github/dependabot.yml` | pip, npm, GitHub Actions updates |
| `frontend/vitest.config.ts` + `frontend/app/**/*.test.tsx` | Frontend unit tests |
| `frontend/playwright.config.ts` + `frontend/e2e/` | Critical-flow e2e |
| `frontend/types/generated/api.ts` + generation script | OpenAPI-derived types |
| `.coveragerc` (or pyproject coverage section) | Coverage source/omit/threshold |
| `AGENTS.md` (filled) | Agent contract |

---

## 13. Overreach / remove list

Delete or retire (after confirming nothing depends on them):

- `frontend` entry in `INSTALLED_APPS` (`main/settings.py:74`).
- `listing/viewset.py`, `listing/forms.py` (fully commented).
- `payment/filters.py` (`PaymentFilters` unused).
- `core/models.py` `TimeStampedModel` (or actually use it).
- `user/permissions.py` (empty) or fill it.
- `listing/admin.py` `PaymentAdmin`/`TransactionAdmin` (unregistered, invalid fields).
- `user/views.py` `ChangeUserTypeView` (unrouted) and `AppointmentView` (stub) - or implement + route them.
- Legacy `Payment`/`Transaction` models once the intent ledger is the source of truth (or freeze them explicitly).
- `order` cart/checkout flow if offers are the product path (or integrate it).
- Legacy profile models (`Client`, `Agent`, `Owner`, `Tenant`, `Verification`, `Appointment`) if they are not on the roadmap.
- Legacy duplicate URL aliases (`propertylist/`, `payment/payment`, `transactions` without slash, `notifications`, `register/`, `login/`, duplicate `tenant-profile`).
- Frontend: legacy `Pages/` tree (after redirects are consolidated), `data/properties.ts`, `type/property.ts`, `ui/PropertyCard.tsx`, `ui/Cardproperties.tsx`, `ui/alert.tsx`, `ui/label.tsx`, `ui/select.tsx`, `Pagination.tsx`, `property/PropertyList.tsx`, `property/filters.tsx`, `Pages/Search/Property-search.tsx`, 0-byte files.
- Tracked junk: `listing/drf.txt`, `user/npm.txt`, `listing/rental_system.png`, `templates/frontend/chatbot.html`, default `frontend/public/*.svg`, `frontend/app/fonts/Lusitana-Regular.ttf`.
- Unused dependencies: `django-crispy-forms`, `django-widget-tweaks`, `channels`, one of the two phone libraries; `next-auth`, `heroicon`, `heroicons`, `lib-utils-ts` (verify before removing `daisyui`).

## 14. Keep - this is good

- **Payment intent design** (`payment/services.py`, `payment/views.py`, `payment/models.py`): provider abstraction, idempotency keys, callback token + TTL, size limits, provider-ID/amount/phone/receipt validation, immutable ledger rows, throttle + system checks. This is the strongest part of the repo.
- **Cookie JWT auth** (`user/authentication.py`): HttpOnly cookies, CSRF enforcement on unsafe methods, rotation/blacklist, and tests covering it.
- **Permission classes** (`listing/permissions.py`) and the provider-approval workflow (`user/views.py`), including the moderation state machine.
- **Marketplace tests**: listing offer/inquiry/permission tests and payment callback tests cover real rules (concurrent acceptance, ownership, idempotency).
- **Health endpoint** (`core/views.py`) with DB readiness and a 503 path.
- **Production-aware settings**: SECRET_KEY validation, secure cookie/HSTS configuration, S3 storage, Redis cache check.
- **Ops breadth**: `Dockerfile`, `docker-compose.yml`, `scripts/backup_postgres.sh`, and the CI quality workflow (migration drift, audits, checks, tests, frontend lint/tsc/build, container builds).
- **Documentation effort**: `README`, `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, and `.env.example` are substantive.
- **Frontend core**: `app/libs/api.ts` (typed fetch wrapper, CSRF bootstrap, error type), `Pages/API/authCheck.tsx` (cookie-session provider with refresh), `type/api.ts`, and the modern pages (`properties`, `properties/[slug]`, `saved`, `offers`, `provider/listings`, `login`, `register`).
- **Migration discipline**: `makemigrations --check` passes, and the uncommitted payment migration is present.
