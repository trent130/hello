# Master findings & fix plan

Consolidated from `.agent/reviews/{backend,frontend,docs-ops,architecture}.md`.
Raw finding count: **193** (A-01..A-30, B-01..B-45, D-01..D-24, F-01..F-60, FD-01..FD-34).
Many IDs are the same issue seen from different angles; the wave plan below
assigns each issue to exactly one owner.

## Severity snapshot

| Severity | Representative items |
| --- | --- |
| Blocker | B-01 stuck payment intents, B-02 listing delete destroys payment history, F-01 CSRF unreadable cross-host, A-01 placeholder AGENTS.md |
| High | B-03 checkout IntegrityError, B-04 offer PATCH 500, B-05 network call under row lock, B-07 broken order URLs, red test baseline, F-02/F-03/F-04/F-05, FD-01 broken focus ring, FD-02 no mobile nav, D-01/D-03/D-04/D-06 docs/containers |
| Medium | ~90 items: security hardening, dead/half-wired code, env contract, design details, states, a11y |
| Low / info | ~60 items: hygiene, naming, duplication, polish |

## Cross-report duplicates (fix once)

- Red tests: A-02 = B-06 = D-05.
- `AGENTS.md` template: A-01 = D-02.
- `frontend` in `INSTALLED_APPS`: A-06 = B-40 = D-23.
- Missing Python lint/format: A-03 = A-25 (CI part) = D-12.
- Env contract drift: A-16 = D-07 = D-17.
- Frontend no tests: A-04 = F-57.
- `authenticated` no-op: A-20 = F-24.
- Mobile nav: F-14 = FD-02.
- No browser verification possible: stated in frontend report; applies to every visual FD item.

## Fix waves

Waves run through the fix-review-loop skill: one fixer, then an independent
reviewer, max 3 rounds, then escalate. No commits are made; changes stay in
the working tree.

### Wave 1 (parallel, disjoint file scopes)

