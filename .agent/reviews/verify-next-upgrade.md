# Verification: Next.js 16 / React 19 / Node 22 upgrade

- Date: 2026-12-12
- Reviewer: independent review subagent (did not write the changes)
- Workstream: `fix-next-upgrade`
- Fix log reviewed: `.agent/fixes/fix-next-upgrade.md`

## Verdict

**PASS**

Every acceptance criterion was verified by execution or by reading the diff.
No blocking finding. Non-blocking notes are listed at the end.

## Method / environment note

The main working tree is shared with another concurrently running process that
keeps (re)starting a `next dev` server on port 3001 and deleting `.next`; my
first in-place build failed with `ENOENT` on `.next/static/...` because of that
race. To get deterministic results I snapshotted the exact working tree into
`/home/desterio/Documents/projects/.verify-next-upgrade/hello` (rsync of all
files except `node_modules`, `.next`, `.venv`, media; `node_modules`
hardlinked, `.venv` symlinked) and ran every check there. A recursive diff of
the snapshot against the original `frontend/` was empty at snapshot time (and
only the generated, gitignored `tsconfig.tsbuildinfo` differs now), so the
results below apply to the reviewed tree.

- Local runtime: Node **v24.15.0**, npm 12.2.3 (no Node 22 install locally;
  `engines` is `>=22.12.0`, so v24 is satisfied; CI/Docker run Node 22).
- E2E used isolated ports 8200 (API) / 3200 (web) and a private SQLite file,
  because `/tmp` (tmpfs) was 100% full from other sessions' artifacts; a
  `TMPDIR` on the /home filesystem was used instead. Nothing of other
  sessions was touched.

## Executed checks (from `frontend/`)

| Check | Command | Result |
| --- | --- | --- |
| Types | `npx tsc --noEmit` | PASS (exit 0) |
| Lint | `npm run lint` (`eslint .`) | PASS, 0 problems (exit 0) |
| Build | `rm -rf .next && NEXT_PUBLIC_API_BASE_URL=https://api.example.invalid npm run build` | PASS - Next.js 16.5.1 (Turbopack), 16 routes, no config warnings |
| Unit tests | `npm test` (vitest) | PASS - 2 files, 18 tests |
| E2E | `E2E_API_PORT=8200 E2E_WEB_PORT=3200 npx playwright test` | PASS - 9/9 chromium tests |
| Filename conventions | `npm run check:filenames` | PASS (part of `make frontend-check`) |
| Prod audit | `npm audit --omit=dev --audit-level=high` | PASS - `found 0 vulnerabilities` (exit 0) |
| Lockfile consistency | `npm ci --dry-run` | PASS - `up to date` |

The build was run with no dev server alive. The e2e run exercises the auth
flow, the CSRF-protected favorite POST through the proxy, the `/django` and
`/user/api/v1/auth/refresh/` routes, mobile nav and theme - all pass on Next
16 / React 19.

Production server spot check (`npm start` on the built output, port 3300):

- `/`, `/login`, `/about`, `/properties`, `/saved` -> HTTP 200.
- Security headers unchanged: `X-Content-Type-Options`, `X-Frame-Options`,
  `Referrer-Policy`, `Permissions-Policy`, `Strict-Transport-Security`, and the
  full CSP are served.
- Metadata intact: `<title>Nyumba - Find a place to belong</title>` and the
  description meta tag render.

## Dependencies

`npm ls next react react-dom eslint eslint-config-next @types/node sharp tailwind-merge @radix-ui/react-avatar --depth=0`:

```
@radix-ui/react-avatar@1.3.4   next@16.5.1          sharp@0.35.6
@types/node@22.20.8           react@19.3.1         tailwind-merge@3.7.3
eslint-config-next@16.5.1     react-dom@19.3.1
eslint@9.39.5
```

- All required versions present; `@types/node` stays on the 22.x runtime major.
- `sharp` is in `dependencies` (not devDependencies), so it ships in the
  Docker `production-dependencies` stage (`npm ci --omit=dev`).
- Lockfile diff vs `HEAD` (parsed and compared package by package):
  78 changed, 100 added, 29 removed, **0 downgrades**. Every change is an
  upgrade driven by the Next/React/ESLint bump or a transitive of it; removed
  entries are old transitive packages no longer required.
- `engines`: `{"node": ">=22.12.0"}`; current Node satisfies it.

Dev-only audit remainder (production tree is clean): 7 advisories, all
transitive in the lint/openapi tooling tree - `cross-spawn` (critical),
`brace-expansion`, `glob`, `minimatch`, `picomatch` (high),
`postcss-selector-parser`, `yaml` (moderate). None are direct dependencies and
none ship in the production image.

## Code and configuration probes

**Async request APIs (Next 15/16)** - grepped every `params`/`searchParams`/
`cookies()`/`headers()`/`draftMode()` in `app/**`:
- `app/Pages/invoices/page.tsx` is the only server component taking
  `searchParams`; it is typed `Promise<{ page?: string }>` and awaited
  (`await undefined` is safe when absent).
