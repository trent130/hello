# Fix log: Next.js 16 / React 19 upgrade, Node 22, CI action bumps

Date: 2026-12-12
Agent: fixer (frontend deps + this round's workflow file)

## Version moves

### Frontend (`frontend/package.json`)

| Package | Before | After |
| --- | --- | --- |
| next | ^14.2.23 (14.2.33 installed) | ^16.5.1 |
| react / react-dom | ^18.3.1 | ^19.3.1 |
| @types/react | ^18 | ^19.3.3 |
| @types/react-dom | ^18 | ^19.3.0 |
| eslint | ^8 | ^9.39.5 |
| eslint-config-next | ^14.2.23 | ^16.5.1 |
| @radix-ui/react-avatar | ^1.1.1 (1.1.2) | ^1.3.4 (Dependabot) |
| tailwind-merge | ^2.5.3 (2.6.0) | ^3.7.3 (Dependabot) |
| sharp | - | ^0.35.6 (added, production dep) |
| @types/node | ^22.20.8 | **kept** at ^22.20.8 |

Dependabot items taken: tailwind-merge 3.7.3, @radix-ui/react-avatar 1.3.4.
Skipped: @types/node 26.x - intentionally kept on the Node 22 major the project
runs, per instruction.

### Node runtime: 20 -> 22 LTS (vitest 5 requires >=22.12)

- `frontend/.nvmrc`: 20 -> 22
- `frontend/Dockerfile`: all four stages `node:20-alpine` -> `node:22-alpine`
- `.github/workflows/quality.yml`: `node-version: '20'` -> `'22'` (frontend + e2e jobs)
- `AGENTS.md`: canonical runtime line now Node **22**
- `frontend/package.json`: added `"engines": { "node": ">=22.12.0" }`

Not updated (outside this task's file list): `README.md`, `CONTRIBUTING.md`,
`frontend/README.md` still mention Node 20 in places.

### GitHub Actions (`.github/workflows/quality.yml`)

Tags verified with `git ls-remote --tags` before use:

- actions/checkout v4 -> **v7**
- actions/setup-python v5 -> **v7**
- actions/setup-node v4 -> **v7**
- docker/setup-buildx-action v3 -> **v4**

The workflow re-parses as YAML (checked with the `yaml` package) and no other
job content changed.

## Breaking-change migrations (Next 15/16, React 19, ESLint 9)

1. **Async `searchParams`** - `app/Pages/invoices/page.tsx` now types
   `searchParams` as `Promise<{ page?: string }>` and awaits it.
   Route handlers (`app/django/[...path]/route.ts`,
   `app/user/api/v1/auth/refresh/route.ts`) never used the `params` context, so
   they needed no change. No `cookies()`/`headers()`/`draftMode()` call sites
   exist in the app.
2. **React 19 JSX namespace** - `app/Pages/API/AuthProvider.tsx` imported the
   global `JSX` namespace (removed from @types/react 19); now imports
   `type JSX` from `react`.
3. **`next lint` removed** - `lint` script is now `eslint .`;
   `frontend/.eslintrc.json` replaced by `frontend/eslint.config.mjs` extending
   `eslint-config-next/core-web-vitals` and `eslint-config-next/typescript`
   (flat exports). ESLint 9 + eslint-config-next 16.
   - eslint-config-next 16 pulls react-hooks v7 compiler rules that flag
     pre-existing effects (`set-state-in-effect`, `immutability`). Those two
     rules are disabled with a comment so the upgrade stays lint-neutral
     instead of rewriting working pages.
   - `app/error.tsx` keeps a plain `<a href="/">` on purpose (an error
     boundary should reload the document); one-line
     `@next/next/no-html-link-for-pages` disable with the reason.
   - `e2e/auth.spec.ts` dropped an unused `login` import now that `eslint .`
     covers e2e.
4. **Dev-origin blocking (Next 16)** - `next.config.mjs` gained
   `allowedDevOrigins: ['127.0.0.1']`. Playwright's baseURL is
   `http://127.0.0.1:3100`, and Next 16 blocks dev assets/HMR from a hostname
   other than the one the server started with (`localhost`), which broke
   hydration in e2e (login form did a native submit). Dev-only setting.
5. **Generated file rewrites** - `next build` rewrote `frontend/tsconfig.json`
   (`jsx: react-jsx`, added `.next/dev/types/**/*.ts` to `include`) and
   `next-env.d.ts` (route/root-params type references). Both are Next-managed.
6. **Not applicable** - no `middleware.ts` exists, so no `proxy.ts` rename;
   `images.remotePatterns`, `skipTrailingSlashRedirect` and the CSP headers
   build without warnings. Fetch caching: the `/django` proxy handler is
   request-dependent (dynamic) and the API client runs in the browser, so the
   Next 15 fetch-default change does not alter behavior.

Side note: `next dev` writes agent instruction blocks into
`frontend/AGENTS.md`; the file is untracked and re-created on every dev run.

## Audit before/after

- **Before (prod only, `npm audit --omit=dev --audit-level=high`)**: failed -
  2 vulnerabilities (1 high, 1 critical): next <= 16.3.0-preview.10 (28
  advisories incl. RCE/DoS) and its bundled postcss.
- **After (prod only)**: `found 0 vulnerabilities` (exit 0).
- **After (all deps, dev included)**: 7 vulnerabilities (2 moderate, 4 high,
  1 critical) in dev-only tooling: brace-expansion, cross-spawn (critical),
  glob, minimatch. They come from the lint/openapi tooling tree and do not ship
  in the production image; left for a separate dependency sweep.

## Verification (frontend/, no dev server running)

- `npx tsc --noEmit` - pass.
- `npm run lint` - pass, 0 problems.
- `npm test` (vitest) - 2 files, 18 tests passed.
- `NEXT_PUBLIC_API_BASE_URL=https://api.example.invalid npm run build` -
  succeeds on a clean `.next` with no config warnings (Next.js 16.5.1,
  Turbopack).
- `E2E_API_PORT=8200 npx playwright test` - 9/9 passed. (First run had
  failures caused by the dev-origin blocking above; after the config fix, 8/9
  with one mobile-nav hydration flake that passed standalone, then 9/9 on the
  full re-run.)
- `docker build --tag nyumba-frontend:ci --build-arg NEXT_PUBLIC_API_BASE_URL=http://localhost:8000 frontend` -
  succeeds on node:22-alpine. (First attempt failed at `npm ci` with a
  transient registry network error; the retry succeeded.)
