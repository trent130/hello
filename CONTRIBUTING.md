# Contributing to Nyumba

Thanks for helping improve the project. This guide covers the workflow; the
detailed command reference lives in [docs/development.md](docs/development.md).

## Ways to contribute

- **Bug reports** - open an issue with steps to reproduce, expected vs actual
  behavior, logs and your environment.
- **Feature requests** - describe the problem and why the change helps users.
- **Documentation** - update the relevant file in `docs/`, or the README.
- **Code** - pick an issue, or open one first for anything non-trivial.

Security issues must **not** be filed publicly - see [SECURITY.md](SECURITY.md).

## Setting up

Prerequisites: Python 3.12, Node 22, npm.

```bash
git clone https://github.com/bytecodediary/hello.git
cd hello

python3.12 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate

cd frontend
npm ci
cp .env.example .env.local
```

Run the two servers:

```bash
python manage.py runserver        # API on :8000
cd frontend && npm run dev        # UI on :3000
```

## Verification matrix

Run what your change touches, and `make verify` before opening a PR when
feasible. `make` wraps these commands and supplies development
`SECRET_KEY`/`DEBUG` defaults when no `.env` exists.

| Check | Command |
| --- | --- |
| Django checks | `make check` |
| Migration drift | `make migrate-check` |
| Python lint | `make lint` |
| Python format | `.venv/bin/ruff format --check <changed files>` |
| Targeted tests | `make test-app APP=<app>` |
| Full backend suite | `make test` |
| Frontend lint | `make frontend-lint` |
| Frontend types | `make frontend-types` |
| Frontend build | `make frontend-build` |
| Line limits | `make line-guard` |

Notes:

- Frontend commands run from `frontend/`; `NEXT_PUBLIC_API_BASE_URL` is
  required for lint/build (the Makefile defaults it to
  `http://127.0.0.1:8000`).
- If you change models, run `python manage.py makemigrations` and commit the
  migration with the model change.
- If you add a setting, update `.env.example` (or `frontend/.env.example`).

## Style

- **Python:** ruff (`pyproject.toml`, line length 100, rules `E,F,I,UP,B,DJ`).
  Run `make fmt` on files you changed; the backend has not been reformatted as a
  whole, so avoid unrelated formatting churn.
- **Frontend:** ESLint (`npm run lint`) and TypeScript (`npx tsc --noEmit`).
  Match the existing component and file naming.
- **Commits:** present tense, short imperative subject ("Add offer withdrawal").
- Keep changes scoped; separate refactors from behavior changes.

## Pull requests

1. Branch from `main`: `git checkout -b feature/my-feature`.
2. Make the change, add regression tests for bug fixes, update docs.
3. Run the verification matrix.
4. Push and open a PR using the template - describe what changed, how you
   verified it, and any risk.
5. Reference related issues (`Closes #123`). Maintainers review and may ask
   for changes; rebase on `main` if it moved.

## Code of conduct

By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).
Report unacceptable behavior to the enforcement contact listed there.
