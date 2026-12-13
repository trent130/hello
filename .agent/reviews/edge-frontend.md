# Edge-case frontend review (adversarial)

Date: 2026-12-14
Scope: Next.js 16 / React 19 UI in `frontend/` against the Django API.
Method: Playwright (Chromium, one worker) with the repo's own `playwright.config.ts`
(Django on a throwaway SQLite DB, Next dev on 3100, API on 8400), plus
`page.route` mocks for network failure and hostile backend payloads, and
`curl --path-as-is` for raw proxy paths. Five short runs, one spec at a time.
All temporary specs (`frontend/e2e/edge-*.spec.ts`) were deleted afterwards;
no source file was modified.

## Summary

| ID | Severity | Area | Finding | Effort |
| --- | --- | --- | --- | --- |
| EF-01 | High | Auth redirect | Open redirect after login via `next=/\evil.example` (backslash bypasses `safeRedirectPath`) | S |
| EF-02 | Medium | Responsive | Signed-out header overflows a 320px viewport by 58px; menu toggle is off-screen | S |
| EF-03 | Medium | Responsive | Footer email forces 52px horizontal page overflow at 768px on every chrome page | S |
| EF-04 | Medium | Layout robustness | Unbreakable provider response/message/slug stretches the offers page to 7241px at a 375px viewport | S |
| EF-05 | Low | Layout robustness | A long unbroken property title expands the card to ~4975px and clips the price/facts | S |
| EF-06 | Low | Accessibility | `text-subtle` fails WCAG AA in both themes (2.53-3.23:1 light, 3.84-4.39:1 dark) | S |
| EF-07 | Low | Error UX | Property-detail error state has no heading, back link or retry; deep-link 404 strands the user | S |
| EF-08 | Low | Error UX | List error messages get a double period and expose raw backend text; no retry action | XS |

No XSS, no auth bypass, no proxy escape, no refresh loop and no hydration errors were found.
Details and the "held up" list follow.

## Findings

### EF-01 - Open redirect after login through `next=/\evil.example` (High)

- Route: `/login?next=...` (also `/register?next=...`), `frontend/app/libs/utils.ts:9`.
- Reproduction:
  1. Open `/login?next=%2F%5Cevil.example` (decoded: `/\evil.example`).
  2. Sign in as the seeded seeker.
  3. Expected: stay on `127.0.0.1:3100/properties`.
  4. Actual: the browser navigates to `http://evil.example` (`page.waitForURL` failed with
     `net::ERR_NAME_NOT_RESOLVED`). `//evil.example`, `https://evil.example` and
     `javascript:alert(1)` were correctly rejected.
- Cause: `safeRedirectPath` only rejects values that start with `//`. Browsers normalise
  `\` to `/` for http(s), so `/\evil.example` becomes protocol-relative `//evil.example`.
- Fix: reject any value containing `\`, or validate with
  `new URL(value, window.location.origin).origin === window.location.origin`.

### EF-02 - Header overflows at 320px and hides the mobile menu toggle (Medium)

- Route: every page with chrome, signed out (measured on `/properties/<slug>`).
- Reproduction: 320px viewport, signed out, open any page.
- Actual (DOM geometry): auth cluster `right=378 width=258`,
  menu button `right=378 width=44`, Sign in link `right=322`; viewport is 320.
  The menu toggle sits 58px outside the viewport (horizontal scrolling is needed
  to reach it). The signed-in header is narrower but still 2px over at 320px.
- Expected: header fits; the toggle is reachable without scrolling.
- Fix: hide "Create account" below `sm`, or shrink gaps/labels in the auth cluster.

### EF-03 - Footer email causes horizontal overflow at 768px (Medium)

- Route: all chrome pages (`/`, `/properties`, `/account`, `/saved`, ...),
  not `/login` or `/register` (bare routes).
- Reproduction: 768px viewport, open any chrome page.
- Actual: `document.documentElement.scrollWidth = 820` vs `clientWidth = 768` on
  11 of 12 swept routes. The offender is the footer contact link
  `support@nyumba.co.ke` (`right=820`, width 149). The footer uses
  `md:grid-cols-6`, so at 768px the contact column is ~122px wide, narrower
  than the unbreakable email. The header auth cluster is also 2px over (`right=770`).
- Expected: no horizontal page scroll at any supported width.
- Fix: `break-all`/`min-w-0` on the email, or a wider/shorter grid at `md`.

### EF-04 - Unbreakable provider content stretches the offers page (Medium)

- Route: `/offers` (signed in), also relevant to any `whitespace-pre-wrap` text.
- Reproduction: mock `/api/v1/account/offers/` with a 600-char unbroken
  `provider_response` (the same applies to `message` and `property_slug`),
  viewport 375px.
- Actual: `scrollWidth = 7241` vs `clientWidth = 375`. The response block has
  `whitespace-pre-wrap` but no `break-words`/`min-w-0`, so one long token
  (URL, base64, pasted blob) stretches the whole document.
- Expected: text wraps inside the sheet.
- Fix: `break-words` (`overflow-wrap: anywhere`) and `min-w-0` on the offer article.

### EF-05 - Long property title expands the card and clips its price (Low)

- Route: `/properties` (and saved cards), `PropertyCard.tsx`.
- Reproduction: mock a listing whose title is `UNBROKEN` + 400 `T`s, 375px viewport.
- Actual: title rect `right=4932`, card `right=359`; card `scrollWidth=4975`
  vs `clientWidth=341`. Because the card is `overflow-hidden`, the price and the
  fact grid are pushed outside the visible card. Title `h3` has no `min-w-0`.
- Fix: `min-w-0` on the title plus `break-words`/`line-clamp-2`.

### EF-06 - `text-subtle` fails WCAG AA in both themes (Low)

- Route: site-wide token `--subtle-foreground` (annotations, card fact labels, footer headings).
- Measured contrast (computed style, 11px text):
  - light: 3.23:1 on `#ffffff`, 2.72:1 on background `#eaece9`, 2.53:1 on `#e0e5e1`
  - dark: 4.39:1 on surface `#1b201e`, 3.84:1 on `#252b28`
  - AA requires 4.5:1 for normal-size text.
