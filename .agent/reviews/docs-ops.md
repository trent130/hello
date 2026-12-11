# Documentation & Operations Review

Scope: `README.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `LICENSE`,
`frontend/README.md`, `AGENTS.md`, `.env.example`, `frontend/.env.example`,
`Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`, `.dockerignore`,
`.github/workflows/quality.yml`, `.github/ISSUE_TEMPLATE/custom.md`,
`scripts/backup_postgres.sh`, cross-checked against `main/settings.py`,
`payment/services.py`, `payment/checks.py`, `frontend/next.config.mjs` and the code tree.

Method: all files read; `docker compose config` validated (with a throwaway env file
outside the repo); `.github/workflows/quality.yml` parsed as YAML; `bash -n
scripts/backup_postgres.sh`; `manage.py check`, `makemigrations --check --dry-run` and
the full test suite run; `npm run lint` and `npx tsc --noEmit` run. No Docker builds, no
network installs, no destructive commands.

## Summary

The ops work merged in `af8e852` is solid: the compose stack is coherent (Postgres,
Redis cache, backend healthcheck, non-root containers, named volumes), the workflow
parses and runs the checks it claims, and the new production sections of the README are
accurate and backed by code. The remaining problems are mostly about **truthfulness and
completeness of the docs** rather than broken infrastructure:

- The developer setup in `README.md` does not get a fresh clone running (no venv
  activation, no `migrate`, no version prerequisites).
- `AGENTS.md` is still a template, which directly defeats the repo's agent-readiness
  goal.
- The documented clone URL is stale (`trent130/hello` vs. the actual
  `bytecodediary/hello`).
- The frontend Docker context has no `.dockerignore`, so the local 577 MB
  `node_modules` and stale `.next` are copied over the Alpine-built dependencies.
- Several README feature claims (Interactive Map, OAuth, Nginx) have no code behind
  them.
- The env contract has undocumented-but-read variables, and the one variable the
  frontend build/lint cannot run without (`NEXT_PUBLIC_API_BASE_URL`) is absent from the
  root `.env.example`.
- The full backend suite is **red in this environment** (2 failures out of 50), and the
  documented test command fails outright without `DEBUG`/`SECRET_KEY` unless `.env`
  exists.

No blocker-severity findings (nothing prevents the repo from being used at all), but
six high-severity items should be fixed first.

## Findings index (ordered by severity)

| ID | Severity | Area | Location | One-line |
| --- | --- | --- | --- | --- |
| D-01 | high | README | `README.md:37-77` | Developer setup cannot bring up a fresh clone |
| D-02 | high | Agentic | `AGENTS.md:5-26` | AGENTS.md is an unfilled template |
| D-03 | high | README/CONTRIBUTING | `README.md:30`, `CONTRIBUTING.md:45` | Clone URL points to the wrong repository |
| D-04 | high | Docker | `frontend/Dockerfile:9` | No `frontend/.dockerignore`; host `node_modules`/`.next` leak into the image |
| D-05 | high | Tests/CI | `user/tests.py:161`, `payment/tests.py:335` | Full suite fails (2/50); test command needs env vars |
| D-06 | high | Docker | `.dockerignore:1-13` | `.venv` (301 MB) and `backups/` are shipped in the backend build context |
| D-07 | medium | Env | `.env.example` vs `main/settings.py` | Six settings keys and `NEXT_PUBLIC_API_BASE_URL` missing from the example |
| D-08 | medium | Frontend docs | `frontend/README.md:1-36` | `NEXT_PUBLIC_API_BASE_URL` requirement undocumented; `npm run lint` fails without it |
| D-09 | medium | Scripts | `scripts/backup_postgres.sh:8-14` | Not executable, umask after mkdir, partial dumps left on failure |
| D-10 | medium | README | `README.md:11,23,24` | Feature claims with no code: Interactive Map, OAuth, Nginx |
| D-11 | medium | CONTRIBUTING | `CONTRIBUTING.md:34,54-57,70-73` | References nonexistent `/docs`; frontend commands run from the wrong directory |
| D-12 | medium | CI | `.github/workflows/quality.yml` | No Python lint/format, no compose validation, no frontend tests, broad token perms |
| D-13 | medium | Missing docs | missing | No architecture overview, API reference, or deployment runbook |
| D-14 | medium | README | `README.md:78,162-176,199-202` | Duplicated migration steps, dangling sentence, thin troubleshooting |
| D-15 | medium | SECURITY/CONTRIBUTING | `SECURITY.md:19`, `CODE_OF_CONDUCT.md:63` | Inconsistent contacts; no GitHub private-advisory path |
| D-16 | medium | GitHub meta | `.github/ISSUE_TEMPLATE/custom.md:3` | Issue template is still a placeholder; no PR template or `config.yml` |
| D-17 | medium | Env/ops | `.env.example:6-12`, `docker-compose.yml:37` | Explicit insecure cookie/HTTPS values override secure `not DEBUG` defaults |
| D-18 | medium | Frontend docs | `frontend/README.md:1-36` | create-next-app boilerplate, not project documentation |
| D-19 | low | Docker | `frontend/Dockerfile:14-26`, `docker-compose.yml:58-68` | No frontend healthcheck; runner ships dev dependencies |
| D-20 | low | Community docs | `CODE_OF_CONDUCT.md:63,117-119` | Contributor Covenant 2.0 with a personal enforcement address |
| D-21 | low | Naming | `README.md:2`, `frontend/app/layout.tsx:18` | Three product names (`hello`, Real Estate System, Nyumba) |
| D-22 | low | CI supply chain | `.github/workflows/quality.yml:15-16,42-43` | Actions pinned by tag; no Dependabot config |
| D-23 | info | Agentic/Code | `main/settings.py:74`, `frontend/e2e/` | `frontend` is in INSTALLED_APPS but is not a Python app; empty e2e dir |
| D-24 | info | Docs | missing | No CHANGELOG or release notes |

---

## README

### D-01 · high · `README.md:37-77`

**What is wrong.** The "Setup and Installation" sequence does not produce a working
local environment.

- Venv is created but never activated. The Windows and Linux blocks are identical
  (`README.md:38-45`), and `pip install -r requirements.txt` (`README.md:47-50`)
  assumes the venv is active.
- No `python manage.py migrate` (and no `createsuperuser`) before `runserver`.
  Migrations only appear much later in the PostgreSQL section (`README.md:162-176`),
  after the reader has already been told to run the server (`README.md:66-69`).
- No Python/Node version prerequisites. CI uses Python 3.12 and Node 20
  (`.github/workflows/quality.yml:18,44`), the backend image is `python:3.12-slim`
  (`Dockerfile:1`) and the frontend image is `node:20-alpine`
  (`frontend/Dockerfile:1`).
- `README.md:77` tells the reader to access `http://localhost:3000`; the Django API on
  `http://localhost:8000` (which the frontend calls) is never mentioned.
