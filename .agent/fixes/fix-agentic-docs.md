# Fix log - agentic readiness and docs/tooling drift

Workstream: `fix-agentic-docs` (wave 1). No commits were made; changes stay in
the working tree.

## Status per finding

### `.agent/reviews/architecture.md`

| ID | Status | What was done |
| --- | --- | --- |
| A-01 | fixed | `AGENTS.md` replaced with a real contract: product, stack/versions, repo map, setup, run, verification matrix, architecture constraints, frontend conventions, task rules, review-artifact locations. |
| A-03 | fixed | Added `pyproject.toml` (`[tool.ruff]`, lint selection, coverage), `.pre-commit-config.yaml` (ruff, ruff-format, whitespace/EOF, frontend eslint), `.editorconfig`. Formatter config exists but the backend was intentionally not reformatted. |
| A-21 | fixed | `frontend/.gitignore` now has `!.env.example`; the root ignore has `!**/.env.example`. `frontend/.env.example` is stageable again. |
| A-22 | fixed | `.gitignore` rewritten as a concise Python + Node set (env files with example exceptions, staticfiles/media/backups, caches, coverage, logs, editors, `.next`, `node_modules`). `.agent/reviews` and `.agent/fixes` stay tracked; `.agent/pentest/artifacts/` is ignored (documented in AGENTS.md). |
| A-23 | fixed | README reduced to 107 lines (overview, quickstart, verification, links). New `docs/architecture.md`, `api.md`, `payments.md`, `deployment.md`, `development.md`. Frontend README rewritten. |
| A-24 | fixed | Added `Makefile` with `check`, `test`, `test-app`, `lint`, `fmt`, `migrate-check`, `frontend-lint`, `frontend-types`, `frontend-build`, `frontend-check`, `verify`; documented in AGENTS.md. |
| A-27 | partially fixed | Conventions documented in AGENTS.md and enforced for Python by ruff. Existing backend violations are kept as app-scoped `per-file-ignores` (see below); frontend naming is only documented, not lint-enforced. |
| A-30 | fixed | Issue forms (`bug_report.yml`, `feature_request.yml`), fixed `custom.md` metadata, `config.yml`, `PULL_REQUEST_TEMPLATE.md`, `dependabot.yml` (pip/npm/actions). No `CODEOWNERS` - maintainer list is unknown. |

### `.agent/reviews/docs-ops.md`

| ID | Status | What was done |
| --- | --- | --- |
| D-01 | fixed | README quickstart is linear: prerequisites, venv create/activate, pip install, `cp .env.example .env`, migrate, runserver (:8000), then frontend `npm ci`, `cp .env.example .env.local`, `npm run dev` (:3000). |
| D-02 | fixed | Same as A-01. |
| D-03 | fixed | Clone URL is now `https://github.com/bytecodediary/hello.git` in README and CONTRIBUTING (matches `git remote -v`). |
| D-07 | fixed | `.env.example` regrouped and completed. Cross-checked every `config(...)` in `main/settings.py`: the six missing keys (`AUTH_ACCESS_COOKIE`, `AUTH_REFRESH_COOKIE`, `AUTH_COOKIE_SAMESITE`, `MEDIA_URL`, `MEDIA_ROOT`, `AWS_S3_SIGNATURE_VERSION`) plus `NEXT_PUBLIC_API_BASE_URL` are now present. `frontend/.env.example` refreshed. The example file was loaded through python-dotenv and `manage.py check` passed with it. |
| D-08 | fixed | `NEXT_PUBLIC_API_BASE_URL` requirement documented in frontend README, README, AGENTS.md, docs/development.md and the Makefile default. |
| D-10 | fixed | Interactive Map and OAuth claims removed; direct messaging marked as roadmap; Nginx claim removed (Docker + Gunicorn documented). |
| D-11 | fixed | CONTRIBUTING rewritten: correct clone URL, venv/.env/migrate setup, frontend commands run from `frontend/`, verification matrix, style section matches ruff/ESLint, links to the real docs. |
| D-13 | fixed | Five docs created and linked from the README. |
| D-14 | fixed | Duplicate migration steps and the dangling sentence are gone; PostgreSQL/production detail moved to `docs/deployment.md`, which includes a troubleshooting table for the real settings errors. |
| D-15 | fixed | SECURITY.md now points at GitHub private advisories first and `security@greywolfx.com` second; CoC uses `conduct@greywolfx.com`. Caveat: mailbox existence/monitoring cannot be verified from the repo. |
| D-16 | fixed | Placeholder metadata replaced, bug/feature issue forms and `config.yml` added, PR template added. |
| D-18 | fixed | `frontend/README.md` is now project-specific (Node 20, env, scripts, layout, Docker). |
| D-20 | fixed | Contributor Covenant attribution updated to 2.1 (pledge wording updated) and the personal Gmail replaced with a role address. |
| D-21 | partially fixed | Canonical product name is now **Nyumba** (repository `hello`) in README/AGENTS/docs. `frontend/app/layout.tsx` metadata is outside this workstream's scope, so the frontend name may still differ until that owner updates it. |
| D-24 | fixed | `CHANGELOG.md` added with an Unreleased section. |

