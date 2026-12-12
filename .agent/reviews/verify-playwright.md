# Verification review - `fix-playwright` (A-04 / F-57)

Reviewer: independent subagent. Date: 2026-12-12.
Scope: working-tree changes only (no commits made by the workstream). Shared
files (`frontend/package.json`, `frontend/package-lock.json`, `Makefile`,
`.github/workflows/quality.yml`, `AGENTS.md`) also contain the OpenAPI
workstream's changes; only the Playwright / `@types/node` entries are attributed
here.

## Verdict

**PASS.** The declared results and the acceptance criteria were reproduced:
5 real-flow smoke specs against a throwaway database, computed-style
assertions for the visual-only states, and the runner wired into npm, Make,
CI and AGENTS.md. Non-blocking observations are at the end; none of them
breaks an acceptance criterion.

## What was run

Working directory `/home/desterio/Documents/projects/hello` unless noted.
No source file was modified by this review.

Environment: node v24.15.0 (the repo pins 20 in `frontend/.nvmrc`; CI uses
20), local `.venv` Python 3.14. Port 8000 was occupied by a pre-existing
`manage.py runserver` and 3000 by a pre-existing `next dev` (started 09:15,
before this review), so the API port was overridden to a free one:
**`E2E_API_PORT=8200`**, web port default **3100**.

### 1. The suite, three times

```
cd frontend && E2E_API_PORT=8200 npx playwright test   # 5 passed (20.8s)
cd frontend && E2E_API_PORT=8200 npx playwright test   # 5 passed (20.3s)
make e2e E2E_API_PORT=8200                             # 5 passed (26.1s)
```

Exit 0 each time; no retries, no flaky marks. The repeat runs also prove the
seed resets the favorite: after run 1 the townhouse is saved, and run 2 still
finds the button in the unsaved state.

### 2. Spec quality (can each test fail?)

- `home.spec.ts` - real hover/pressed states: captures the resting
  `background-color`, hovers, polls until it changes, then holds the mouse down
  and polls until `transform` is no longer `none`, releases off-target, and
  navigates to `/properties`. Would fail if the hover or active styles were
  removed.
- `auth.spec.ts` - focuses the Email input and polls for a non-`none`
  `box-shadow` (FD-01 focus ring), signs in through the real form, asserts the
  `/properties` redirect, the `Welcome, e2e_seeker` header from the `/me`
  probe, and that `/saved` renders the authenticated heading without the
  signed-out prompt. Not vacuous.
- `property-detail.spec.ts` - clicks the seeded apartment card, asserts the
  detail URL, the `h1` title, the "Back to properties" button and the seeded
  address. Not vacuous.
- `favorite.spec.ts` - logs in, opens the seeded townhouse, asserts the
  `Save property` button (seed guaranteed it starts unsaved), clicks it,
  waits for `Saved`, then asserts the property is listed on `/saved` and
  "Nothing saved yet" is absent. This exercises the persisted API state, not
  just local UI.
- `mobile-nav.spec.ts` - `test.use({ viewport: { width: 390, height: 844 },
  isMobile: true, hasTouch: true })` really applies the phone viewport. It
  asserts `aria-expanded`, panel visibility, Escape closing the panel
  (`toHaveCount(0)`) **and** `toggle` being focused afterwards (FD-02 focus
  restoration), then that navigating from the panel closes it. Not vacuous.

No spec asserts mere selector existence without a behavioural consequence, and
none is skipped or `fixme`.

### 3. Database isolation

- Config: backend webServer runs `migrate` + `scripts/seed_e2e.py` + `runserver`
  with `DB_NAME=/tmp/opencode/e2e.sqlite3` (override `E2E_DB`).
- Guard: running `scripts/seed_e2e.py` with the default settings exits 1 with
  "Refusing to seed the development database (db.sqlite3)."
- Idempotency: copied the e2e DB to `/tmp/opencode/probe-seed.sqlite3` and ran
  the seed twice - both exit 0; counts afterwards are 2 e2e users, 2 `E2E %`
  properties, 0 favorites (the reset is what makes the favorite spec repeatable).