- `README.md:78` ends the section with the dangling sentence "Additionally, you'll need
  the following setup".

**Evidence.** Verified ordering by reading the file; `manage.py check` passes only once
settings can load (see D-05), and `migrate` is the missing step between `cp
.env.example .env` and `runserver`.

**Fix.** Replace steps 3-9 with a single linear sequence:

```bash
python3.12 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py createsuperuser     # optional
python manage.py runserver          # API on :8000
# second terminal
cd frontend && cp .env.example .env.local && npm ci && npm run dev   # UI on :3000
```

List prerequisites (Python 3.12+, Node 20+, npm) and remove the dangling sentence.

**Acceptance criteria.** A fresh clone on Linux following the README verbatim reaches
both servers without an error or an undocumented step; `migrate` appears exactly once
in the local path; both ports are documented.

### D-03 · high · `README.md:30` (also `CONTRIBUTING.md:45`)

**What is wrong.** Both documents clone `https://github.com/trent130/hello.git`, but the
repository's remote is `git@github.com-personal:bytecodediary/hello.git`.

**Evidence.** `git remote -v` in the repo returns
`origin git@github.com-personal:bytecodediary/hello.git`.

**Fix.** Use the canonical URL (`https://github.com/bytecodediary/hello.git`) in both
files, or make it a relative instruction ("fork and clone your fork").

**Acceptance criteria.** The documented URL matches the actual remote and a reader can
clone it.

### D-10 · medium · `README.md:11,23,24`

**What is wrong.** Several feature/technology claims are not backed by code:

- `README.md:11` "Interactive Map": there is no map library or map component. The only
  matches are `MapPin` icons (`frontend/app/Components/property/PropertyDetails.tsx:50`,
  `frontend/app/Components/property/PropertCard.tsx:53`) and `frontend/package.json`
  has no map dependency.
- `README.md:23` "JWT / OAuth": JWT is implemented (SimpleJWT + cookie auth,
  `main/settings.py:110-144`); there is no OAuth/social-auth dependency in
  `requirements.txt` and no OAuth configuration.
- `README.md:24` "Docker, Nginx, and Gunicorn": Gunicorn and Docker exist
  (`Dockerfile:26`, `docker-compose.yml`), but there is no Nginx config or service
  anywhere in the repo.
- `README.md:13` "Messaging ... (TBD)" is at least honest, but the implemented feature
  is inquiry/offer threads (`listing/urls.py:15-23`), not direct messaging.

**Evidence.** Searches for `leaflet|mapbox|google-maps|react-map|<Map` returned only
`MapPin` icon usages; `oauth|allauth|social-auth` has no matches in `requirements.txt`;
`find ... -iname '*nginx*'` returns nothing.

**Fix.** Remove the claims, or label them "Planned" with an issue link. Describe
messaging as "inquiry and offer threads" and keep direct messaging as TBD.

**Acceptance criteria.** Every feature bullet maps to code or is explicitly marked
planned; no claim for OAuth, a map, or Nginx remains unqualified.

### D-14 · medium · `README.md:78,162-176,199-202`

