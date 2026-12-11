# Independent verification - `fix-containers-ops`

- **Reviewer:** subagent (independent; did not write the changes)
- **Date:** 2026-12-12
- **Baseline reviewed:** working tree of `/home/desterio/Documents/projects/hello` (HEAD `3607e8e` + uncommitted changes from several concurrent workstreams)
- **Fix log compared against:** `.agent/fixes/fix-containers-ops.md`
- **Scope:** `.dockerignore`, `frontend/.dockerignore`, `Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`, `scripts/backup_postgres.sh`, `.github/workflows/quality.yml`

## VERDICT: FAIL

One blocking finding (B-1). Everything else in the acceptance criteria verified.

---

## Blocking finding

### B-1 - `python-lint` in CI runs `ruff format --check .`, which fails on this repository

The new `python-lint` job (`.github/workflows/quality.yml`) runs:

```yaml
run: |
  python -m pip install ruff
  ruff check .
  ruff format --check .
```

**Steps**

```bash
cd /home/desterio/Documents/projects/hello
.venv/bin/ruff format --check .
```

**Expected:** exit 0 (the docs-ops D-12 acceptance criteria say "Workflow still passes"; AGENTS.md says a red suite is never acceptable).

**Actual:** exit 1 - `42 files would be reformatted, 36 files already formatted` (the exact count moves as other agents edit files; the exit code does not). The diff spans every Django app (quotes and line wrapping). Even with `--config 'format.quote-style = "single"'` it still fails: `38 files would be reformatted`. The fix log acknowledges this ("until it lands, the format step will be red"), but a knowingly-red required job is not an acceptable end state and there is no skip or linked issue.

**Related ordering dependency:** `ruff check .` passes only because `pyproject.toml` (owned by another workstream, currently untracked) is present. `.venv/bin/ruff check --isolated .` reports `Found 212 errors`. If this workstream's change lands without that file, the lint step fails too.

**Possible resolutions (not applied):** land the repo-wide `ruff format .` pass together with this change, scope the format check to changed files, or drop/defer the format step with a tracked issue.

---

## Criteria matrix

| ID | Criterion | Result |
| --- | --- | --- |
| D-04 | `frontend/.dockerignore` exists, excludes junk, keeps build inputs | PASS (static verification; build not run) |
| D-06 | Root `.dockerignore` excludes `.venv`, `backups`, `media`, sqlite, `.agent`, caches, frontend artifacts | PASS |
| D-09 | Backup script executable, safe dump/publish | PASS (exercised) |
| D-12 / A-25 | permissions, ruff job, compose validation, pip-audit, existing jobs, no frontend test step | FAIL (B-1: ruff format step is red); rest PASS |
| D-17 (compose) | Compose no longer forces insecure cookie/HTTPS values | PASS |
| D-19 | Frontend healthcheck; runner has no dev deps | PASS / partially unverifiable (no image build) |
| A-18 | Python 3.12 / Node 20 in Docker and CI | PASS |
| Scope | Only the listed files changed by this workstream | PASS per fix log; two unattributed additions noted below |

---

## What was run and observed

### 1. Docker Compose

```bash
# temp env file in /tmp/opencode (not committed)
COMPOSE_ENV_FILE=/tmp/opencode/ci.env docker compose --env-file /tmp/opencode/ci.env config --quiet
# -> exit 0

DEBUG=True COMPOSE_ENV_FILE=... docker compose --env-file ... config | grep DEBUG
# -> DEBUG: "True"   (operator override works; default is "False")
```

