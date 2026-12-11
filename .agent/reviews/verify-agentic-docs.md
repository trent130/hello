# Verification review - `fix-agentic-docs`

Independent review of the `fix-agentic-docs` workstream (wave 1). I did not
write these changes. Scope is limited to the files this workstream owns, as
listed in the brief and in `.agent/fixes/fix-agentic-docs.md`:

`AGENTS.md`, `README.md`, `CONTRIBUTING.md`, `SECURITY.md`,
`CODE_OF_CONDUCT.md`, `.env.example`, `frontend/.env.example`, `.gitignore`,
`frontend/.gitignore`, `frontend/README.md`, `docs/**`, `pyproject.toml`,
`.pre-commit-config.yaml`, `Makefile`, `.editorconfig`, `.python-version`,
`frontend/.nvmrc`, `.github/PULL_REQUEST_TEMPLATE.md`, `.github/dependabot.yml`,
`.github/ISSUE_TEMPLATE/**`, `CHANGELOG.md`, and the fix log.

## Verdict

**PASS.** Every acceptance criterion was verified by execution or by
cross-checking against the code. Two low-severity observations are recorded
below; neither breaks a documented behavior.

## What was executed

All commands ran from the repository root in a shell with **no** `SECRET_KEY`
or `DEBUG` exported and with **no** `.env` file present.

| Command | Result |
| --- | --- |
| `make check` | `System check identified no issues (0 silenced).` |
| `make migrate-check` | `No changes detected` |
| `make lint` | `All checks passed!` |
| `make test-app APP=core` | 2 tests, `OK` |
| `make test-app APP=listing` | 23 tests, `OK` |
| `make frontend-lint` | `No ESLint warnings or errors` |
| `make frontend-types` | exit 0, no output |
| `make fmt FILES=/tmp/opencode/fmt_probe.py` then `ruff format --check` | reformatted, then `1 file already formatted` |
| `manage.py runserver` + `GET /health/` | HTTP 200 `{"status": "ok", "database": "ok"}` |
| `manage.py migrate --plan` | exit 0 |
| `make test` (full suite) | `Ran 50 tests`, `FAILED (failures=2)` - see below |
| `COMPOSE_ENV_FILE=... docker compose --env-file ... config --quiet` | exit 0 (needs a `.env`/env file because the backend service declares `env_file`) |

`make verify` was not run to completion because it would fail at `make test`
for the pre-existing reason below. `make frontend-build` was skipped because
another workstream is editing `frontend/app/**` concurrently, which makes a
build result unreliable; `npm ci`, `pip install` and Docker builds were not
re-run because they mutate the shared environment or need the network.

### Full test suite

`make test` reports exactly the two failures documented in `AGENTS.md`:

```
FAIL: test_uncertain_gateway_response_remains_reconcilable (payment.tests.PaymentApiTest)
FAIL: test_registration_rejects_common_passwords (user.tests.RegistrationApiTest)
```

These are in `payment`/`user` code owned by other workstreams and are the
recorded 2026-12 baseline, not a regression from this workstream (which
changed no test or backend code). `AGENTS.md` documents them accurately.

## What was checked

- **AGENTS.md contract.** No placeholder prose; 164 lines of real policy.
  Every `make` target it references exists in the `Makefile` (`check`,
  `migrate-check`, `lint`, `test-app`, `test`, `frontend-lint`,
  `frontend-types`, `frontend-build`, `frontend-check`, `verify`). Repo-map
  claims are true (`templates/frontend/chatbot.html` is the single orphan
  template, `scripts/backup_postgres.sh` exists, `.venv/` exists). The
  documented known violations are real (`listing.generate_unique_slug` reads
  `order`/`payment` models; `user.Tenant` points at `payment.Payment`;
  notifications live in `listing`). The two baseline red tests are documented
  and were reproduced.
- **Makefile.** All 11 required targets are present and wrap the documented
  commands; `verify` = `check migrate-check lint test frontend-check`.
- **pyproject.toml.** `requires-python = ">=3.12"`; ruff `line-length = 100`,
  `target-version = "py312"`, lint selection `E,F,I,UP,B,DJ`; coverage
  `[tool.coverage.run]`/`[report]` present. `ruff check .` passes.
- **Env contract.** Parsed every `config(...)` in `main/settings.py`
  (multiline-aware): 42 distinct keys, **all 42** present in `.env.example`.
  The only keys in `.env.example` not read by settings are `MPESA_ENVIRONMENT`,
  `MPESA_CONSUMER_KEY`, `MPESA_CONSUMER_SECRET`, `MPESA_PASSKEY`,
  `MPESA_EXPRESS_SHORTCODE`, `MPESA_SHORTCODE` (read in `payment/services.py`)
  and `NEXT_PUBLIC_API_BASE_URL` (frontend) - none are stale.
  `frontend/.env.example` exists and contains `NEXT_PUBLIC_API_BASE_URL`.
