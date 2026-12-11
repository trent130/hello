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

### Changed

- README/CONTRIBUTING/SECURITY/Code of Conduct refreshed; the product is
  documented as Nyumba (repository `hello`).
- `.env.example` now documents every setting read by the backend, including
  auth cookie names, media settings and the S3 signature version.
- `.gitignore` consolidated for Python + Node; `frontend/.env.example` is
  tracked again.

### Fixed

- Payment intent hardening: callback validation (token, provider request IDs,
  amount, phone, receipt, size), idempotency and reconciliation states,
  throttling, and immutable ledger writes.
- Cookie JWT authentication enforces CSRF on unsafe requests and rotates /
  blacklists refresh tokens.
- Settings reject insecure production values (weak `SECRET_KEY`, invalid
  `CACHE_URL`, missing `DB_NAME`) and support secure cookie/HTTPS defaults.
- Frontend API client and Next.js security headers.

Earlier history is in the git log; review findings are in `.agent/reviews/`.