**What is wrong.** Structural and quality problems:

- `README.md:162-167` already tells the reader to run `migrate` and `collectstatic`,
  then `README.md:169-176` repeats `migrate` under "Step 5: Run Migrations".
- Heading levels are inconsistent: an H1 "# Production database setup" appears inside
  the README (`README.md:90`), while other top-level sections are H2.
- Troubleshooting (`README.md:199-202`) only covers PostgreSQL. It does not cover the
  errors this codebase actually raises: missing/weak `SECRET_KEY`
  (`main/settings.py:37-42`), invalid `CACHE_URL` (`main/settings.py:234`),
  missing `DB_NAME` for non-SQLite (`main/settings.py:213`), CORS/CSRF 403s, 401 on
  API calls, or port conflicts.
- `README.md:204-210` ends with "Feel free to modify the instructions..." boilerplate
  and a Postgres-only resource list.
- The Contributing section (`README.md:211-213`) does not link to
  `CONTRIBUTING.md` or `CODE_OF_CONDUCT.md`.

**Fix.** Collapse the duplicate migration instructions into one place, normalize
headings, expand troubleshooting with the real error messages and fixes, and link the
community documents.

**Acceptance criteria.** No command appears twice; every `ImproperlyConfigured` raised
by `main/settings.py` has a troubleshooting entry; Contributing links the actual files.

---

## SECURITY / CONTRIBUTING / community docs

### D-11 · medium · `CONTRIBUTING.md:34,54-57,70-73`

**What is wrong.** The contribution guide is not runnable as written:

- `CONTRIBUTING.md:34` tells contributors to update the `/docs` folder; no `docs/`
  directory exists.
- `CONTRIBUTING.md:54-57` runs `npm install` from the repository root (no `cd
  frontend`), and `CONTRIBUTING.md:70-73` runs `npm run dev` from the root too.
- The setup section creates no virtualenv, copies no `.env`, and never runs
  `migrate`.
- `CONTRIBUTING.md:88` says `python manage.py test`, which fails without `DEBUG` and
  `SECRET_KEY` unless `.env` exists (`main/settings.py:32-37`).
- The style guidance (`CONTRIBUTING.md:114-124`) recommends black, flake8 and
  Prettier, but the repo has no configuration for any of them (no `pyproject.toml`,
  `setup.cfg`, `.flake8`, `.prettierrc`) and CI does not run them. Python style is
  therefore unenforced.

**Fix.** Point to `frontend/` explicitly, add venv/`.env`/`migrate`, state the exact test
command, and align the style section with the tooling the project actually uses (or add
the tooling and wire it into CI).

**Acceptance criteria.** Every command in CONTRIBUTING works when copied from the
repository root on a fresh clone; the `/docs` reference is either backed by a real
directory or removed.

### D-15 · medium · `SECURITY.md:19` (also `CODE_OF_CONDUCT.md:63`)

**What is wrong.** Security reporting relies on a single email address
(`security@greywolfx.com`) with no backup channel, while the Code of Conduct uses a
different address (`warsamegift@gmail.com`). Neither is confirmed as a monitored team
address, and there is no pointer to GitHub private vulnerability reporting or Security
Advisories.

**Evidence.** Read both files; the addresses differ and no GitHub advisory link exists.

**Fix.** Pick maintained role addresses (e.g. `security@` and `conduct@` on the same
domain), add a link to GitHub's private advisory form, and state whether email is
monitored. Optionally add a PGP key or a "do not attach secrets" note.

**Acceptance criteria.** Both documents name the same organization with distinct,
monitored role addresses; SECURITY.md links a private reporting channel; no placeholder
addresses remain.

### D-20 · low · `CODE_OF_CONDUCT.md:63,117-119`

**What is wrong.** Contributor Covenant 2.0 is used (2.1 is current), and enforcement
goes to a personal Gmail address.

**Fix.** Update to 2.1 and use a role address consistent with D-15.

**Acceptance criteria.** Attribution points at 2.1 and the contact is a maintained role
address.

---

## AGENTS.md / agentic readiness

### D-02 · high · `AGENTS.md:5-26`

**What is wrong.** Almost the entire repository instruction file is placeholder text:
"Describe the purpose, architecture, and major modules", "Document the exact environment
setup commands", "Document the exact commands for: targeted tests; full tests; linting;
type checking; formatting; compilation or build; integration tests", "Document module
boundaries...". Only `AGENTS.md:28-34` contains real rules.

This is the single biggest agent-readiness gap: an agent reading this file gets no
architecture map, no commands, and no invariants.

**Evidence.** Read the file; every line from 5 to 26 is an instruction to write the
document rather than the document.

**Fix.** Fill in verified content, for example:

- **Overview:** Django 5.2/DRF backend (`main/`, `user/`, `listing/`, `order/`,
  `payment/`, `core/`) + Next.js 14 frontend (`frontend/`, App Router, TypeScript).
