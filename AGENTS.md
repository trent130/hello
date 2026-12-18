# AGENTS.md - repository contract

This file is the working contract for humans and agents in this repository.
Keep it current: if you change commands, versions, boundaries or invariants,
update this file in the same change.

## Product

**Nyumba** (repository name: `hello`) is a Kenyan real-estate marketplace.
Seekers browse and save listings, inquire about properties and make offers;
providers list and manage properties and respond to inquiries/offers; staff
moderate listings and review provider applications. Accepted offers can be paid
through M-Pesa payment intents. Django REST Framework serves the API; a
Next.js App Router app is the UI.

## Stack and supported versions

- **Backend:** Python 3.12, Django 6.1, Django REST Framework, SimpleJWT,
  django-filter, django-cors-headers, WhiteNoise, Django Storages (S3).
- **Frontend:** Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS.
- **Database:** SQLite for local development; PostgreSQL in Docker/production.
- **Cache:** local memory by default; Redis (`CACHE_URL`) in production.
- **Runtime versions are canonical:** Python **3.12** (`.python-version`,
  Docker, CI) and Node **22** (`frontend/.nvmrc`, Docker, CI). A local `.venv`
  may use a newer Python; do not depend on version-specific behavior.

## Repository map

| Path | Role |
| --- | --- |
| `main/` | Django project config: `settings.py`, root `urls.py`, WSGI/ASGI. |
| `user/` | Custom user, cookie JWT auth, provider applications, legacy profile models. |
| `listing/` | Properties, images, features, favorites, inquiries, offers, notifications. |
| `order/` | Legacy cart/order checkout flow (not connected to payment intents). |
| `payment/` | Money: `PaymentIntent` + M-Pesa gateway, immutable `Payment`/`Transaction` ledger. |
| `core/` | Shared infrastructure: health endpoint, system checks, `TimeStampedModel`. |
| `frontend/` | Next.js UI. **Not** a Django app. |
| `templates/` | Django templates (currently one orphan file). |
| `scripts/` | Ops scripts (`backup_postgres.sh`). |
| `docs/` | Architecture, API, payments, deployment and development docs. |
| `.agent/reviews/` | Tracked review reports (read these for known issues). |
| `.agent/fixes/` | Tracked fix logs written by fix agents. |
| `.agent/pentest/artifacts/` | Ignored raw pentest output. |

## Setup

The local virtualenv is `.venv/` (already present in a working checkout).
Recreate it from a fresh clone:

```bash
python3.12 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # then edit SECRET_KEY etc. if needed
python manage.py migrate
cd frontend && npm ci && cp .env.example .env.local && cd ..
```

`.env` is git-ignored; `.env.example` is the documented contract. Every setting
read by `main/settings.py` must appear there (grouped, with a safe default).

## Run

```bash
python manage.py runserver        # API on http://127.0.0.1:8000
cd frontend && npm run dev        # UI on http://localhost:3000
docker compose up --build        # full stack (needs .env; see docs/deployment.md)
```

## Verification matrix

Prefer `make` targets - they wrap the exact commands below. The Makefile
supplies development `SECRET_KEY`/`DEBUG` defaults when the shell has not set
them and no `.env` exists.

| Check | Command | Expected |
| --- | --- | --- |
| Django checks | `make check` | `System check identified no issues` |
| Migration drift | `make migrate-check` | `No changes detected` |
| Python lint | `make lint` | `All checks passed!` |
| Python format (changed files) | `.venv/bin/ruff format --check <files>` | no reformat needed |
| Targeted tests | `make test-app APP=listing` | tests pass |
| Full backend suite | `make test` | all tests pass |
| Coverage ratchet | `make coverage` | total coverage >= 80% (baseline 80.89%; never lower it) |
| OpenAPI schema | `make schema-check` | `docs/openapi.yaml` is unchanged after regeneration |
| Line limits | `make line-guard` | no code file over 500 lines |
| Frontend lint | `make frontend-lint` | `No ESLint warnings or errors` |
| Frontend types | `make frontend-types` | no output |
| Frontend build | `make frontend-build` | build succeeds |
| E2E smoke tests | `make e2e` | Playwright smoke set passes (starts both servers on a throwaway DB) - run separately, not part of `verify` |
| Everything | `make verify` | all of the above except the e2e smoke set pass |

Notes:
- The frontend commands run inside `frontend/`; `NEXT_PUBLIC_API_BASE_URL` must
  be set for lint/build (the Makefile defaults it to `http://127.0.0.1:8000`).
- The 2026-12 review baseline had two red tests
  (`payment.tests.PaymentApiTest.test_uncertain_gateway_response_remains_reconcilable`,
  `user.tests.RegistrationApiTest.test_registration_rejects_common_passwords`).
  A red suite is never acceptable; fix or explicitly skip with a linked issue.