- Interpolation with a minimal CI env (`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `SECRET_KEY`): exit 0.
- Default `DEBUG` is `"False"`; `DEBUG=True` in the environment/`.env` wins (`${DEBUG:-False}`).
- Compose itself sets **no** `*_COOKIE_SECURE`, `SECURE_SSL_REDIRECT`, HSTS or `USE_X_FORWARDED_PROTO` values - the interpolation output contains none of them. They only appear if the operator's env file (e.g. a copy of `.env.example`) provides them; with `.env.example` `DEBUG` is also `True`, so that combination is internally consistent for local HTTP. `main/settings.py` derives the defaults from `not DEBUG`.
- The exact CI compose step was extracted from the parsed workflow and executed in a throwaway directory containing a copy of `docker-compose.yml`: exit 0. The YAML heredoc dedents correctly (`EOF` at column 0).
- Probe - missing `.env`: with all interpolation variables exported but `.env` absent, `docker compose config` still fails (`env file .../.env not found`) because of `env_file: ${COMPOSE_ENV_FILE:-.env}`. This is pre-existing compose behavior, not introduced here; the CI job creates `.env`, and local users must `cp .env.example .env` (and fill `DB_USER`/`DB_PASSWORD`, which are empty in the example and fail the `:?` interpolation).

### 2. Backup script (`scripts/backup_postgres.sh`)

- `ls -l` -> `-rwxr-xr-x` (executable bit set; `git diff` records the mode change 100644 -> 100755).
- `bash -n` -> exit 0.
- `shellcheck` is not installed on this machine - not run.

Exercised in `/tmp/opencode` with fake `pg_dump`/`pg_restore`:

| Scenario | Result |
| --- | --- |
| `pg_dump` writes partial output then exits 1 | exit 1; no `.partial` and no `.dump` left; pre-existing backup untouched |
| success (new dir with spaces in path) | exit 0; dir mode `700`, dump mode `600`, no partial left |
| second run in the same second | exit 1, "backup already exists, refusing to overwrite"; existing dump content unchanged |
| `pg_restore` missing | warning, exit 0, dump published |
| `pg_dump` exits 0 but writes nothing | exit 1, nothing published |
| `pg_restore --list` fails (corrupt dump) | exit 1, nothing published |
| `PGDATABASE` unset (`set -u`) | clean message `PGDATABASE must be set`, exit 1 |
| `pg_dump` absent from PATH | clean message, exit 1 |
| `pg_dump` sends SIGTERM to the script shell | exit 143, EXIT trap ran, no partial left |

`umask 077` is applied before `mkdir`, so new backup directories are `700`. The partial file carries a `.partial` suffix, so even an untrappable SIGKILL leftover cannot be mistaken for a valid backup.

### 3. Workflow YAML

Parsed with `.venv/bin/python` + PyYAML: valid; jobs `backend`, `python-lint`, `frontend`, `compose`, `containers`; `permissions: {contents: read}`; `concurrency` group present. Triggers: push to `main`, pull_request.

- `pip-audit` and `npm audit --omit=dev --audit-level=high` steps are present (network-dependent; not executed here).
- `frontend/package.json` has no `test` script, so no frontend test step - correct per the criteria.
- `frontend` job now sets `NEXT_PUBLIC_API_BASE_URL=https://api.example.invalid`; `next.config.mjs` requires a valid absolute URL in production builds, so this was needed.
- `ruff` is installed unpinned (`pip install ruff`), so results can drift between runs.

### 4. Dockerignore vs Dockerfiles

- **Frontend** (`frontend/.dockerignore`): applying the patterns to the working tree excludes only `.gitignore`, `tsconfig.tsbuildinfo` (generated) and `.env.example` (not read at build time - the API URL comes from the build arg; nothing references `.env.example` in the build). `package.json`, `package-lock.json`, `next.config.mjs`, `tsconfig.json`, `tailwind.config.ts`, `postcss.config.mjs`, `.eslintrc.json`, `app/`, `public/` are all kept; host `node_modules`/`.next` are excluded so `COPY . ./` cannot overwrite the Alpine-built modules.
- **Backend** (root `.dockerignore`): for the repo root, excluded top-level entries are `.agent`, `.env.example`, `.git`, `.github`, `.ruff_cache`, `.venv`, `AGENTS.md`, `__pycache__`, `db.sqlite3`. `requirements.txt`, `manage.py`, `main/`, all Django apps, `templates/` and `static/` (does not exist) are kept. `Dockerfile` runs `collectstatic` during build with explicit env; `STATIC_ROOT`/`media` are excluded from context but created inside the image. Nothing the backend Dockerfile needs is excluded.
- Minor: patterns like `__pycache__`/`*.py[cod]` match only at the context root under Docker's matching rules; nested app caches still enter the context (size only, no functional impact).

### 5. Frontend runner

- `frontend/Dockerfile`: a `production-dependencies` stage runs `npm ci --omit=dev`, and the runner copies that `node_modules` instead of the builder's. `next` is a production dependency (`npm ls --omit=dev`), so `npm run start` has what it needs; eslint/typescript/tailwind/@types are no longer shipped. `NEXT_TELEMETRY_DISABLED=1` is set in builder and runner.
- Healthcheck in `docker-compose.yml`: `wget -q -O - http://127.0.0.1:3000/`. `frontend/app/page.tsx` exists (route `/`). `next start` defaults to hostname `0.0.0.0` (verified in `node_modules/next/dist/bin/next`), so `127.0.0.1:3000` is reachable. Busybox `wget` is present in Alpine (`-q`/`-O` supported) - verified on an Alpine-based image available locally; `node:20-alpine` itself was not pulled.

### 6. Version alignment

`Dockerfile` -> `python:3.12-slim`; `frontend/Dockerfile` -> `node:20-alpine`; CI -> Python `3.12` / Node `20`; `.python-version` -> `3.12`; `frontend/.nvmrc` -> `20`. Aligned. (Local `.venv` is Python 3.14 and local Node is v24 - the known A-18 local drift, outside this workstream's files.)

---

## Non-blocking observations

1. **Unattributed additions in in-scope files.** `docker-compose.yml` contains a new `cache` service and `CACHE_URL`/`depends_on` entries, and `quality.yml` contains `pip-audit`, `npm audit`, the `frontend` env var and `concurrency`; the fix log only mentions `concurrency` (and claims pip-audit was "kept", although it is not in HEAD). Concurrent agents edit the same files, so I cannot attribute these to this workstream - the orchestrator should confirm ownership before merge.
2. `ruff` and `pip-audit` are installed unpinned in CI (D-22 partial, acknowledged).
3. Actions remain on major tags (`@v4`, `@v5`, `@v3`) rather than commit SHAs (D-22 partial, acknowledged).
4. `scripts/backup_postgres.sh` uses GNU-flavored `mktemp --` and `mv -n`; fine on Linux deployments, potentially not on BSD/macOS.
5. `backups/` is still absent from `.gitignore` (noted in the fix log as another workstream's follow-up) - a dump directory could still be committed even though it is now excluded from the Docker context.

## Not verified (cannot be claimed)

- **Docker image builds** were not run, per instructions. D-04's acceptance ("docker build succeeds with host `node_modules`/`.next` present"), the runner's actual dependency contents and the frontend healthcheck in a running container are reasoned from the files, not build-verified.
- `hadolint` and `shellcheck` are not installed.
- `pip-audit`, `npm audit` and the GitHub Actions execution itself were not run (network / no runner).
- `node:20-alpine` was not pulled; `wget` presence was verified on an equivalent Alpine busybox image instead.

---

# Round 2 (2026-12-12)

Re-verification after the fixer's round-2 change. The fix log says only `.github/workflows/quality.yml` and the fix log changed; filesystem evidence agrees (see below).

## VERDICT: FAIL

The originally reported B-1 failure mode (repo-wide `ruff format --check .` red on every PR) is **resolved**. One narrower, reproducible false-red remains in the new changed-files step.

### R2-1 - changed migration files bypass the project's ruff exclude and turn the format step red

`pyproject.toml` deliberately excludes migrations from Ruff (`"*/migrations/*"`). The new step passes every changed `.py` path explicitly to `ruff format --check`; Ruff only honours `exclude` for explicit paths when `--force-exclude` is given, which the step does not pass. Migrations are generated by `makemigrations` in Django's single-quote style, so they are not Ruff-formatted.

**Steps (fully reproducible in a throwaway git repo):**

```bash
T=$(mktemp -d); cd "$T"
cp /home/desterio/Documents/projects/hello/pyproject.toml .
mkdir -p payment/migrations
cp /home/desterio/Documents/projects/hello/payment/migrations/0006_*.py payment/migrations/
git init -q && git add . && git commit -qm c1
printf '\n# touched by a PR\n' >> payment/migrations/0006_*.py && git commit -qam c2
export PATH=/home/desterio/Documents/projects/hello/.venv/bin:$PATH
BASE_REF= bash /tmp/opencode/format-step.sh   # exact run script extracted from the workflow
```

**Expected:** exit 0 - the only changed file is a migration, which the project's Ruff config excludes.

**Actual:** exit 123. Cross-checks in the same tree: `python -m ruff format --check .` -> exit 0 (migration excluded), `python -m ruff format --check payment/migrations/0006_*.py` -> exit 1, `... --force-exclude <migration>` -> exit 0 ("No Python files found").

This is not hypothetical: `payment/migrations/0007_paymentintent_callback_safety.py` is new in this working tree (another workstream) and is unformatted; once committed, any PR containing it fails the step.

**Possible resolution (not applied):** add `--force-exclude` (then the pyproject exclude is respected), or filter migrations out of the changed-file list.

Note: AGENTS.md's verification matrix documents the local command as `ruff format --check <files>`, which has the same blind spot - the orchestrator may prefer to treat this as a documentation/config inconsistency rather than a workstream defect.

## What was verified in round 2

### Changed-file step behaviour (exact run script extracted from the parsed YAML, `bash -n` exit 0, `.venv/bin` on PATH)

| Case | Result |
| --- | --- |
| initial commit, `HEAD^` missing | skip message, exit 0 |
| second commit changes only a non-`.py` file | "No changed Python files", exit 0 |
| changed `.py` already formatted | "1 file already formatted", exit 0 |
| changed `.py` unformatted | exit 123 (xargs propagates ruff's 1) |
| PR path, `origin/main` present, unformatted change | exit 123 |
| `BASE_REF=does-not-exist` | skip message, exit 0 |
| deleted `.py` only (`--diff-filter=ACMR`) | no changed files, exit 0 |
| renamed `.py` (`R`) | checked, exit 0 |
| current tree, `BASE_REF=main` (origin/main exists locally) | exit 123; exactly 14 changed `.py` files - matches the fix log's claim (they are unformatted due to concurrent agents) |
| current tree, `BASE_REF` unset (`HEAD^`) | exit 123 on the dirty working tree; expected locally |

### Semantics

- `fetch-depth: 0` -> actions/checkout's own README: "Set `fetch-depth: 0` to fetch all history for all branches and tags". So `origin/<base>` exists for `pull_request` events; `${{ github.event.pull_request.base.ref }}` is empty for `push`, which falls back to `HEAD^`. The guard skips (green) when the base is unavailable.
- Push limitation (clean checkout): `HEAD^` diffs only the tip commit, so on a multi-commit push only the last commit's changed files are checked.
- `xargs -r` is GNU xargs, fine on `ubuntu-latest`. macOS/BSD xargs does not support `-r` (not executed here - no macOS host); the empty-set guard makes `-r` unnecessary anyway. Filenames containing spaces would be split by xargs (no `-z`/`-0`).

### No regression elsewhere

- Workflow re-parsed with PyYAML: jobs `backend`, `python-lint`, `frontend`, `compose`, `containers`; `permissions: {contents: read}`; `concurrency` group - all still present. Backend, frontend, compose and containers jobs are unchanged from round 1.
- The compose CI step (extracted from the workflow) was re-executed in a throwaway directory with a copy of `docker-compose.yml`: exit 0.
- Round-2 file scope: `.dockerignore`, `frontend/.dockerignore`, `docker-compose.yml`, `frontend/Dockerfile`, `scripts/backup_postgres.sh` all still have their round-1 mtimes (01:27-01:28) and the same diffstat; only `.github/workflows/quality.yml` (01:43) and the fix log (01:44) are newer. No round-1-passed item was touched.

### Not verified

- The workflow was not executed on GitHub Actions; `origin/<base>` availability rests on the checkout documentation quoted above.
- `ruff` remains unpinned in CI (`pip install ruff`).