- **Setup:** the D-01 command sequence.
- **Verification:**
  - `DEBUG=True SECRET_KEY=test .venv/bin/python manage.py test` (full suite; note
    the current 2 known failures from D-05),
  - `DEBUG=True SECRET_KEY=test .venv/bin/python manage.py test user.tests` /
    `payment.tests` (targeted),
  - `DEBUG=True SECRET_KEY=test .venv/bin/python manage.py makemigrations --check --dry-run`,
  - `cd frontend && NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run lint`,
  - `cd frontend && npx tsc --noEmit` (after removing a stale `.next`),
  - `cd frontend && NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run build`,
  - `docker compose config` (needs `.env`), `bash -n scripts/backup_postgres.sh`.
- **Constraints:** Python 3.12 / Node 20; SQLite locally, Postgres in compose; payments
  stay disabled unless `PAYMENT_PROVIDER=mpesa` is fully configured; never commit
  `.env` or `backups/`; money/payment records are immutable.

**Acceptance criteria.** No placeholder sentence remains; every documented command was
executed successfully by the author; an agent can go from clone to green checks using
only AGENTS.md.

### D-23 · info · `main/settings.py:74`, `frontend/e2e/`

`frontend` is listed in `INSTALLED_APPS` but the directory contains no Python files; it
imports only as a namespace package. `frontend/e2e/` exists but is empty and there is no
test script in `frontend/package.json`. When writing the AGENTS.md architecture section,
describe the frontend as a separate Next.js app, not a Django app, and do not promise
e2e tests.

---

## Env contract

### D-07 · medium · `.env.example` vs `main/settings.py`

**What is wrong.** `main/settings.py` reads 42 distinct environment variables (plus six
M-Pesa credential variables read directly in `payment/`). `.env.example` documents 37.
Missing:

| Missing variable | Read at | Why it matters |
| --- | --- | --- |
| `AUTH_ACCESS_COOKIE` | `main/settings.py:165` | JWT access cookie name |
| `AUTH_REFRESH_COOKIE` | `main/settings.py:166` | JWT refresh cookie name |
| `AUTH_COOKIE_SAMESITE` | `main/settings.py:168` | Validated; `None` requires secure cookies |
| `MEDIA_URL` | `main/settings.py:290` | Uploaded media URL |
| `MEDIA_ROOT` | `main/settings.py:291` | Uploaded media directory (compose mounts `/app/media`) |
| `AWS_S3_SIGNATURE_VERSION` | `main/settings.py:308` | S3 signing mode |
| `NEXT_PUBLIC_API_BASE_URL` | `docker-compose.yml:62`, `frontend/next.config.mjs:1` | Required for frontend build/lint (D-08) |

No entry in `.env.example` is stale: every line is read by settings, the payment
provider, or compose.

**Evidence.** Enumerated all `config('...')` calls in `main/settings.py`, all
`os.getenv` calls in `payment/`, and compared with the 43 lines of `.env.example`.

**Fix.** Add the seven missing variables (commented where they are optional), group the
file by concern (core, security, database, cache, media/S3, payments, frontend), and
add a header explaining that `SECRET_KEY=replace-me` is rejected when `DEBUG=False`.

**Acceptance criteria.** Every variable read by settings/payment/compose appears in the
example or is explicitly documented as intentionally omitted; a reader can diff the
example against `settings.py` without finding surprises.

### D-17 · medium · `.env.example:6-12`, `docker-compose.yml:37`

**What is wrong.** `.env.example` explicitly sets `AUTH_COOKIE_SECURE=False`,
`SESSION_COOKIE_SECURE=False`, `CSRF_COOKIE_SECURE=False`, `SECURE_SSL_REDIRECT=False`
and `SECURE_HSTS_SECONDS=0`. Because explicit values override the `not DEBUG` defaults
(`main/settings.py:167-179`), the production-like compose stack (which forces
`DEBUG: "False"`, `docker-compose.yml:37`) runs without secure cookies, HTTPS redirect
or HSTS. That is correct for local HTTP but a production footgun. Also,
`SECRET_KEY=replace-me` is explicitly rejected when `DEBUG=False`
(`main/settings.py:38-42`), so `docker compose up` fails until it is changed - the
README says to set it but not that the example value is rejected.

**Fix.** Add comments such as "local development only - set True behind HTTPS", and a
README note that compose runs with `DEBUG=False` so these must be revisited for any
non-local deployment. Document the `SECRET_KEY` rejection next to the compose
instructions.

**Acceptance criteria.** A reader cannot mistake the example values for production-safe
defaults; README explicitly says `replace-me` is rejected and which flags to flip.

### Environment variable table

`Read in settings` = `main/settings.py` line unless noted. `In .env.example` = root
`.env.example` unless noted. "Required" means required for the stated deployment shape;
everything else has a working default.

