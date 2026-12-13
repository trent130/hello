# Verification review: edge-case frontend fix workstream (WT-FRONTEND)

Date: 2026-12-14
Reviewer: independent subagent (read-only on source; temporary probe specs removed afterwards)
Worktree: `/home/desterio/.local/share/opencode/worktree/f82fd0/edge-fix-frontend`
Branch: `fix/edge-frontend` (head `8cfb3d1`) based on `ee15b51`
Scope verified: `frontend/**` + `.agent/fixes/edge-fix-frontend.md`
Sources: `AGENTS.md`, `.agent/fixes/edge-fix-frontend.md`, `.agent/reviews/edge-frontend.md`,
`.agent/reviews/EDGE-CASES.md` (in the main checkout).

## VERDICT: PASS

All eight findings are fixed as claimed and the changed code is sound. Details and the
one coverage gap follow.

## 1. Scope and hygiene

`git diff ee15b51..fix/edge-frontend --stat`: 11 files, +371/-26.

- `frontend/app/Components/Layouts/{Footer,Header}.tsx`, `Components/property/PropertyCard.tsx`
- `frontend/app/libs/{utils.ts,utils.test.ts}`, `frontend/app/offers/page.tsx`,
  `frontend/app/properties/page.tsx`, `frontend/app/properties/[slug]/page.tsx`,
  `frontend/app/style/globals.css`
- `frontend/e2e/edge-cases.spec.ts`
- `.agent/fixes/edge-fix-frontend.md`

Every changed file is inside `frontend/**` or is the fix log. `git ls-files | grep node_modules`
returns 0 matches, so no `node_modules` content is tracked. Worktree is clean after the
probes were removed.

## 2. Commands run (all in the worktree, frontend unless noted)

| Check | Command | Result |
| --- | --- | --- |
| Types | `npx next typegen && npx tsc --noEmit` | pass (exit 0) |
| Lint | `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run lint` | pass, no warnings |
| Unit tests | `npm test` | 3 files, 29 tests passed |
| Build | clean `.next`, `NEXT_PUBLIC_API_BASE_URL=https://api.example.invalid npm run build` | pass, Next 16.5.1 Turbopack, 16 pages |
| E2E | `E2E_API_PORT=8600 E2E_WEB_PORT=3160 E2E_PYTHON=<shared venv> E2E_DB=/tmp/opencode/e2e-verify-edge.sqlite3 npx playwright test` | 15 passed (1.9m) |
| Audit | `npm audit --omit=dev --audit-level=high` | 0 vulnerabilities |

Local Node is v24.15.0 while `.nvmrc` pins 22; no version-specific behaviour was hit.

## 3. EF-01 - redirect hardening

Probed `safeRedirectPath` with a temporary vitest file (18 cases, all as expected):

| Input | Result |
| --- | --- |
| `//evil.example`, `/\evil.example`, `\\evil.example` | `/properties` |
| `https://evil.example`, `javascript:alert(1)` | `/properties` |
| `%5Cevil.example`, `%2F%2Fevil.example` (no leading slash) | `/properties` |
| `/%5Cevil.example`, `/%2F%2Fevil.example`, `/%255Cevil.example` | `/properties` |
| tab-prefixed `\t//evil.example`, `/%0A/evil.example` | `/properties` |
| ` /saved` (leading space) | `/properties` |
| `/saved`, `/saved?x=1` | allowed unchanged |
| `""`, `null`, `undefined` | `/properties` |

A backslash encoded five times (the decode loop leaves `%5C` after its five rounds) is
allowed, but the browser/URL parser does not percent-decode paths when resolving the
origin, so it remains a same-origin path - not a bypass. The committed `frontend/e2e/edge-cases.spec.ts:34` EF-01 test really does assert the
final origin: after `toHaveURL(/\/properties$/)` it checks
`expect(new URL(page.url()).origin).toBe(appOrigin)`. The unit test is a genuine regression
test: against the original function it fails for `/\evil.example`, `/%5C...`, `/%2F%2F...`,
`/%255C...` and `/%0A/...` (the `\\evil.example` case was already rejected by the old
leading-slash check).

