# Fix log - containers, CI and operational scripts

Workstream: Docker/Compose/CI/scripts. Findings from `.agent/reviews/docs-ops.md`
and `.agent/reviews/architecture.md`.

Files touched: `.dockerignore`, `frontend/.dockerignore` (new), `frontend/Dockerfile`,
`docker-compose.yml`, `scripts/backup_postgres.sh`, `.github/workflows/quality.yml`.

## Status per finding

| ID | Status | What was done / why deferred |
| --- | --- | --- |
| D-04 | fixed | Added `frontend/.dockerignore` (node_modules, .next, out, build, coverage, .env*, *.tsbuildinfo, npm/yarn debug logs, .git, .vercel, .DS_Store). It does not exclude anything the Dockerfile copies: `package.json`, `package-lock.json`, `next.config.mjs`, `tsconfig.json`, `tailwind.config.ts`, `postcss.config.mjs`, `.eslintrc.json`, `app/`, `public/`. |
| D-06 | fixed | Extended root `.dockerignore`: `.venv`, `backups`, `.agent`, `.env.*`, `*.sqlite3`, coverage/cache artifacts (`.pytest_cache`, `.ruff_cache`, `.mypy_cache`, `.coverage*`, `htmlcov`, `coverage.xml`), and kept `media`, `staticfiles`, `frontend/node_modules`, `frontend/.next`. Backend build needs only `requirements.txt`, `manage.py`, app packages, `main/`, `templates/` and optionally `static/` - none are excluded. Follow-up outside my scope: `backups/` is still absent from `.gitignore`. |
| D-09 | fixed | Rewrote `scripts/backup_postgres.sh`: `set -euo pipefail`, `umask 077` before `mkdir`, `pg_dump` presence check, clear `PGDATABASE`/`PGUSER`/`PGHOST` errors, dump written to `mktemp` partial file, EXIT trap removes it on any failure, non-empty check, optional `pg_restore --list` verification, `mv -n` publish so an existing backup is never overwritten or deleted. `chmod +x` applied. `shellcheck` is not installed on this machine, so it was not run. |
| D-12 | fixed | Added top-level `permissions: contents: read`, a concurrency group, a `python-lint` job, and a `compose` job (`docker compose config --quiet` with a CI `.env`). Kept `pip-audit` and both Docker image build jobs. `pyproject.toml` (ruff config) lands from the other fixer's workstream - it is present now and `ruff check .` passes against it. **Round 2 (reviewer FAIL, B-1):** the job no longer runs `ruff format --check .` over the whole tree. It keeps `ruff check .` repo-wide and format-checks only changed Python files, matching the AGENTS.md verification matrix: checkout with `fetch-depth: 0`, base = `origin/${{ github.event.pull_request.base.ref }}` on PRs else `HEAD^` (guarded when the base is unavailable, e.g. initial commit), then `git diff --name-only --diff-filter=ACMR "$base" -- '*.py' | xargs -r python -m ruff format --check --force-exclude`, with an early exit when no Python file changed. **Round 3 (R2-1):** added `--force-exclude` so explicitly passed paths still honor the `*/migrations/*` exclusion in `pyproject.toml` - Django-generated migrations are unformatted and would otherwise fail the step. `xargs -r` was kept (harmless on ubuntu; the empty-set guard already exits early). Frontend tests were not added to CI because `frontend/package.json` still has no `test` script (checked at the end). |
| A-25 | partially | Same work as D-12: Python lint/format and compose validation now run in CI. Still missing (not requested / not possible here): frontend unit/e2e tests and coverage upload. |
| D-17 (compose only) | fixed | `docker-compose.yml` no longer hard-codes `DEBUG: "False"`; it is `${DEBUG:-False}` so the operator's `.env` wins while the default stays production-like. Added comments explaining that cookie/HTTPS flags are derived from `DEBUG` in `main/settings.py` and are pinned to False in `.env.example` for local HTTP only. `.env.example` itself is owned by another fixer, so its values were not changed; the README note about `SECRET_KEY=replace-me` being rejected is also that workstream's. |
| D-19 | fixed | Added a frontend healthcheck (`wget -q -O - http://127.0.0.1:3000/`, busybox wget exists in `node:20-alpine`) to `docker-compose.yml`. Split a `production-dependencies` stage (`npm ci --omit=dev`) in `frontend/Dockerfile` and copy that `node_modules` into the runner, so eslint/typescript/tailwind/@types etc. are no longer shipped. Added `NEXT_TELEMETRY_DISABLED=1` to builder and runner. Version alignment needed no change: backend is `python:3.12-slim`, frontend `node:20-alpine`, CI uses Python 3.12 / Node 20 - already the canonical versions. Local `.venv` (3.14) / Node 24 drift is an A-18 local-environment issue and `.python-version`/`.nvmrc` are outside this workstream's file scope. |
| D-22 (action pinning) | partially | Actions stay on major-version tags (`@v4`, `@v5`, `@v3`): commit SHAs cannot be resolved without network access, and guessing them would be unsafe. `.github/dependabot.yml` is owned by another fixer and was not touched. |