- Repo DB untouched: `db.sqlite3` md5 `41de9a15aef2d8dc637d55b7cc008033` and
  mtime `2026-12-12 10:06:42` before and after all three runs. A copy of it has
  0 e2e users and 0 `E2E %` properties.

### 4. Config review (`frontend/playwright.config.ts`)

- `reuseExistingServer: false` for both servers; `baseURL` is the Next origin
  (`http://127.0.0.1:3100` by default); the backend health URL is `/health/`.
- Backend command is `mkdir -p <db dir> && migrate --noinput && seed_e2e.py &&
  runserver --noreload` from the repo root; frontend command is
  `npm run dev -- -p 3100` with `NEXT_PUBLIC_API_BASE_URL` pointed at the API
  port (the webServer env wins over `frontend/.env.local`).
- `workers: 1`, `fullyParallel: false` (the specs share the seeded DB), chromium
  project, `trace: "on-first-retry"`, `screenshot: "only-on-failure"`.
- No secrets: `SECRET_KEY: "e2e-only"` is a dummy and the credentials are
  committed fixtures. `.gitignore` covers `/test-results/` and
  `/playwright-report/` (confirmed with `git status --ignored`); after passing
  runs `test-results/` holds only `.last-run.json`, no screenshots or traces.

### 5. CI job

`.github/workflows/quality.yml` `e2e` job: checkout -> setup-python 3.12 +
`pip install -r requirements.txt` -> setup-node 20 + `npm ci` ->
`npx playwright install --with-deps chromium` -> `npx playwright test` in
`frontend/`. `E2E_PYTHON: python` makes the config use the CI interpreter
instead of the absent `.venv`; the webServer starts both servers itself, so no
service containers or secrets are needed. The order is correct and the job can
start both servers. It was not executed on GitHub Actions from this machine;
the same config ran locally (with the venv interpreter and node 24).

### 6. Adjacent checks after the `@types/node` bump

```
cd frontend && npx tsc --noEmit                                   # exit 0
cd frontend && NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run lint
                                                                 # No ESLint warnings or errors
cd frontend && npm test                                          # 18 passed (Vitest 5.1.2)
cd frontend && npm ci --dry-run                                   # up to date, exit 0
```

The bump is justified: `vitest@5.1.2` peers `@types/node@^22.0.0 || >=24.0.0`,
and 22.20.8 is installed and accepted by the lockfile.

### 7. Process/artifact probes

- No listeners or processes from the runs remain on 8200/3100; the only
  `next dev` is the pre-existing one on 3000 (pid 1294589, started 09:15).
- Artifacts on success: only `test-results/.last-run.json` and the html report;
  both ignored. Traces/screenshots are failure-only by config.
- `npm run e2e -- --list` lists exactly the 5 declared tests (fixtures.ts is not
  collected).

## Non-blocking observations (not acceptance failures)

1. `AGENTS.md` adds the e2e row directly above `Everything | make verify | all
   of the above pass`, but `make verify` does not depend on `e2e` (the fix log
   says that is intentional, like Docker builds). The table therefore implies
   e2e runs in `verify` when it does not; a note or moving the row below the
   `Everything` line would remove the ambiguity.
2. `make e2e` uses the 8000/3100 defaults and fails (by design,
   `reuseExistingServer: false`) when the dev servers are running. The
   override is documented in the Makefile comment and the fix log, not in
   AGENTS.md.
3. `docs/development.md` still says "There is no frontend test runner yet"
   although Vitest already existed and Playwright now does too. The file is
   outside this workstream's scope and was already stale for Vitest.
4. Node 20 (CI) is not available locally (only 24), and the e2e job itself was
   not run on Actions; the config is identical to what passed locally.
5. Playwright warned that Ubuntu 24.04 is not officially supported and used a
   fallback Chromium build; it launched and ran fine, so no system deps were
   missing.

## Files reviewed

`frontend/playwright.config.ts`, `frontend/e2e/fixtures.ts`,
`frontend/e2e/{home,auth,property-detail,favorite,mobile-nav}.spec.ts`,
`frontend/package.json`, `frontend/package-lock.json`,
`scripts/seed_e2e.py`, `Makefile`, `.github/workflows/quality.yml`,
`AGENTS.md`, `frontend/.gitignore`, `.agent/fixes/fix-playwright.md`.