| Name | Read in settings | In .env.example | Required / optional | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `DEBUG` | :32 | yes | optional | `False` | Example sets `True`; compose forces `False` |
| `SECRET_KEY` | :35 | yes | required when `DEBUG=False` | dev value if DEBUG else `''` | Must be >=32 chars, not `replace-me`/`development-only-change-me` |
| `ALLOWED_HOSTS` | :46 | yes | optional | `localhost,127.0.0.1` | Comma-separated; set real host in production |
| `CORS_ALLOWED_ORIGINS` | :148 | yes | optional | `http://127.0.0.1:3000,http://localhost:3000` | Must include the UI origin |
| `CSRF_TRUSTED_ORIGINS` | :157 | yes | optional | same as CORS | Must include the UI origin |
| `AUTH_ACCESS_COOKIE` | :165 | **no** | optional | `realestate_access` | Missing from example |
| `AUTH_REFRESH_COOKIE` | :166 | **no** | optional | `realestate_refresh` | Missing from example |
| `AUTH_COOKIE_SECURE` | :167 | yes | optional | `not DEBUG` | Example pins `False` (see D-17) |
| `AUTH_COOKIE_SAMESITE` | :168 | **no** | optional | `Lax` | One of Lax/Strict/None; None requires secure |
| `SESSION_COOKIE_SECURE` | :173 | yes | optional | `not DEBUG` | Example pins `False` |
| `CSRF_COOKIE_SECURE` | :176 | yes | optional | `not DEBUG` | Example pins `False` |
| `SECURE_SSL_REDIRECT` | :178 | yes | optional | `not DEBUG` | Example pins `False` |
| `SECURE_HSTS_SECONDS` | :179 | yes | optional | `31536000` if not DEBUG else `0` | Example pins `0` |
| `SECURE_HSTS_INCLUDE_SUBDOMAINS` | :180 | yes | optional | `False` | |
| `SECURE_HSTS_PRELOAD` | :185 | yes | optional | `False` | |
| `EMAIL_BACKEND` | :189 | yes | optional | console backend | Configure SMTP for real email |
| `DEFAULT_FROM_EMAIL` | :190 | yes | optional | `noreply@nyumba.local` | Example uses `noreply@example.com` |
| `PAYMENT_PROVIDER` | :191 | yes | optional | `disabled` | Only `mpesa` enables collection |
| `MPESA_CALLBACK_BASE_URL` | :192 | yes | required when provider=`mpesa` | `''` | Must be HTTPS when `DEBUG=False` |
| `MPESA_CALLBACK_MAX_BYTES` | :193 | yes | optional | `16384` | Must be > 0 when provider=`mpesa` |
| `MPESA_REQUEST_TIMEOUT_SECONDS` | :194 | yes | optional | `15.0` | Must be > 0 |
| `MPESA_CALLBACK_TTL_SECONDS` | :195 | yes | optional | `86400` | Must be > 0 |
| `DB_ENGINE` | :199 | yes | optional | `django.db.backends.sqlite3` | `sqlite` is accepted as an alias |
| `DB_NAME` | :207, :211 | yes | required for non-SQLite | `BASE_DIR/db.sqlite3` (SQLite) | Compose also uses it as `POSTGRES_DB`; change the example value for Postgres |
| `DB_USER` | :219 | yes | optional (needed for Postgres) | `''` | |
| `DB_PASSWORD` | :220 | yes | optional (needed for Postgres) | `''` | |
| `DB_HOST` | :221 | yes | optional (needed for Postgres) | `''` | Compose sets `db` |
| `DB_PORT` | :222 | yes | optional (needed for Postgres) | `''` | Compose sets `5432` |
| `DB_CONN_MAX_AGE` | :223 | yes | optional | `60` | |
| `USE_X_FORWARDED_PROTO` | :227 | yes | optional | `False` | Only when the proxy overwrites the header |
| `CACHE_URL` | :230 | yes | optional | `''` -> LocMem | Must be `redis://` or `rediss://`; LocMem is not safe for multi-worker throttling |
| `MEDIA_URL` | :290 | **no** | optional | `/media/` | Overwritten when `USE_S3=True` |
| `MEDIA_ROOT` | :291 | **no** | optional | `BASE_DIR/media` | Compose mounts `/app/media` |
| `USE_S3` | :293 | yes | optional | `False` | Requires the three credentials below |
| `AWS_STORAGE_BUCKET_NAME` | :295 | yes | required when `USE_S3` | `''` | |
| `AWS_ACCESS_KEY_ID` | :296 | yes | required when `USE_S3` | `''` | |
| `AWS_SECRET_ACCESS_KEY` | :297 | yes | required when `USE_S3` | `''` | |
| `AWS_S3_REGION_NAME` | :304 | yes | optional | `''` -> `None` | |
| `AWS_QUERYSTRING_AUTH` | :307 | yes | optional | `True` | |
| `AWS_S3_SIGNATURE_VERSION` | :308 | **no** | optional | `s3v4` | Missing from example |
| `AWS_S3_CUSTOM_DOMAIN` | :309 | yes | optional | `https://<bucket>.s3.amazonaws.com/` | Scheme and trailing slash normalized |
| `LOG_LEVEL` | :326 | yes | optional | `INFO` | |
| `MPESA_ENVIRONMENT` | no - `payment/services.py:25,95,167` | yes | required when provider=`mpesa` | none | `sandbox` or `production`; surfaced by `payment.E003` |
| `MPESA_CONSUMER_KEY` | no - `payment/services.py:28,96,168` | yes | required when provider=`mpesa` | none | |
| `MPESA_CONSUMER_SECRET` | no - `payment/services.py:29,97,169` | yes | required when provider=`mpesa` | none | |
| `MPESA_PASSKEY` | no - `payment/services.py:30,98,170` | yes | required when provider=`mpesa` | none | |
| `MPESA_EXPRESS_SHORTCODE` | no - `payment/services.py:32,100,172` | yes | required in sandbox | none | Used only when environment=sandbox |
| `MPESA_SHORTCODE` | no - `payment/services.py:32,100,172` | yes | required in production | none | Used when environment=production |
| `NEXT_PUBLIC_API_BASE_URL` | no - `frontend/next.config.mjs:1`, `frontend/app/libs/api.ts:1`, `docker-compose.yml:62` | only in `frontend/.env.example` | required for production build/lint | client falls back to `http://127.0.0.1:8000`; compose build arg defaults to `http://localhost:8000` | Add to root `.env.example`; `next.config.mjs` throws if unset in production mode |