## Verification commands and results

- `docker compose config --quiet` with a temporary `.env`
  (`DB_NAME=ci_db`, `DB_USER=ci_user`, `DB_PASSWORD=ci_password`, `SECRET_KEY=...`)
  -> passes (exit 0). Without those variables it fails on the required `:?`
  interpolations, which is why the CI job writes a `.env` first.
- `.venv/bin/python` + PyYAML parsing of `.github/workflows/quality.yml`
  -> parses; jobs: backend, python-lint, frontend, compose, containers;
  `permissions: {contents: read}`. The compose heredoc also survives YAML
  dedenting correctly. The workflow itself was not executed.
- `bash -n scripts/backup_postgres.sh` -> OK.
- Functional test of the backup script in `/tmp/opencode` with fake `pg_dump`/`pg_restore`:
  - failed dump -> no partial file left behind, backup dir mode 700;
  - successful dump -> `.dump` mode 600, temp file removed;
  - second run in the same second -> refuses to overwrite the existing backup.
- `.venv/bin/ruff check .` -> "All checks passed!".
- `.venv/bin/ruff format --check .` -> exit 1, "42 files would be reformatted" (pre-existing tree-wide debt; no longer what CI runs).
- Round 2, changed-files format step (exact run script extracted from the workflow and executed with `.venv/bin` on `PATH` so `python -m ruff` resolves locally):
  - `bash -n` on the extracted step -> OK;
  - empty changed set (`git diff HEAD HEAD`) piped to `xargs -r` -> exit 0;
  - already-formatted file (`user/authentication.py`) -> "1 file already formatted", exit 0;
  - unformatted file (`core/apps.py`) -> exit 123 (xargs propagates ruff's exit 1);
  - current working tree, base `HEAD^` and base `origin/main` -> exactly the 14 changed `.py` files are checked, all currently unformatted by concurrent agents, exit 123. This is the intended semantics: only CHANGED files gate CI, the other ~28 unformatted pre-existing files do not. No file was reformatted by me.
- Round 3, R2-1 (`--force-exclude`), reproduced in a throwaway git repo with the repo's `pyproject.toml` and an unformatted Django-style migration (two commits so `HEAD^` exists), running the extracted step with `BASE_REF=`:
  - changed migration -> exit 0 ("No Python files found under the given path(s)" - excluded);
  - same migration without `--force-exclude` -> exit 123; with it -> exit 0;
  - changed unformatted non-migration file (`app/views.py`) -> exit 123, "1 file would be reformatted";
  - empty set -> "No changed Python files; nothing to format-check.", exit 0.
  Real repo: `payment/migrations/0007_paymentintent_callback_safety.py` -> exit 123 without `--force-exclude`, exit 0 with it. The migration was not modified.
- `shellcheck` -> not available on this machine.
- Docker image builds were **not** run (too heavy, per instructions); the
  `frontend/.dockerignore` and the new production-dependencies stage are therefore
  reasoned through, not build-verified. `hadolint` is also not installed.