### `.agent/reviews/frontend.md`

| ID | Status | What was done |
| --- | --- | --- |
| F-58 | fixed | `frontend/README.md` rewritten (Node version, `npm ci`, env, dev/lint/tsc/build, layout, Docker). |

## Ruff configuration notes

`ruff check .` passes. To avoid rewriting the backend (owned by other
workstreams in this wave):

- `E501` is ignored globally: the backend has many long lines and has not been
  reformatted as a whole. `make fmt` formats files you pass to it.
- `per-file-ignores` are scoped per app for the rules that app actually trips
  (`I001`, `DJ008`, `DJ012`, `F401`, `F811`, `UP017`, `B904`), with a comment
  saying to remove them as the apps are cleaned up.
- Migrations are excluded from ruff.

## Review follow-up

- **O-1 - fixed:** `.env.example` had the Frontend block duplicated (two
  identical `NEXT_PUBLIC_API_BASE_URL` sections). It now has a single clearly
  commented Frontend section that points at `frontend/.env.example`.
- **O-2 - fixed:** the Makefile exported `SECRET_KEY`/`DEBUG` even when `.env`
  existed, and since python-dotenv does not override process env, `make check`
  ignored `.env`. The exports are now inside
  `ifeq (,$(wildcard .env))`, with `?=` so a caller-provided value still wins.
  Verified: without `.env` `make check` passes; with a temporary `.env`
  (`DEBUG=False`, valid `SECRET_KEY`) make exports nothing, `make check` passes
  and Django reports `DEBUG = False` with the `.env` secret; `DEBUG=True make
  ...` still overrides. The temporary `.env` was removed afterwards.

## Commands run

Verified successfully:

- `make check` (`manage.py check`)
- `make migrate-check` (`makemigrations --check --dry-run` -> "No changes detected")
- `make lint` (`ruff check .` -> "All checks passed!")
- `make frontend-lint` (`next lint` -> no warnings/errors)
- `make frontend-types` (`tsc --noEmit`) - passed before the concurrent
  frontend workstream started editing; see "Not verified" below.
- `make test-app APP=core` (2 tests, OK)
- `make fmt FILES=/tmp/opencode/fmt_probe.py` and
  `ruff format --check /tmp/opencode/fmt_probe.py`
- `manage.py migrate --plan`, `manage.py runserver` + `GET /health/` -> 200
  `{"status": "ok", "database": "ok"}`
- `.env.example` parsed with python-dotenv and loaded into `manage.py check`
- YAML parse of pre-commit, Dependabot and issue-form files
- Internal markdown links from README/AGENTS/CONTRIBUTING/SECURITY/CoC/docs/
  frontend README all resolve

## Not verified (and why)

- `make test` / `make verify`: the full backend suite was not run because
  another workstream is changing backend code in parallel (per the brief).
  At the 2026-12 review baseline two tests were red; AGENTS.md says a red
  suite is not acceptable.
- `make frontend-build`: not run (slow, and another workstream edits
  `frontend/app/**`).
- The last `make frontend-types` run failed with
  `PropertyList.tsx(2,26): Cannot find module './PropertCard'` - a transient
  state from the concurrent frontend workstream (that file is on the review's
  removal list). An earlier run passed and this workstream changed no frontend
  source.
- `npm run dev`, `docker compose up --build`: long-running / no Docker assumed;
  not started.
- `python3.12 -m venv .venv` from scratch: the existing `.venv` is Python 3.14
  on this machine (canonical is 3.12, documented). Recreating it would disrupt
  the shared checkout, so setup was documented rather than re-executed.
- Pre-commit hooks were not executed (pre-commit is not installed); their
  configuration was YAML-validated only.
- Mailbox existence for `security@greywolfx.com` / `conduct@greywolfx.com`
  cannot be verified from the repository.