Note: `docker-compose.yml:31` also honors `COMPOSE_ENV_FILE` (defaults to `.env`) - a
shell variable for compose, not a Django setting.

---

## Docker / ops

### D-04 · high · `frontend/Dockerfile:9`

**What is wrong.** There is no `frontend/.dockerignore`. The frontend build context is
`./frontend` (`docker-compose.yml:60`), so the root `.dockerignore` does not apply. In
the builder stage, `COPY . ./` runs *after* `COPY --from=dependencies /app/node_modules
./node_modules` (`frontend/Dockerfile:8-9`) and overwrites the Alpine-built modules with
the host's `node_modules` (577 MB here) and copies the host `.next` and
`tsconfig.tsbuildinfo` as well. Native modules built on the host can be incompatible
with `node:20-alpine` (musl), and the image/context becomes huge.

**Evidence.** `ls frontend/.dockerignore` -> not found; `du -sh frontend/node_modules`
-> 577M; `frontend/.next` exists; `frontend/Dockerfile:9` is `COPY . ./`.

**Fix.** Add `frontend/.dockerignore` with at least:

```
node_modules
.next
out
.env*
*.tsbuildinfo
npm-debug.log*
.git
```

**Acceptance criteria.** `docker build frontend` succeeds from a clean checkout and
from a checkout with host `node_modules`/`.next` present; the builder never receives
host modules.

### D-06 · high · `.dockerignore:1-13`

**What is wrong.** The backend build context is the repository root, and
`.dockerignore` does not exclude:

- `.venv` (301 MB here) - copied by `Dockerfile:14 COPY . ./` into the image;
- `backups/` - the default output directory of `scripts/backup_postgres.sh`, so database
  dumps could be baked into an image;
- `.agent/` - agent artifacts (including review files);
- SQLite files other than `db.sqlite3` (only that exact name is ignored).

**Evidence.** Read `.dockerignore`; `du -sh .venv` -> 301M; `.gitignore` also has no
`backups/` entry (see D-09).

**Fix.** Add `.venv`, `backups`, `.agent`, `*.sqlite3`, and any local dump/log pattern to
`.dockerignore` and `.gitignore`.

**Acceptance criteria.** `docker build` context no longer contains `.venv` or backups;
the resulting image does not contain them.

### D-19 · low · `frontend/Dockerfile:14-26`, `docker-compose.yml:58-68`

**What is wrong.** The backend has a compose healthcheck
(`docker-compose.yml:52-56`), the database and cache have healthchecks, but the
frontend service has none. The frontend runner also copies the entire
`node_modules` (including dev dependencies) from the builder and does not use Next's
standalone output, so the final image is much larger than necessary. Neither Dockerfile
sets a `HEALTHCHECK` (compose covers only the backend).

**Fix.** Add a frontend healthcheck (e.g. `wget -qO- http://127.0.0.1:3000/` with
`wget` available in Alpine, or a node one-liner), consider
`output: 'standalone'` plus `npm ci --omit=dev`, and set
`NEXT_TELEMETRY_DISABLED=1`.

**Acceptance criteria.** `docker compose ps` shows the frontend as healthy; runner image
contains no dev dependencies.

---

## CI

### D-12 · medium · `.github/workflows/quality.yml`

**What is wrong.** The workflow is valid YAML and covers a lot (pip/npm audits,
migration drift, Django checks/tests, lint, tsc, build, container builds), but:

- No `permissions:` block, so the `GITHUB_TOKEN` gets repository defaults instead of
  the least privilege the jobs need (`contents: read`).
- No Python lint/format step, and no Python linter is configured in the repo at all
  (no ruff/flake8/black config) - style is unenforced despite CONTRIBUTING claiming it.
- No `docker compose config` validation, even though compose is the supported local
  stack; YAML/env wiring mistakes are only caught manually.