- `app/properties/[slug]/page.tsx` is a client component using `useParams()`;
  `login`, `properties`, `register` use `useSearchParams()` - not async APIs.
- Both route handlers (`app/django/[...path]/route.ts`,
  `app/user/api/v1/auth/refresh/route.ts`) take only `request` and never use
  the `params` context - no migration needed.
- No `cookies()`, `headers()` or `draftMode()` call sites exist.

**ESLint 9 flat config** (`frontend/eslint.config.mjs`):
- Extends `eslint-config-next/core-web-vitals` + `eslint-config-next/typescript`.
- Disables exactly two rules, globally, with a justification comment:
  `react-hooks/set-state-in-effect` and `react-hooks/immutability`.
- Re-enabling them on the CLI flags 8 pre-existing patterns in 8 files that
  this workstream never touched (`Header.tsx`, `ContactForm.tsx`,
  `InvoicesTable.tsx`, `profile/page.tsx`, `offers/page.tsx`,
  `properties/page.tsx`, `provider/listings/page.tsx`, `saved/page.tsx`) -
  the "pre-existing" justification is accurate.
- Config still catches real errors: a `--stdin` probe produced
  `@typescript-eslint/no-explicit-any` (error), `no-unused-vars`,
  `@next/next/no-img-element`; exit 1.
- `eslint .` covers `app/**`: 70 files linted, 56 under `app/`; probe files
  placed in `.next/`, `coverage/`, `playwright-report/`, `test-results/` were
  correctly ignored, while `app/__probe__.ts` was linted.
- `frontend/.eslintrc.json` is deleted from the working tree; no
  `.eslintignore` or `next lint` reference remains anywhere.

**`next.config.mjs`** - the only change is `allowedDevOrigins: ['127.0.0.1']`.
CSP, `headers()`, `images.remotePatterns` and `skipTrailingSlashRedirect` are
untouched (diff shows one hunk). In Next 16.5.1 the option is consumed only in
`server/lib/router-utils/block-cross-site-dev.js`, whose call sites in
`router-server.js` are all gated by `development` / `opts.dev` - it has no
production effect (confirmed by the successful production server run).

**Behavior diff** - `git diff -- frontend/app/libs frontend/app/Pages/API
frontend/app/django frontend/app/user` shows exactly one line: the
`type JSX` import added to `AuthProvider.tsx`. No logic changes. The other app
changes are the declared ones: async `searchParams` in `invoices/page.tsx`
and the justified one-line eslint disable in `error.tsx` (removing the disable
reproduces the `@next/next/no-html-link-for-pages` error). `e2e/auth.spec.ts`
only dropped an unused import.

**React 19 removed APIs** - no `ReactDOM.render`, `react-dom/test-utils`,
`defaultProps`, `propTypes`, `createFactory`, `findDOMNode`,
`unmountComponentAtNode`, legacy-context or `useFormState` usages. `forwardRef`
(used by the UI primitives) is still supported in React 19.

**Node 22** -
- `frontend/Dockerfile`: all four stages `node:22-alpine`.
- `.github/workflows/quality.yml`: both frontend and e2e jobs `node-version: '22'`.
- `frontend/.nvmrc`: `22`; `AGENTS.md`: "Node **22**"; `engines`: `>=22.12.0`.

**GitHub Actions** - tags in `quality.yml` are exactly `actions/checkout@v7`,
`actions/setup-python@v7`, `actions/setup-node@v7`,
`docker/setup-buildx-action@v4`; the workflow parses as YAML (all 6 jobs) and
the tags exist upstream (`git ls-remote --tags` returned `refs/tags/v7` for
checkout/setup-python/setup-node and `refs/tags/v4` for setup-buildx-action).

**Generated files** - `next-env.d.ts` is gitignored (generated); `tsconfig.json`
was rewritten by Next 16 (`jsx: react-jsx`, `.next/dev/types` include) and a
build leaves it unchanged, so the committed state is what Next produces.

## Docker

`frontend/Dockerfile` has `COPY --from=builder /app/public ./public` in the
runner stage and `frontend/public/.gitkeep` exists (with a comment explaining
why), so the empty `public/` directory survives in git and in the build
context. **The Docker image build was not re-run in this review** (the fixer
reports it succeeded on `node:22-alpine`); only the Dockerfile content was
inspected.

## Non-blocking notes

1. Stale Node 20 mentions remain outside the accepted scope:
   `README.md` (lines 28/35/40), `CONTRIBUTING.md:18`,
   `frontend/README.md:8` and the issue-template placeholder in
   `.github/ISSUE_TEMPLATE/bug_report.yml:52`. The fix log already discloses
   this; the acceptance criteria only require Docker/CI/.nvmrc/AGENTS/engines.
   `README.md` is also being touched by the concurrent Python workstream.
2. The two react-hooks rules are disabled globally rather than per file; a
   future cleanup could scope the disables to the 8 affected files.
3. Verification ran on the locally installed Node v24.15.0 (no Node 22
   available on this machine). CI and Docker pin Node 22; nothing in the code
   depends on a Node-24-only feature.
