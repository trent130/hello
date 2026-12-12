# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project aims to follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Repository contract in `AGENTS.md`, developer docs in `docs/`, and a
  `Makefile` with a single verification entrypoint (`make verify`).
- Ruff lint/format configuration (`pyproject.toml`), pre-commit hooks,
  `.editorconfig`, and pinned runtime versions (`.python-version`,
  `frontend/.nvmrc`).
- GitHub collaboration templates: issue forms, PR template and Dependabot.
- Admin network allowlist (`ADMIN_ALLOWED_NETWORKS`) with a fail-closed
  middleware, and `__Host-` prefixes for secure access/session/CSRF cookies.
- FCM push delivery (disabled by default through `FCM_PUSH_ENABLED`), an
  owner-only payment intent cancel endpoint and a `reconcile_payment_intents`
  management command.
- Frontend Vitest suite, a same-origin backend proxy, mobile navigation, and
  shared design tokens.

### Changed

- Backend dependencies are fully pinned and upgraded (Django 5.2.20,
  DRF 3.18.3, Pillow 13, PyJWT 2.15.1, urllib3 2.8); `pip-audit` reports no
  known vulnerabilities.
- Legacy API aliases now answer with `Deprecation`/`Sunset` headers and are
  logged; the canonical surface is under `/api/v1/`.
- Passwords now use Argon2; existing PBKDF2/BCrypt/Scrypt hashes still verify
  and are upgraded on the next login.
- README/CONTRIBUTING/SECURITY/Code of Conduct refreshed; the product is
  documented as Nyumba (repository `hello`).
- `.env.example` now documents every setting read by the backend, including
  auth cookie names, media settings and the S3 signature version.
- `.gitignore` consolidated for Python + Node; `frontend/.env.example` is
  tracked again.

### Removed

- The cart/order commerce stack. `PaymentIntent` is the single source of truth
  for money and `Payment`/`Transaction` are an append-only callback-written
  ledger; `/order/...` answers 410 Gone with a Sunset header for one release.
- Legacy profile models (`Owner`, `Client`, `Agent`, `Tenant`, `Verification`,
  `Appointment`) and their endpoints. **Data-loss migration**: back up the
  database before upgrading. `CustomUser.user_type`/`provider_status` are the
  role model.
- Unused dependencies (`channels`, `django-crispy-forms`,
  `django-widget-tweaks`, the duplicate phone library) and dead modules.

### Fixed

- Payment lifecycle: stale intents are expired before retry, late successful
  callbacks are verified and recorded, the Safaricom confirmation call runs
  outside row locks, and `Payment` history is `PROTECT`ed against listing
  deletion (409 instead of cascading).
- Cart/checkout correctness before retirement (atomic checkout, unique slugs),
  provider offer updates, and profile endpoints that could return 500.
- Registration returns field-keyed errors; owner phone numbers are no longer
  exposed anonymously in listing payloads.
- Cookie JWT authentication enforces CSRF through a public API, scopes the
  refresh cookie to its endpoint, rotates/blacklists refresh tokens, and
  `UserAdmin` no longer exposes the password hash as editable text.
- Frontend CSRF bootstrap, single-flight 401 refresh, CSP split for dev/prod,
  unguarded hover states, focus rings, reduced motion, and touch targets.
- Settings reject insecure production values (weak `SECRET_KEY`, invalid
  `CACHE_URL`, missing `DB_NAME`) and support secure cookie/HTTPS defaults.
- Containers and CI: dockerignore coverage, atomic backup script, least
  privilege, ruff, compose validation and changed-files format gate.

Earlier history is in the git log; review findings are in `.agent/reviews/`.
