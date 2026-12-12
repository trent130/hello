# Fix log: thin end-to-end smoke tests with Playwright

- **Workstream:** add Playwright smoke coverage (A-04, F-57, and the
  unverified visual fixes from the design pass: FD-01 focus ring, FD-02
  mobile navigation).
- **Date:** 2026-12-12
- **Result:** 5 smoke specs, all passing. No application source changed and no
  app bug had to be reported or `test.fixme`'d.

## What was added

| File | Purpose |
| --- | --- |
| `frontend/playwright.config.ts` | Starts Django (throwaway SQLite under `/tmp/opencode`) and Next dev on 3100, chromium project, trace on first retry, screenshot on failure. |
| `frontend/e2e/fixtures.ts` | Seeded credentials, property titles, `login()` helper, computed-style helper. |
| `frontend/e2e/home.spec.ts` | Home hero visible; CTA hover changes background; pressed state scales; CTA navigates to `/properties`. |
| `frontend/e2e/auth.spec.ts` | Seeded seeker logs in through the real form, lands on `/properties`, header shows `Welcome, e2e_seeker`, `/saved` is authenticated. Also asserts the Email input gets a non-`none` `box-shadow` focus ring (FD-01). |
| `frontend/e2e/property-detail.spec.ts` | Opens a card from the list, asserts the detail URL, `h1` title, back button and address. |
| `frontend/e2e/favorite.spec.ts` | Logs in, saves a property, asserts the button flips to `Saved`, then asserts it appears on `/saved`. |
| `frontend/e2e/mobile-nav.spec.ts` | 390x844 touch viewport: menu toggle opens the panel (`aria-expanded`), Escape closes it and restores focus, a link navigates and closes it (FD-02). |
| `scripts/seed_e2e.py` | Idempotent fixtures: seeker, approved provider, 2 published properties, favorites reset. Refuses to run against the repo `db.sqlite3`. |
| `frontend/package.json` | `"e2e": "playwright test"`; `@playwright/test` dev dependency. |
| `Makefile` | `make e2e` (ports overridable with `E2E_API_PORT` / `E2E_WEB_PORT`). |
| `.github/workflows/quality.yml` | `e2e` job: backend deps, `npm ci`, `playwright install --with-deps chromium`, `npx playwright test`. No secrets needed. |
| `AGENTS.md` | One verification-matrix row for `make e2e`. |
| `frontend/.gitignore` | Ignores `test-results/` and `playwright-report/`. |

## Spec status

| Spec | Status | Notes |
| --- | --- | --- |
| `home.spec.ts` | PASS | |
| `auth.spec.ts` | PASS | |
| `property-detail.spec.ts` | PASS | |
| `favorite.spec.ts` | PASS | |
| `mobile-nav.spec.ts` | PASS | |

No skips and no `test.fixme`. Final run: `5 passed (21.0s)`.

## Issues found

- **No application bugs surfaced.** Two first-run failures were selector
  mistakes in the new tests, fixed in the tests only:
  - the footer renders a `Sign in` link on every page, so the auth spec now
    asserts the signed-out shortlist prompt is absent instead;
  - the property detail page has two "Back to properties" buttons (visible
    text + icon `aria-label`), so the spec uses `exact: true`.
- **Pre-existing dependency conflict (not introduced here):** `vitest@5.1.2`
  peers `@types/node@^22 || >=24` while the project pinned `^20`, so
  `npm install` failed with `ERESOLVE`. `@types/node` was bumped to `^22`
  (the only scope-adjacent fix); after that `npm ci --dry-run` is clean and
  `npm test` (18 unit tests) still passes.

## Environment notes / deviations

- Port 8000 was already occupied by an existing `manage.py runserver` and
  port 3000 by an existing `next dev`. The suite was run with
  `E2E_API_PORT=8100`; Next used 3100 as required. Ports are configurable so
  the default remains 8000/3100.
- `npx playwright install chromium` succeeded, but Playwright warned the OS
  (Ubuntu 24.04) is not officially supported and downloaded the fallback
  build. Chromium launched and ran the suite without missing libraries, so
  `playwright install-deps` was not needed.
- `frontend/.env.local` points at 8000; the webServer `env` wins, so the e2e
  frontend proxied to 8100 during the run.

## Database isolation

The backend webServer is always started with
`DB_NAME=/tmp/opencode/e2e.sqlite3` (override with `E2E_DB`), and `migrate` +
`seed_e2e.py` run against that file only. Verified after the run:
`/tmp/opencode/e2e.sqlite3` exists; the repo `db.sqlite3` contains zero e2e
users and zero `E2E %` properties (checked on a copy). Its mtime changed at
10:06 while an unrelated pre-existing dev server was serving the app - not
during any e2e command - and has not changed since.

## Commands

```bash
# one-time
cd frontend && npm install -D @playwright/test && npx playwright install chromium

# run (this environment needed a free API port)
cd frontend && E2E_API_PORT=8100 npx playwright test
# or
make e2e E2E_API_PORT=8100

# verification
cd frontend && npx tsc --noEmit
cd frontend && NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run lint
cd frontend && npm test
.venv/bin/ruff check scripts/seed_e2e.py
.venv/bin/ruff format --check scripts/seed_e2e.py
```

## CI

A dedicated `e2e` job was added to `.github/workflows/quality.yml`. It needs
no secrets: Playwright starts both servers with an ephemeral SQLite database
and installs Chromium with system dependencies on the runner. It is kept out
of `make verify` (like Docker builds) because it is slower and browser-based.