| Workstream | Owns | Files |
| --- | --- | --- |
| `fix-agentic-docs` | A-01,A-03,A-21,A-22,A-23,A-24,A-27,A-30; D-01,D-02,D-03,D-07,D-08,D-10,D-11,D-13,D-14,D-15,D-16,D-18,D-20,D-21,D-24; F-58 | AGENTS.md, README, CONTRIBUTING, SECURITY, CoC, .env.example, frontend/.env.example, .gitignore, frontend/.gitignore, pyproject.toml, pre-commit, Makefile, .editorconfig, version pins, docs/**, PR template, dependabot, issue templates, frontend/README |
| `fix-containers-ops` | D-04,D-06,D-09,D-12,D-17(compose),D-19,D-22(workflow); A-18(Docker/CI side) | .dockerignore, frontend/.dockerignore, Dockerfile, frontend/Dockerfile, docker-compose.yml, scripts/backup_postgres.sh, .github/workflows/quality.yml |
| `fix-backend-money` | B-01,B-02,B-03,B-05,B-07,B-11,B-13,B-18(throttle class),B-20,B-21,B-24,B-35,B-45,B-06(payment test) | payment/**, order/**, PropertyDetailView.destroy only in listing/views.py |
| `fix-backend-accounts` | B-04,B-06(registration),B-08,B-09,B-10,B-15,B-16,B-19,B-23,B-25,B-26,B-27,B-28,B-29,B-31,B-32,B-33,B-34,B-36,B-37,B-38/B A-07,B-40,B-41,B-42,B-43,B-44; A-06,A-17; B-18(settings) | user/**, listing/** (except destroy), core/**, main/**, settings.py, payment/throttles.py, requirements.txt |
| `fix-frontend` | F-01..F-57,F-59,F-60; FD-01..FD-34; A-19,A-20; A-04 minimal (if feasible) | frontend/app/**, frontend/package.json, next.config.mjs, tailwind.config.ts, tsconfig.json |

### Wave 2 (after Wave 1 reviews)

- `fix-backend-followup`: B-12, B-14, B-17, B-30, B-39 (needs a product decision), plus any Wave 1 items that did not converge.
- `fix-frontend-followup`: remaining low-severity F/FD items and test infrastructure if not done.
- Final full verification: backend suite, frontend tsc/lint/build, docs command audit.

## Deferred - needs a product decision

These change product direction or remove whole domains; they are NOT fixed
without confirmation:

- **Legacy commerce stack** (A-05, B-11 partly): retire cart/order or integrate it with payment intents.
- **Legacy profile models** (A-14, B-12): finish Owner/Agent/Client/Tenant/Verification/Appointment or remove them.
- **Legacy URL aliases** (A-09, B-39): deleting them breaks old clients; needs a deprecation window.
- **Payment/Transaction ledger vs PaymentIntent** (A-05, B-02): keeping both as immutable ledger vs collapsing.
- **Frontend legacy `Pages/` tree** (A-12, F-22, F-40): delete after redirects are consolidated.
- **Large features**: OpenAPI schema + generated types (A-11), frontend e2e (A-04), service-layer extraction (A-10), coverage gates (A-26), full settings split (A-16).

## Security pass (`.agent/reviews/security.md`)

35 findings S-01..S-35, deduped against A/B/D/F IDs in the report's mapping.
No critical findings, no proven IDOR, secret scan clean (tracked files + history).
Operator decision: fix **everything in the report**, merged with the backend wave.

Ownership in the merged backend waves:

| Workstream | Security IDs |
| --- | --- |
| `fix-dependencies` (running) | S-01, S-12 |
| `fix-backend-money` | S-03 (=B-01), S-04 (=B-02), S-05 (=B-05), S-06 (=B-18), S-13 (=B-14/B-13), S-17, S-31, S-35 |
| `fix-backend-accounts` | S-02 (=B-15), S-07 (=B-16), S-08 (=B-19), S-09 (=B-32/D-17), S-10 (=B-33), S-11 (=B-17), S-14 (=B-36), S-15 (=B-24 part), S-16 (=B-34), S-18 (=B-31), S-19, S-20 (=B-28), S-21, S-22, S-23, S-26, S-27, S-28, S-30, S-32 (=B-43), S-34 |
| `fix-containers-ops` (follow-up) | S-25 (backup encryption policy), S-33 (Redis auth) |
| Deferred with reason | S-24 (admin throttling needs an edge/design decision), S-29 (`__Host-` cookie prefix is a breaking cookie rename) |

## Final status (2026-12-12)

Fix logs: `.agent/fixes/*.md`. Reviewer verdicts: `.agent/reviews/verify-*.md`.

| Workstream | Verdict | Notes |
| --- | --- | --- |
| fix-agentic-docs | PASS | 2 non-blocking observations fixed after the review |
| fix-containers-ops | Done at round cap | Round 3 verified by the orchestrator (`--force-exclude` reproduction) |
| fix-dependencies | PASS | pip-audit: 0 advisories |
| fix-backend-money | PASS | Fresh-DB migrations incl. rollback, 9 edge probes, suite green |
| fix-backend-accounts | PASS on all but B-38; B-38 re-check cancelled, verified by the orchestrator | Push implemented and covered by 4 tests |
| fix-frontend | Done at round cap | Round 3 verified by the orchestrator (tsc, 18/18 tests); no browser available |

Final verification (orchestrator): `make check`, `make migrate-check`, `make lint`,
`make test` -> **123 tests OK**, `make frontend-check` -> build OK, `npm test` ->
18/18, changed-file `ruff format --check --force-exclude` -> clean after
formatting 31 changed files. `git status` holds the complete, uncommitted diff.

Still open: the deferred product decisions above, S-24/S-26/S-29/S-31, the cart
half of S-15, the payment-intent half of B-17/S-11, S-25/S-33, and the AI pentest
(blocked on a staging environment; ROE drafted at `.agent/pentest/ROE.md`).

## Second campaign (operator-directed)

| Item | Status |
| --- | --- |
| S-24 admin exposure | Fixed: `ADMIN_ALLOWED_NETWORKS` middleware + edge guidance (`87f9a5f`). |
| Commerce retirement (A-05, B-11, B-39) | Fixed: intent is the money source of truth, order stack retired with 410 tombstones (`3450b4d`). |
| Profile retirement (A-14, B-12) | Fixed with a data-loss migration (`f304bc4`). |
| URL alias deprecation (A-09, B-39) | Fixed: Deprecation/Sunset headers + hit logging (`41f9e5e`). |
| S-29 cookie prefix | Fixed for access/session/CSRF; refresh cookie exempt (path-scoped, S-10) (`1a1cadf`). |
| S-26 Argon2 | Fixed: Argon2 default, legacy hashers kept (`1d0b093`). |
| Coverage ratchet (A-26) | Fixed: baseline 80.89%, floor 80, CI-enforced (`9cd583f`). |
| OpenAPI + generated TS types (A-11) | In progress (`fix-openapi`). |
| Playwright smoke flows (A-04) | Pending after the OpenAPI workstream frees `frontend/package.json`. |
| Service-layer extraction (A-10) | Opportunistic; not started. |
| AI pentest | Blocked: staging environment + ROE approval needed. |