- Fix: darken the light token (e.g. `#6b7771`) and lighten the dark token (e.g. `#98a29d`).

### EF-07 - Property-detail error state strands the user (Low)

- Route: `/properties/definitely-not-a-real-slug`, or any network failure on detail.
- Actual: only an `Alert` ("Not found." / "Property could not be loaded.").
  The page has no `h1`, and `main` has 0 links and 0 buttons - the
  "Back to properties" control only exists in the success branch, and it uses
  `router.back()` anyway (a no-op on a direct deep link).
- Expected: a 404-style state with a link back to `/properties` and a retry.

### EF-08 - Error copy and recovery on list pages (Low)

- Route: `/properties` with `page=999999`, `page=abc`, `min_price=abc`, `max_price=1e309`,
  or an aborted/500 API.
- Actual alerts:
  - `Invalid page.. Try adjusting your search.`
  - `min_price: Enter a number.. Try adjusting your search.`
  - `max_price: Ensure this value is less than or equal to 1e+50.. Try adjusting your search.`
  - `Properties could not be loaded.. Try adjusting your search.`
- The doubled period comes from appending `. Try adjusting` to a message that already
  ends with a period; raw serializer text and scientific notation leak through; there is
  no retry button (0 buttons matching /retry|try again/).

## Held up

- **XSS sinks:** no `dangerouslySetInnerHTML`/`innerHTML` in `frontend/app`. Hostile
  titles, descriptions, provider responses, owner names/phones, feature names, image
  alts and query params (`<script>`, `<img onerror>`, `"><svg onload>`) rendered as text;
  no dialogs, no injected elements, no page errors.
- **Open redirect (other forms):** `//evil.example`, `https://evil.example`,
  `javascript:alert(1)` all land on `/properties`.
- **Query-param abuse:** XSS payloads, `page=-1|abc|999999`, `min_price=-1|abc`,
  `max_price=1e309`, `ordering=;DROP TABLE` -> readable error, results or empty state,
  never a blank page or crash.
- **Network abuse:** aborted API, 500, malformed JSON and a 5s delay on list/detail/
  saved/offers/provider pages produce an alert or skeleton, never a blank screen;
  submit is disabled while pending. (Detail error recovery is EF-07.)
- **Double submit:** pressing Enter while "Signing in…" is pending produced exactly
  one login request.
- **Session abuse:** deleting the access cookie triggers exactly one refresh and the
  page continues signed in; corrupt access+refresh cookies sign out cleanly
  (1 `/me`, 1 refresh); 401 on every call -> 2 refresh attempts, no spin; refresh
  returning 200 while `/me` stays 401 -> 2 `/me` calls in 5s, no loop.
- **Proxy abuse:** `curl --path-as-is` for `/django/../../etc/passwd`,
  `/django/%2e%2e/%2e%2e/etc/passwd`, `/django/..%2f..%2fetc/passwd` -> Next 404,
  no file leak. `/django//evil.com` -> 308 `/django/evil.com`;
  `/django/https://evil.com` -> 308 `/django/https:/evil.com` (stays same-origin).
  Same-origin Django `APPEND_SLASH` redirect is followed (`/django/api/v1/listings` -> 200).
  HEAD -> 401 headers only; OPTIONS -> 200 with `Allow`. A 100KB header is rejected with a
  connection reset (Node's header limit) and the server keeps serving; off-origin redirect
  refusal is covered by the existing `backendProxy` unit tests.
- **Uploads:** no file inputs exist in the UI (nothing to attack).
- **Phone validation:** provider application rejects `abc`, `+`, and a 20-digit number
  with `phone_number: The phone number entered is not valid.`
- **Keyboard:** sensible tab order (skip link -> logo -> nav -> auth), mobile menu
  Escape closes and returns focus, invalid register submit focuses `first_name`,
  failed login focuses the error container.
- **Dark mode:** tokens flip (`color-scheme: dark`, body `rgb(20,24,23)`), no hardcoded
  palette colours in the app; every sampled text/background pair passed AA except
  `text-subtle` (EF-06).
- **Console hygiene:** a 13-route sweep in light and dark produced zero console errors,
  zero unhandled page errors and zero React hydration warnings (only expected
  network-failure logs are filtered).

## Notes

- `__next-route-announcer__` is a `role="alert"` element with empty text that exists on every
  page; tests that sample the first alert too early see it instead of the real error. Not a
  product bug, but worth knowing when writing future assertions.
- Evidence artifacts (Playwright screenshots of the two failing probes) were left in
  `frontend/test-results/` by the runner; the repo ignores that directory.