## 4. EF-02..EF-05 - layout / overflow

The committed specs assert `scrollWidth <= innerWidth + 1` for the 320px header (signed out
and in), the 768px footer and the 375px offers page with a mocked 500-char token. They would
fail on the original defects (the review measured 58px / 52px / 7241px overflow).

Independent sweep with a temporary Playwright probe at **320, 375, 768 and 1440**:

- Public: `/`, `/properties`, `/properties/<slug>`, `/about`, `/Pages/contact/`, `/login`,
  `/register`.
- Signed in: `/saved`, `/account`, `/offers` (mocked 500-char provider response/message/slug).

Every route at every width passed `document.documentElement.scrollWidth <= innerWidth + 1`.
No clipping: the 768px footer email is visible inside the viewport with no ellipsis; a
mocked 400-char unbroken `PropertyCard` title at 375px keeps its full text (`toHaveText`),
wraps (card `scrollWidth <= clientWidth + 1`), and the price and title boxes stay inside the
card box. The header toggle right edge is <= 321 at 320px.

## 5. EF-06 - contrast

Computed WCAG ratios for `--subtle-foreground` against every surface token it can sit on:

| Theme | surface | background | surface-muted | brand-soft | success-soft | warning-soft | destructive-soft |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Light `#59655f` | 6.08 | 5.12 | **4.77** | 5.14 | 5.27 | 5.38 | 5.24 |
| Dark `#98a29d` | 6.28 | 6.81 | **5.49** | 5.85 | 5.88 | 5.78 | 6.24 |

Worst case is 4.77:1 (light, on `surface-muted`) and 5.49:1 (dark) - both >= 4.5:1. The
`text-subtle` usages are 11px labels/annotations on paper surfaces plus `aria-hidden`
icons; nothing is decorative-only that needs an exemption. Pass.

## 6. EF-07 / EF-08 - error states

Temporary probe with route mocks:

- Detail, 500 then 404: the first load shows `h1` "Property could not be loaded" plus the
  "Back to properties" link and "Try again". Clicking retry issues a second request and the
  404 then renders `h1` "Property not found" with the friendly alert "This property does not
  exist or is no longer listed." - the raw backend "Not found." is not shown. Pass.
- List, `max_price` 400 with `1e+50`: alert reads exactly
  "Maximum price: Ensure this value is less than or equal to the allowed maximum." - one
  period, no `1e+50`, no raw `max_price`, and the retry button is present. The committed
  `min_price` spec also proves the retry refetches. Pass.

## 7. Test quality

- All test changes are new files; no existing test was weakened or deleted.
- Each new e2e spec asserts the observable property of the bug (final origin, page scroll
  width, toggle position, alert text, retry refetch), so they can fail on the original code.
- The `beforeEach` warm-up of `/properties` in `edge-cases.spec.ts` is a dev-server compile
  workaround, not a product race: it only pre-compiles the post-login route that
  `expect(page).toHaveURL(...)` waits on. The specs still assert the final URL/origin and
  geometry after navigation; nothing is skipped or softened. I judge it acceptable.

## Coverage gap (not blocking the verdict)

The committed suite has no direct EF-05 (long card title) spec, no 1440-width assertion and
no automated EF-06 contrast check; the fix log does not claim them. I verified EF-05, all
four widths and EF-06 independently above, so the behaviour is correct - but if the
campaign's "regression spec for the overflow cases" is read to include EF-05 and the 1440
width, that item is incomplete. Everything else in the acceptance criteria is covered by
committed tests.

## Notes

- The e2e suite is dev-server-compile sensitive (observed once elsewhere as a cold-compile
  timeout); the warm-up note in the fix log matches that pre-existing behaviour.
- No source code was modified by this review; all temporary probe specs and test results
  were deleted, and `git status` in the worktree is clean.
