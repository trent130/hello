# Development

## Prerequisites

- Python **3.12** (`.python-version`; CI and Docker use 3.12)
- Node **20** and npm (`frontend/.nvmrc`)
- Optional: Docker for the production-like stack

## Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                # safe development defaults
python manage.py migrate

cd frontend
npm ci
cp .env.example .env.local
```

The local `.venv` in this checkout may use a newer Python than 3.12; the code
must still work on 3.12.

## Run

```bash
python manage.py runserver          # API  http://127.0.0.1:8000
cd frontend && npm run dev          # UI   http://localhost:3000
```

The frontend calls the API origin in `NEXT_PUBLIC_API_BASE_URL`
(`frontend/.env.local`, default `http://127.0.0.1:8000`).

## Commands

Use the `Makefile` - it is the same set of checks documented in `AGENTS.md`:

```bash
make check            # Django system checks
make migrate-check    # models vs migrations drift
make test             # full backend suite
make test-app APP=listing
make lint             # ruff check .
make fmt              # ruff --fix + format (pass FILES=<path> to limit)
make frontend-lint    # next lint
make frontend-types   # tsc --noEmit
make frontend-build   # next build
make frontend-check   # lint + types + build
make line-guard       # 500-line file cap (docs/line-limits.md)
make verify           # everything above
```

Without `make`:

```bash
SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py check
.venv/bin/python manage.py test
.venv/bin/ruff check .
cd frontend && NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run lint
cd frontend && npx tsc --noEmit
```

## Tooling

- `pyproject.toml` configures ruff (line length 100, target py312, rules
  `E,F,I,UP,B,DJ`) and coverage. `E501` is ignored because the backend has not
  been reformatted as a whole; app-scoped per-file ignores document existing
  debt.
- `.pre-commit-config.yaml` runs ruff, ruff-format, whitespace/EOF checks,
  frontend ESLint and the line-limit guards (500 lines per code file, 1,000
  changed lines per commit - see [line-limits.md](line-limits.md)). Install
  with `make precommit-install`
  (`.venv/bin/pip install pre-commit && .venv/bin/pre-commit install`).
- `.editorconfig` sets LF, UTF-8 and indentation (4 spaces Python, 2 elsewhere).

## Environment

`.env` is the backend contract (see `.env.example`); `frontend/.env.local` is
the frontend contract (`frontend/.env.example`). Both are git-ignored; the
examples are tracked. If you add a setting, add it to the matching example in
the same change.

## Tests

Backend tests live in `<app>/tests/` packages (split into themed
`test_*.py` modules, with shared fixtures in helper/base modules) and use
Django's test runner. Run a targeted app or label while iterating, the full
suite before finishing:

```bash
make test-app APP=payment
make test
```

The frontend has a Vitest unit suite (`cd frontend && npm test`) and a Playwright
smoke set (`make e2e`, which starts Django and Next on a throwaway database);
frontend
verification is lint + type-check + build.

## Frontend

```bash
cd frontend
npm run dev     # dev server
npm run lint    # eslint (needs NEXT_PUBLIC_API_BASE_URL for production-mode config)
npm run build   # production build
npm start       # serve the build
```

All API calls go through `app/libs/api.ts`. Reusable components live in
`app/Components/`, shared types in `app/type/`. Do not add a second route tree
next to the legacy `app/Pages/` one.

## Troubleshooting

- **`ImproperlyConfigured: SECRET_KEY ...`** - no `.env` and no exported
  `SECRET_KEY`; the Makefile supplies a development default.
- **`next lint` fails with `NEXT_PUBLIC_API_BASE_URL must be configured`** -
  export it or copy `frontend/.env.example` to `.env.local`.
- **403/401 from the UI** - check CORS/CSRF origins, cookies and that both
  servers run (8000 and 3000).
- **PostgreSQL connection errors** - see [deployment.md](deployment.md).
