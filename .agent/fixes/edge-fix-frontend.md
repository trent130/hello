# Fix log: edge-case frontend review (WT-FRONTEND)

Source review: `.agent/reviews/edge-frontend.md` (2026-12-14).
Branch: `fix/edge-frontend`. Scope: `frontend/**` only.

## Findings

| ID | Severity | Verdict | Change |
| --- | --- | --- | --- |
| EF-01 | High | **fixed** | `safeRedirectPath` now rejects backslashes and control characters, decodes percent-encoding up to 5 times before re-checking (so `%5C`, `%2F%2F` and double-encoded variants are caught), requires a single leading `/`, and finally validates the value through the URL parser against the current origin. Covered by `app/libs/utils.test.ts` (`//`, `/\`, `\\`, `https://`, `javascript:`, `%5C`, `%2F%2F`, double-encoded `%255C`, encoded newline, valid `/saved?x=1`) and the EF-01 e2e login test. |
| EF-02 | Medium | **fixed** | Header auth cluster uses `gap-2` below `sm` (from `gap-3`) and the secondary "Create account" control is hidden below `sm`; the mobile menu toggle is now on-screen at 320px, signed out and signed in. |
| EF-03 | Medium | **fixed** | Footer grid is `sm:grid-cols-2` / `lg:grid-cols-6` (instead of `md:grid-cols-6`), and the contact column/list items/links get `min-w-0` + `break-words` with `shrink-0` icons. No horizontal overflow at 768px. |
| EF-04 | Medium | **fixed** | `/offers` article and its header block get `min-w-0`, the slug/message/provider response get `break-words`, and the status badge is `shrink-0`. Verified with a mocked 500-character unbroken token at 375px. |
| EF-05 | Low | **fixed** | `PropertyCard` title gets `min-w-0 break-words` so a long unbroken title wraps instead of pushing the price/facts out of the card. |
| EF-06 | Low | **fixed** | `--subtle-foreground` darkened to meet WCAG AA on every surface it is used on. Light: `#59655f` (>= 4.77:1 worst case on `#e0e5e1`; 5.12:1 on `#eaece9`; 6.08:1 on `#ffffff`). Dark: `#98a29d` (5.49:1 on `#252b28`; 6.28:1 on `#1b201e`; 6.81:1 on `#141817`). The token stays usable for annotations, not just decorative icons. |
| EF-07 | Low | **fixed** | Property-detail error state now has an `h1` ("Property not found" for 404s, "Property could not be loaded" otherwise), a "Back to properties" link to `/properties`, and a "Try again" button that refetches. |
| EF-08 | Low | **fixed** | List errors are formatted as one sentence with a single period, known DRF field names become human labels (`min_price` -> "Minimum price"), scientific notation is replaced with "the allowed maximum", and the alert offers a "Try again" action. |

Deferred: none.

## Regression coverage added

- `frontend/app/libs/utils.test.ts` - unit tests for `safeRedirectPath`.
- `frontend/e2e/edge-cases.spec.ts`:
  - EF-01: login with `next=%2F%5Cevil.example` ends on `/properties` on the app origin.
  - EF-02: at 320px the header does not scroll horizontally and the menu toggle's right edge is inside the viewport (signed out and signed in).
  - EF-03: at 768px the page (footer included) does not scroll horizontally.
  - EF-04: `/offers` with a mocked unbreakable provider response/message/slug does not scroll horizontally at 375px.
  - EF-07: detail error state shows the heading, back link and retry.
  - EF-08: list error renders "Minimum price: Enter a number." (no double period) and the retry refetches.

## Evidence

| Check | Result |
| --- | --- |
| `npx next typegen && npx tsc --noEmit` | pass |
| `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run lint` | pass (no warnings) |
| `npm test` | 3 files, 29 tests passed |
| `NEXT_PUBLIC_API_BASE_URL=https://api.example.invalid npm run build` (clean `.next`) | pass |
| `E2E_API_PORT=8500 E2E_WEB_PORT=3150 E2E_PYTHON=<shared venv> E2E_DB=<throwaway sqlite> npx playwright test` | 15 tests passed |

Note: the Playwright suite starts a fresh Next dev server, and the first
navigation to an uncompiled route can exceed the 10s expect timeout on a cold
cache (observed once for `auth.spec.ts` and `mobile-nav.spec.ts`; both passed
on immediate rerun). This is a dev-server compile race, not a product
regression, and is pre-existing. The new specs warm `/properties` in
`beforeEach` for the same reason.