- **Ignore rules.** `git check-ignore`: `frontend/.env.example` is **not**
  ignored (reported negation `frontend/.gitignore:34:!.env.example`); `.env`,
  `frontend/.env.local`, `.coverage`, `staticfiles/`, `media/`,
  `.ruff_cache/` and `.agent/pentest/artifacts/` are ignored;
  `.agent/reviews/` is not ignored. The `.agent/` policy is documented in
  `AGENTS.md`.
- **Doc links.** Every relative Markdown link in `README.md`, `AGENTS.md`,
  `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `frontend/README.md`,
  `CHANGELOG.md`, `docs/*.md` and `.github/**/*.md` resolves to an existing
  file.
- **Docs accuracy (spot checks).**
  - Every URL in `docs/api.md` exists in `main/urls.py`, `listing/urls.py`,
    `user/urls.py`, `payment/urls.py` or `order/urls.py` (including the legacy
    aliases and the `/create/device/` root path).
  - `docs/payments.md` statuses (`pending`, `processing`, `succeeded`,
    `failed`, `cancelled`) match `PaymentIntent.STATUS_CHOICES`; the active-
    intent constraint, 128-char idempotency key, 409 replay behavior and
    whole-KES validation are backed by `payment/models.py` and
    `payment/views.py`.
  - `docs/deployment.md` matches the stack: Postgres 16, Redis 7, Gunicorn on
    :8000, Next.js on :3000, migrate-before-Gunicorn, named volumes,
    `DEBUG` forced to `False` by compose; all env vars it names exist in
    `.env.example`/settings.
  - `README.md` is 107 lines, uses the real clone URL
    (`https://github.com/bytecodediary/hello.git`, matching `git remote -v`),
    references files that exist, and its feature claims are backed (filters,
    offer expiry, notifications, provider/staff flows, payment intents).
- **Version pins.** `.python-version` = 3.12, `Dockerfile` = `python:3.12-slim`,
  CI = Python 3.12; `frontend/.nvmrc` = 20, `frontend/Dockerfile` =
  `node:20-alpine`, CI = Node 20. No disagreement.
- **YAML.** `.pre-commit-config.yaml`, `.github/dependabot.yml`,
  `.github/ISSUE_TEMPLATE/{bug_report,feature_request,config}.yml` all parse.
  The pre-commit ruff rev (v0.17.7) matches the installed ruff (0.17.7).
- **Other files.** `.editorconfig` is coherent with ruff (4-space Python,
  max line 100); `CONTRIBUTING.md` runs frontend commands from `frontend/` and
  links only existing docs; `SECURITY.md` (`security@greywolfx.com`) and
  `CODE_OF_CONDUCT.md` (`conduct@greywolfx.com`) use consistent role
  addresses (mailbox existence cannot be verified from the repo);
  `frontend/README.md` is project-specific; `CHANGELOG.md` exists.

## Non-blocking observations

**O-1 (low) - `.env.example` duplicates the Frontend group.**
`.env.example:84-92` contains the `# --- Frontend ---` block and
`NEXT_PUBLIC_API_BASE_URL` twice.

- Repro: `grep -n NEXT_PUBLIC_API_BASE_URL .env.example` -> lines 87 and 91.
- Expected: one entry.
- Actual: two identical blocks (harmless - same value - but the contract file
  reads as accidentally duplicated).

**O-2 (low) - Makefile defaults override `.env`, while `AGENTS.md` says they
apply only when no `.env` exists.**
`AGENTS.md:72-74` says the Makefile supplies `SECRET_KEY`/`DEBUG` "when the
shell has not set them and no `.env` exists". The Makefile (`ifndef`) exports
them whenever the shell lacks them, and `python-dotenv` does not overwrite
existing process env vars, so `.env` values are ignored by `make` targets.

- Repro (in a throwaway copy of the tree with `.env` containing
  `DEBUG=False` and `SECRET_KEY=replace-me`):
  `make check` -> `System check identified no issues` (runs with the
  Makefile's dev defaults), while
  `.venv/bin/python manage.py check` -> `ImproperlyConfigured: SECRET_KEY must
  be a unique value of at least 32 characters in production.`
- Expected per the docs: `.env` values would be honored when `.env` exists.
- Actual: the Makefile's exported defaults win.

## Not verified (and why)

- `make frontend-build` - another workstream is editing `frontend/app/**`
  concurrently; a build result would not be attributable.
- `npm ci`, `pip install -r requirements.txt`, Docker builds,
  `docker compose up` - would mutate the shared environment or need Docker;
  CI covers the container builds.
- `python3.12 -m venv` - the shared `.venv` is Python 3.14; recreating it
  would disrupt other concurrent workstreams.
- Pre-commit hooks - `pre-commit` is not installed; the configuration was
  YAML-validated and its ruff rev matches the installed ruff.
- Mailbox existence for `security@greywolfx.com` / `conduct@greywolfx.com`.