- Docker image builds run in CI; `docker compose config` validates the local
  stack and is not part of `make verify`.

## Architecture constraints

**App ownership.** `main` owns configuration and the URL root; `user` owns
identity/auth; `listing` owns the marketplace domain; `payment` owns money;
`order` owns the legacy commerce flow; `core` owns shared infrastructure.

**Dependency direction.** `core` must not import domain apps. Domain apps must
not import each other's models directly - put shared helpers in `core` or call
through a service. Known pre-existing violations (`generate_unique_slug`
reaching into `order`/`payment`, `user.Tenant -> payment.Payment`, notifications
living in `listing`) are backlog, not precedent: do not add new ones.

**Service-layer rule.** Views parse, authorize and serialize. Offer/inquiry/
payment state transitions and anything that mutates several models or sends
email belong in a service function inside one transaction. `payment/services.py`
is the reference implementation.

**URL policy.** New endpoints go under `/api/v1/...` inside their app prefix and
get a unique route name. Legacy aliases (`propertylist/`, `payment/payment`,
`notifications`, duplicate `tenant-profile`, ...) exist only for compatibility:
do not extend them and do not add new duplicates.

**Payment invariants.**
- Money records (`Payment`, `Transaction`, `PaymentIntent` history) are
  immutable; never edit them after creation.
- Never fabricate a successful payment. Success requires a validated provider
  callback (callback token, provider request IDs, amount, phone, receipt).
- Creating an intent requires `Idempotency-Key` and an accepted offer owned by
  the caller.
- Collection stays disabled (`PAYMENT_PROVIDER=disabled`) unless the full
  M-Pesa configuration, HTTPS callback URL and reconciliation are in place.

**Auth invariants.** JWTs live in HttpOnly cookies (names from
`AUTH_ACCESS_COOKIE`/`AUTH_REFRESH_COOKIE`), never in JS/localStorage. Unsafe
requests authenticated by cookie must pass CSRF. Refresh tokens rotate and are
blacklisted. Do not weaken cookie, CSRF or throttle settings.

## Frontend conventions

- One route tree under `frontend/app/` (App Router); do not add a second tree.
- Follow `docs/design-system.md`: compose the primitives in
  `frontend/app/Components/ui/` and use semantic tokens (`bg-surface`,
  `text-muted-foreground`, `border-border`, `bg-brand`, ...) - no raw palette
  classes or hex colors in pages.
- The interface is drawn as a **survey sheet**: paper surfaces, hairline rules,
  a registry-red brand, `font-display` (Zilla Slab) for headings,
  `font-sans` (IBM Plex Sans) for body, `font-mono` (IBM Plex Mono) for
  annotations. Fonts are self-hosted woff2 in `frontend/app/fonts/` because the
  CSP is `font-src 'self'`.
- Structural labels carry real information. `SectionHeading` takes a `reference`
  (a sheet number, a count, a status); `TitleBlock` states facts. Do not add
  decorative kickers, uppercase eyebrows, `->`/`→` link suffixes or
  middle-dot meta strings.
- Reusable UI in `frontend/app/Components/`, API client in
  `frontend/app/libs/api.ts`, shared types in `frontend/app/type/`.
- All HTTP goes through `libs/api.ts` (typed errors, CSRF bootstrap,
  `credentials: "include"`); no ad-hoc `fetch` in pages.
- `NEXT_PUBLIC_API_BASE_URL` is required for production-mode commands; use
  HTTPS outside localhost. No mock data on production paths.

## Task rules

- Follow the global operating policy. Keep changes narrowly scoped and
  preserve existing conventions; no repo-wide "cleanup" passes.
- Respect the line limits: at most 500 lines per code file and 1,000 changed
  lines per commit. Split oversized modules into a package named after the
  original module (`foo.py` -> `foo/`), never loose sibling files. See
  `docs/line-limits.md`.
- Adding a setting? Update `.env.example` (and `frontend/.env.example` for
  frontend variables) in the same change.
- Bug fix? Add regression coverage. Behavior change? Update the affected docs.
- Never commit generated artifacts or secrets: `.env`, `db.sqlite3`, `media/`,
  `staticfiles/`, `.next/`, `node_modules/`, `__pycache__/`, coverage output.
- Do not edit migrations by hand or edit an already-applied migration; change
  the model and run `makemigrations`.
- Run the verification matrix before declaring work done, and review your
  final diff.

## Where to read more

`README.md` (quickstart), `docs/` (`architecture.md`, `api.md`, `payments.md`,
`deployment.md`, `development.md`), `CONTRIBUTING.md`, `SECURITY.md`,
`CODE_OF_CONDUCT.md`, and the review reports in `.agent/reviews/`.