- No frontend tests - `frontend/package.json` has no `test` script and
  `frontend/e2e/` is empty, so this is a missing capability, not just a missing step.
- The containers job only builds images; it never boots the compose stack or checks
  `/health/`.
- `pip-audit` is installed unpinned (`quality.yml:24`), and requirements contain
  unpinned packages (`django-phone-field`, `gunicorn`), so audit results can drift.
- No concurrency group; superseded runs are not cancelled.

**Evidence.** Read the workflow; ran `YAML.parse` on it (valid); `frontend/package.json`
scripts are only dev/build/start/lint.

**Fix.** Add `permissions: contents: read`, a concurrency group, `docker compose config`
(with a CI env file), and decide explicitly on Python linting (e.g. ruff) and frontend
tests. Document in CONTRIBUTING which checks CI enforces.

**Acceptance criteria.** Workflow still passes; `GITHUB_TOKEN` is read-only; compose
configuration is validated on every PR; the checks list in README/CONTRIBUTING matches
the workflow exactly.

### D-05 · high · `user/tests.py:161`, `payment/tests.py:335`

**What is wrong.** The full backend suite is not green in this environment:

```
Ran 50 tests in 47.252s
FAILED (failures=2)
FAIL: test_registration_rejects_common_passwords (user.tests.RegistrationApiTest)
  AssertionError: 'password' not found in {'non_field_errors': [...]}
FAIL: test_uncertain_gateway_response_remains_reconcilable (payment.tests.PaymentApiTest)
  AssertionError: 503 != 202
```

Additionally, `python manage.py test` without `DEBUG`/`SECRET_KEY` (and without `.env`)
aborts with `ImproperlyConfigured: SECRET_KEY must be set when DEBUG is False.`
(`main/settings.py:37`). README and CONTRIBUTING do not mention the required env.

**Caveat.** The local interpreter is Python 3.14 while CI is Python 3.12; the failures
must be reproduced on 3.12 before being classified as code bugs (the `non_field_errors`
assertion in particular may be version-related). Either way, the documentation promise
"ensure all tests pass" is currently unverifiable.

**Evidence.** Commands run:
`DEBUG=True SECRET_KEY=test .venv/bin/python manage.py test` -> 2 failures;
`.venv/bin/python manage.py check` -> ImproperlyConfigured.
`makemigrations --check --dry-run` -> "No changes detected".

**Fix.** Reproduce on Python 3.12, fix the code or the assertions, and document the
exact test command (with env) in README/CONTRIBUTING/AGENTS.md.

**Acceptance criteria.** Full suite passes on Python 3.12 with the documented command;
the documented command includes the env it needs.

---

## Scripts

### D-09 · medium · `scripts/backup_postgres.sh:8-14`

**What is wrong.** The core is sound: `set -euo pipefail`, quoted paths, UTC timestamp,
custom-format dump, credentials only via libpq env (never logged). Remaining issues:

1. **Not executable** - mode is `-rw-r--r--`, despite the shebang. Scheduling it
   directly fails with "permission denied"; it must be invoked as `bash script`.
2. **`umask 077` is set after `mkdir`** (`:9-10`), so the backup directory is created
   with the caller's umask (typically 0755) and is world-readable. Only the dump file is
   protected.
3. **No cleanup on failure** - if `pg_dump` fails, `set -e` exits and leaves a partial
   `.dump` file that looks like a valid backup.
4. **No `pg_dump` availability check** - on a host without the client it fails after
   creating the directory.
5. **No verification** - nothing runs `pg_restore --list` or checks a non-zero size.
6. **No retention** - intentional per README ("The script never deletes existing
   backups"), but there is no rotation guidance and the default `backups/` directory is
   not in `.gitignore`, so dumps can be committed or baked into Docker images (D-06).
7. **Credentials are undocumented** - `PGPASSWORD`/`.pgpass` is never mentioned;
   README only says to use "the hosting platform's secret manager".

**Fix.** For example:

```bash
#!/usr/bin/env bash
set -euo pipefail
command -v pg_dump >/dev/null || { echo "pg_dump not found" >&2; exit 1; }
: "${PGDATABASE:?}" "${PGUSER:?}" "${PGHOST:?}"
umask 077
backup_dir="${1:-backups}"
mkdir -p -- "$backup_dir"
backup_path="$backup_dir/${PGDATABASE}_$(date -u +%Y%m%dT%H%M%SZ).dump"
trap 'rm -f -- "$backup_path"' ERR
pg_dump --format=custom --file="$backup_path"
pg_restore --list "$backup_path" >/dev/null
trap - ERR
printf 'Created PostgreSQL backup: %s\n' "$backup_path"
```

`chmod +x` the script, add `backups/` to `.gitignore`/`.dockerignore`, and document
`PGPASSWORD`/`.pgpass` plus a restore command in README.

**Acceptance criteria.** `bash -n` and `shellcheck` (if available) clean; the script is
executable; a failed `pg_dump` leaves no file; the directory is 0700; README documents
required env, scheduling and restore.

---

## Missing documentation

### D-13 · medium · missing

**What is wrong.** Beyond README/CONTRIBUTING there is no durable documentation:

- **Architecture overview** - the Django apps (`main`, `user`, `listing`, `order`,
  `payment`, `core`) and the Next.js frontend, their responsibilities and boundaries.
- **API reference** - the project exposes many endpoints (`/api/v1/...` in
  `listing/urls.py`, `/user/api/v1/...` in `user/urls.py`, `/payment/...`,
  `/order/...`) with no spec. DRF is installed; `drf-spectacular` would generate one.
- **Deployment runbook** - README has production bullets but no step-by-step deploy,
  rollback, or restore procedure.
- **Troubleshooting** - see D-14; the current section is Postgres-only.
- **Agent instructions** - see D-02.

**Fix.** Create `docs/architecture.md`, `docs/api.md` (or generated OpenAPI),
`docs/deployment.md` (build, env, migrate, static, TLS, health, backup/restore,
rollback) and `docs/troubleshooting.md`, and link them from README (CONTRIBUTING already
assumes `/docs` exists).

**Acceptance criteria.** `docs/` exists and is linked; the API spec covers every
registered URL prefix; a new operator can deploy and restore from the runbook alone.

### D-24 · info · missing

No `CHANGELOG.md` or release notes; the git history is the only record. Low priority,
but useful for an ops-facing repo.

---

## Other docs

### D-08 · medium · `frontend/README.md:1-36` and `README.md:58-64`

**What is wrong.** `NEXT_PUBLIC_API_BASE_URL` is mandatory for any `next` command in
production mode, but nothing says so except the code. Verified: `npm run lint` fails
with `Error: NEXT_PUBLIC_API_BASE_URL must be configured for production builds.`
(`frontend/next.config.mjs:4`) when the variable is unset, and passes when it is set to
`http://127.0.0.1:8000`. `frontend/README.md` never mentions it, the backend URL, CORS,
or cookies.

**Evidence.** `cd frontend && npm run lint` -> error; with
`NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000` -> "No ESLint warnings or errors".

**Fix.** Document `cp .env.example .env.local` and the variable in `frontend/README.md`
and in the AGENTS.md verification commands; note that production builds require HTTPS
(except localhost/127.0.0.1).

**Acceptance criteria.** `frontend/README.md` includes the env setup; `npm run lint`
works after following the docs.

### D-18 · medium · `frontend/README.md:1-36`

**What is wrong.** It is the untouched create-next-app boilerplate: it points at
`app/page.tsx` and `next/font` (the app actually uses `next/font/local`,
`frontend/app/layout.tsx:2`), lists yarn/pnpm/bun although the repo uses npm with a
lockfile, and recommends Vercel while the project ships Docker. It does not mention the
backend, `NEXT_PUBLIC_API_BASE_URL`, auth cookies, or the Docker workflow.

**Fix.** Rewrite it as a short project-specific doc: prerequisites, `npm ci`, env,
`npm run dev/lint/build`, Docker build, link to the root README and `docs/`.

**Acceptance criteria.** No boilerplate text remains; every command reflects this repo.

### D-16 · medium · `.github/ISSUE_TEMPLATE/custom.md:3`

**What is wrong.** The template front matter still contains
`about: Describe this issue template's purpose here.` and the file mixes bug reports,
feature requests and environment fields into one "custom" template. There is no
`config.yml` (to route security reports and contact links) and no pull request
template.

**Fix.** Replace with `bug_report.yml` / `feature_request.yml` (or fix the metadata),
add `config.yml` linking SECURITY.md and CONTRIBUTING.md, and add
`.github/PULL_REQUEST_TEMPLATE.md` mirroring the CONTRIBUTING checklist.

**Acceptance criteria.** No placeholder text; issue chooser links to the security
policy; PR checklist matches the quality workflow.

### D-21 · low · `README.md:2`, `frontend/app/layout.tsx:18`

**What is wrong.** The product is called "Real Estate System" in the README, "Nyumba"
in the frontend metadata, and the repository/images are "hello"/"nyumba" (`LICENSE`
names Lawrence Wafula; the remote is `bytecodediary/hello`). Contributors and agents
cannot tell which name is canonical.

**Fix.** Pick one product name, mention the others as historical aliases if needed, and
use it consistently in docs, image tags, default email and metadata.

**Acceptance criteria.** One canonical name in README, frontend metadata and Docker tags.

### D-22 · low · `.github/workflows/quality.yml:15-16,42-43`

**What is wrong.** Actions are referenced by mutable tags (`actions/checkout@v4`,
`actions/setup-python@v5`, `actions/setup-node@v4`, `docker/setup-buildx-action@v3`),
and there is no Dependabot configuration for pip/npm/GitHub Actions.

**Fix.** Enable Dependabot (`.github/dependabot.yml`) and, if desired, pin actions to
commit SHAs.

**Acceptance criteria.** Dependabot config exists; action pins are reviewed.
