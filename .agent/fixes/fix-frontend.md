# Fix log: Next.js frontend (F-01..F-60 minus F-58, FD-01..FD-34, A-19, A-20)

**Date:** 2026-12-12
**Scope:** `frontend/app/**`, `frontend/package.json`, `frontend/package-lock.json`,
`frontend/next.config.mjs`, `frontend/tailwind.config.ts`, `frontend/tsconfig.json`,
`frontend/.eslintrc.json` (unchanged), new `frontend/vitest.config.ts` + `frontend/app/libs/api.test.ts`.
**Not touched:** `frontend/README.md`, `frontend/.env.example`, `frontend/.gitignore`,
`frontend/Dockerfile`, all backend files.
**No browser/Playwright is available**, so every visual claim below is code-level only, not visually verified.

## Verification

| Check | Command | Result |
| --- | --- | --- |
| Types | `npx tsc --noEmit` | ✅ exit 0 |
| Lint (with env) | `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run lint` | ✅ no warnings/errors |
| Lint (no env) | `npm run lint` | ✅ passes now (F-04) |
| Build (with env) | `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run build` | ✅ 16 routes |
| Build (no env) | `npm run build` | ✅ fails fast with the production URL error (F-04 acceptance) |
| Unit tests | `npm test` (Vitest) | ✅ 18/18 |
| Dev CSP | `next dev` + `curl -I` | ✅ contains `'unsafe-eval'`, `ws:`, API origin in `img-src`/`connect-src` |
| CSRF proxy round-trip | Django + Next dev + `curl` | ✅ token 200, login 403 without token, login 200 with token (evidence in Round 2) |
| Refresh through proxy | Django + Next dev + cookie jar | ✅ 200 through `/user/api/v1/auth/refresh/`, 401 through `/django/...` (evidence in Round 3) |

## What changed, by slice

### 1. API client + auth (`app/libs/api.ts`, `app/Pages/API/authCheck.tsx`)

- **F-01** The browser now always calls same-origin `/django/...`, served by a route
  handler proxy (`app/django/[...path]/route.ts`) that forwards method, body,
  headers and `Set-Cookie` to `NEXT_PUBLIC_API_BASE_URL` (default
  `http://127.0.0.1:8000`) **without normalizing the path**, so Django's
  trailing-slash endpoints (`/user/get_csrf_token/`, `/user/api/v1/auth/*/`, ...)
  are reached intact. `skipTrailingSlashRedirect: true` stops Next from 308-ing
  the trailing slash away first. CSRF and auth cookies are therefore
  first-party and `SameSite=Lax` keeps working across hosts/subdomains. The
  CSRF token is fetched from `GET /user/get_csrf_token/` (the backend returns
  `{"csrfToken": ...}`), cached in memory, sent as `X-CSRFToken`, and cleared
  after login/logout/refresh and on any 403.
- **F-03** `apiFetch` now retries once on 401: a single-flight
  `POST /user/api/v1/auth/refresh/` (concurrent 401s share one refresh), then the
  original request is replayed. Auth endpoints are excluded to avoid loops.
- **F-09** Error message falls back to flattened DRF errors:
  `non_field_errors[0]` first, otherwise `field: message`.
- **F-24 / A-20** `authenticated` is honoured: `credentials: "include"` vs
  `"omit"` (default include).
- **F-25** `Content-Type: application/json` is only sent when there is a body.
- **F-26** A 2xx response with an unparseable body now throws `ApiError`
  instead of returning `undefined as T`.
- **F-30 (partial)** The provider no longer performs its own `/me` → refresh →
  CSRF dance; `apiFetch` owns the refresh. An anonymous page load is 3 requests
  (`/me` 401 → CSRF token fetch → refresh POST 401), because the refresh POST
  needs the CSRF header; the token response is cached in memory afterwards. A
  sessionStorage "anonymous" cache was not added.
- **F-31** Only 401/403 clear the user; network/5xx errors keep the last known
  user and set a retry message.
- `withAuth` removed (F-39); `refreshAuth()` now returns `Promise<boolean>`.

### 2. Build config (`next.config.mjs`, `tsconfig.json`, `package.json`)

- **F-02** CSP is built per environment: dev adds `'unsafe-eval'` and `ws:`/`wss:`;
  production stays strict.
- **F-04** The missing-URL/HTTPS assertions moved out of module scope into
  `rewrites()`/`headers()`, which `next lint` never calls. `npm run lint` now
  works with no env var; `npm run build` still fails fast without it.
- **F-06** The API origin is added to `img-src` and `connect-src` (media images
  are absolute URLs on the API host).
- **F-33** Added `Strict-Transport-Security: max-age=31536000; includeSubDomains`.
- **F-42** Removed the duplicate `next.config.mjs` from `tsconfig.json`.
- **F-56 / A-19 / F-36 / F-60** `eslint-config-next` pinned to `^14.2.23`;
  removed `next-auth`, `heroicon`, `heroicons`, `lib-utils-ts` and
  `@heroicons/react` (all verified unimported); declared `clsx` directly.
  Lockfile regenerated with `npm install --package-lock-only` + `npm install`.
- **F-59 (partial)** Added `images.remotePatterns` for the API media host.
  The `unoptimized` flags are deliberately kept: production media may live on
  S3, and removing them without a verified host list would break images.
- **F-32 (deferred)** CSP still uses `'unsafe-inline'` for scripts. A nonce
  policy needs middleware; the tradeoff is documented in a comment in
  `next.config.mjs`.

### 3. Design tokens / fonts (`globals.css`, `tailwind.config.ts`, `layout.tsx`)

- **F-13 / FD-23 / FD-01** Defined `--muted`, `--muted-foreground`,
  `--destructive`, `--destructive-foreground`, `--input`, `--ring` in `:root`
  and mapped them in Tailwind. `ring-ring` now resolves to emerald-600 instead
  of the faint default blue.
- **F-54** Removed the inverted dark-mode block; all variables live in `:root`
  and `body` uses `--foreground` (the undefined `--text` is gone).
- **F-07 / FD-09** Deleted the invalid Google Fonts `@import`; Geist is now
  actually applied (`font-sans` + `fontFamily.sans` mapping). Figtree is no
  longer referenced.
- **FD-03** Global `prefers-reduced-motion` block plus `motion-reduce` on the
  pulse/spin/scale usages I touched.
- **FD-04** `future.hoverOnlyWhenSupported: true` guards every `hover:` utility
  behind `(hover: hover) and (pointer: fine)`.
- **F-51 / F-55 / FD-29** Home page now starts with an `h1`; nav has
  `aria-label="Primary"`; a skip link targets the SiteChrome content wrapper;
  metadata gained robots/Open Graph and a viewport export with theme color.

### 4. Header / mobile nav (`Components/Layouts/Header.tsx`)

- **F-14 / FD-02** Added a 44px menu button with `aria-expanded`/`aria-controls`
  (the latter only while the panel exists), a disclosure panel with the same
  links, close on route change, and Escape closes the panel and returns focus
  to the toggle.
- **FD-13** The auth area reserves a fixed-width skeleton while loading.
- **F-44** Removed `passHref` and the non-existent avatar image.
- **F-49** Logo link has `aria-label="Nyumba home"`.
- **FD-08** Header links/buttons get `min-h-11` targets.
- `suppressHydrationWarning` removed (F-46).

### 5. Home / footer / contact

- **F-15** Hero is `flex-col md:flex-row`; service cards are full-width with a
  300px max instead of a fixed 300px; footer topper is in normal flow instead of
  the `40vh` padding hack.
- **F-16** "Start exploring"/"List property" are `Link`s; the three service
  actions now route to properties (sale/rent) and provider listings.
- **F-17** Footer rebuilt: placeholder `href="#"` columns replaced with real
  routes, newsletter form replaced by a labelled mailto CTA, brand/copy
  corrected, dead social links removed (no real accounts exist in the repo).
  **Not visually verified.**
- **F-18** Contact form now opens a prefilled `mailto:` instead of a fake delay
  and `alert`; inline hint replaces the alert.
- **F-53 / FD-17** Footer CSS typo fixed, topper contrast raised to `#5d5dc4`,
  contact info changed from US to Kenyan placeholders.
- **F-46** Home and contact pages are server components; the contact form,
  which owns the hooks, got its own `"use client"`.
- **FD-31 (partial)** Home hero, footer, property contact and contact page now
  consistently say Nyumba / Nairobi / `@nyumba.co.ke`.

### 6. Shared UI (`Button`, `Input`, `Card`, `Homeservice`, `PropertyCard`)

- **FD-01** Focus rings resolve to a real, ≥3:1 token.
- **FD-05** `.card` hover: `scale(1.02)`, 150ms strong ease-out, hover-media
  guarded, disabled under reduced motion.
- **FD-06 / FD-07** Property card and buttons get 150ms press feedback
  (`active:scale-[0.99/0.98]`, disabled for reduced motion).
- **F-52 / FD-25** Renamed the home-service `.card` class to `.service-card`, so
  it no longer shadows daisyUI's `.card`. daisyUI itself is kept because
  `PropertyCard`/`PropertyDetails` use its `primary` colour utilities.
- **FD-26** `text-red` → `text-red-600`.
- **F-52 / F-37** `PropertCard.tsx` renamed to `PropertyCard.tsx` and now
  renders a `Link` (real link semantics, and saved cards no longer do a full
  page reload → FD-19).

### 7. Marketplace pages

- **properties/page.tsx**: **F-20** abort-guarded `then`/`finally`; **FD-33**
  submit disabled while loading; **FD-18** scroll results into view on page
  change; **FD-28** result count is `aria-live`, skeleton is `aria-busy`.
- **saved/page.tsx**: **F-10** all pages fetched; **F-27** loading state,
  AbortController, error XOR empty state; FD-19 via the card link.
- **offers/page.tsx**: **F-10** all pages; **F-19** polls `GET /payment/intents/`
  every 5s while an intent is open (there is no detail route) and matches by id;
  **F-28** one idempotency key per offer kept in a ref; **FD-11** loading
  skeleton; **FD-15** withdraw button pending state.
- **provider/listings/page.tsx**: **F-10** all pages; **FD-12 (partial)**
  `loading` state, counts show "Loading…", empty boxes hidden while loading,
  accept/decline disabled while pending; **FD-16** the inquiry status select no
  longer PATCHes on change (local draft, saved by the explicit button);
  **F-50** aria-labels on the placeholder-only listing inputs/selects.
- **properties/[slug]/page.tsx**: **FD-15** favourite toggle pending state.
- **F-40/F-41**: deleted the redirect-only `/Pages/login`, `/Pages/login/register`,
  `/Pages/propertypage` and `/Pages/Search`; cleaned the commented imports.
  `/Pages/invoices` is kept (see deviations).

### 8. Auth pages (`login`, `register`)

- **F-29** Honour a validated `next` param (`safeRedirectPath` in `libs/utils.ts`),
  default `/properties`; login no longer redirects when `refreshAuth()` fails.
- **FD-14** Error banner has an id, `tabIndex={-1}`, receives focus, and the
  fields get `aria-invalid`/`aria-describedby`.
- **FD-21** Confirm-password mismatch is checked on blur and rendered under the
  field with `aria-describedby`.
- Both pages now use a `Suspense` boundary around `useSearchParams` and are
  formatted multi-line (F-45 partial).

### 9. Profile, invoices, contact, chrome

- **F-11** Profile uses `useAuth`: sign-in card when signed out, no raw 401.
- **F-23** "New Request", "View" and "Update Emergency Contact" are disabled with
  a "Coming soon" title instead of being dead.
- **F-48 / FD-30**: display `<label>`s changed to `<p>`; all six preference
  checkboxes have ids and associated labels; tab buttons get `aria-pressed`.
- **F-05** Invoices call `/order/order` and the ignored search box/param is gone;
  the dead `?? orders.length` fallback is removed.
- **F-08** `Search` debounces the value (300ms) with a mount guard; **F-47** the
  component now owns its `Suspense` boundary; heroicons replaced by lucide
  (FD-24). It currently has no consumer after F-05 removed it from invoices; it
  is kept as a generic component.
- **F-12** Added `SiteChrome` (Header/Footer for every route except login and
  register) rather than route groups - no file moves, same user-visible result.
  Home/profile no longer render their own Header/Footer; profile got `pt-24`,
  the contact page `pt-16`, invoices `pt-24`.
- **F-34** Added `app/error.tsx`, `app/global-error.tsx`, `app/not-found.tsx`,
  `app/loading.tsx`.

### 10. Deletions (F-37, F-38, F-39, F-40, F-43)

Verified unimported and deleted: `ui/PropertyCard.tsx`, `ui/Cardproperties.tsx`,
`ui/select.tsx`, `ui/alert.tsx`, `ui/label.tsx`, `ui/checkbox.tsx`,
`ui/Buttonsearch.tsx`, `ui/Input-search.tsx`, `ui/button.css`, `Pagination.tsx`,
`property/PropertyList.tsx`, `property/filters.tsx`,
`Pages/Search/Property-search.tsx`, `data/properties.ts`, `type/property.ts`,
`fonts/Lusitana-Regular.ttf`, `Public/Image/apartment.svg`,
`public/{file,globe,next,vercel,window}.svg`, the three 0-byte files,
`Images.d.ts`; empty `app/action/` and `e2e/` removed; unused types removed from
`type/api.ts`.

## Deliberately left alone / deferred

| ID | Why |
| --- | --- |
| F-21 | The `frontend/Dockerfile` is out of my file scope (owned by the containers workstream), so the `localhost:8000` default is not mine to change. |
| F-30 (rest) | A real "no session" cache needs a cookie hint or sessionStorage protocol; only the redundant refresh was removed. |
| F-32 | Nonce CSP needs Next middleware; documented tradeoff instead. |
| F-35 | Notifications UI is a feature, not a fix; no screen design exists to implement against. |
| F-45 | Mass Prettier run over 8+ files is a broad formatting diff; files I rewrote are formatted, the rest still have long JSX lines (notably `provider/listings` and `properties/[slug]`). |
| F-57 (rest) | Added Vitest + 9 API-client/auth-refresh unit tests; no component tests or Playwright e2e (no browser available). |
| F-59 (rest) | `unoptimized` kept until the production media host(s) are known. |
| FD-10 (rest) | Tokens are defined and used by the primitives, but the page-level emerald/indigo/lavender colour sweep is a design change I cannot verify visually. |
| FD-12 (rest) | Provider gets loading flags/aria and hidden empty states, not a full per-section skeleton. |
| FD-15 (rest) | Pending states added; optimistic favourite updates + rollback not implemented. |
| FD-20 | Unifying five success-feedback patterns is a product/design decision; deferred. |
| FD-22 | Skeleton dimensions were not redesigned to match every loaded layout. |
| FD-28 (rest) | Only the properties result count is announced. |
| FD-31 (rest) | A few screens still carry old identity strings. |
| FD-34 | Native selects still differ from the custom fields; a shared `Field`/`Select` is a design-system task. |

## Deviations from the review's suggested fix

- **F-12** implemented with a client `SiteChrome` wrapper instead of route
  groups `(site)/layout.tsx`. It avoids moving 14 route folders and breaking
  relative imports, and produces the same chrome. Login/register stay bare.
- **F-01** uses a route-handler proxy (`app/django/[...path]/route.ts`), so
  browser calls are same-origin (`/django/...`) and paths keep their trailing
  slashes. `NEXT_PUBLIC_API_BASE_URL` remains the backend origin used by the
  proxy and by server-side code.
- **F-05** removed the invoices search box (backend has no search filter), so
  `search.tsx` is now unused but fixed and kept.
- **F-40** kept `/Pages/invoices` because F-05 explicitly treats it as a live
  page; kept `/Pages/contact` and `/Pages/profile` until migrated.
- **FD-25** daisyUI kept (its `primary` utilities are used by the property
  cards); only the `.card` collision was removed.

## Recurring rules this project keeps breaking

1. **Never remove a focus outline without a defined, ≥3:1 replacement.** The
   `ring-ring` token did not exist, so every keyboard focus ring fell back to a
   faint default blue.
2. **Every async effect must guard state updates after abort.** `.finally(setLoading)`
   on an aborted request hides the next request's skeleton.
3. **List endpoints are paginated; never read only `.results`.** Use
   `fetchAllPages` from `libs/api.ts`.
4. **`"use client"` belongs on the leaf that owns hooks, not on every page.**
   Moving it to the leaf lets layouts stay server components (and the contact
   page build broke when it was removed from the wrong place).
5. **Placeholder is not a label.** Inputs need a `<label>`/`aria-label`.
6. **Render one state at a time**: error → loading → empty → data, never error
   and empty together.
7. **Hover styles must be guarded for touch** and transforms disabled under
   `prefers-reduced-motion`.
8. **All HTTP goes through `libs/api.ts`** with same-origin CSRF; do not read
   `document.cookie` for a cookie set by another host.

## Round 2 (reviewer FAIL on F-01)

**Cause:** the `/django/:path*` rewrite dropped the trailing slash before proxying
(`/django/user/get_csrf_token/` → 308 → `/django/user/get_csrf_token` → Django 301
to `/user/get_csrf_token/` → browser resolved that against the Next origin → 404),
so no CSRF cookie/token was ever obtained.

**Change:** replaced the rewrite with a route handler proxy at
`frontend/app/django/[...path]/route.ts` that forwards the path exactly as
received (plus query string), follows Django redirects server-side, rewrites the
`Origin`/`Referer` headers to the backend origin for Django's CSRF origin check,
and passes `Set-Cookie` back to the browser. `skipTrailingSlashRedirect: true` in
`next.config.mjs` prevents Next from 308-ing the slash away first; app pages with
and without a trailing slash still return 200 (checked `/properties`,
`/properties/`, `/Pages/contact`, `/Pages/contact/`).
Also fixed: mobile-nav Escape now returns focus to the toggle and `aria-controls`
is only set while the panel exists; the anonymous request count above was
corrected to 3. Added two Vitest cases for URL construction (direct origin keeps
the trailing slash; browser mode prefixes `/django` without normalizing it).

**Evidence** (Django on 127.0.0.1:8000 with a temp SQLite DB, `next dev` on
localhost:3458 because port 3000 was occupied by another application in this
environment):

```
$ curl -sL -c /tmp/pcookies.txt http://localhost:3458/django/user/get_csrf_token/
final status: 200
final url: http://localhost:3458/django/user/get_csrf_token/
{"csrfToken": "FpxRXyKXaJiGrcHmsi91vEWxtr80iiwy4gwDc2G5dSDdwvDufOSeoHzndbGspxAi"}
# cookie jar: localhost  csrftoken  z19WpE6idjvHft6iXGTn3dN0UUIChpeU

$ curl ... POST /django/user/api/v1/auth/login/   # no X-CSRFToken
status: 403
{"detail":"CSRF validation failed."}

$ curl ... POST /django/user/api/v1/auth/login/   # X-CSRFToken from the JSON body above
status: 200
{"message":"login successful","user":{"id":"efc3bfde-...","username":"csrf-tester",...}}
# auth cookies set: realestate_access, realestate_refresh
```

**Not verified:** the proxy was exercised with `curl`, not a real browser; no
browser is available in this environment. Port 3000 was in use by another app,
so the run used port 3458 (same origin/rewrite logic).

## Round 3 (proxy review follow-ups R2-F1..R2-F5)

**R2-F1 (blocking) - refresh cookie path.** The backend scopes `realestate_refresh`
to `Path=/user/api/v1/auth/refresh/`, so it is never attached to
`/django/user/api/v1/auth/refresh/`. Added a dedicated route handler at
`frontend/app/user/api/v1/auth/refresh/route.ts` (same proxy helper) and the API
client now refreshes through `/user/api/v1/auth/refresh/` in the browser
(`resolveRefreshUrl()` in `libs/api.ts`); everything else still uses `/django`.
Logout stays on `/django/user/logout/`: the path-scoped refresh cookie is still
deleted because Django sends a matching `Set-Cookie` deletion, but the backend
cannot blacklist a refresh token it never receives - noted as a known limitation.

**R2-F2 (security) - redirect origin.** The proxy no longer uses
`redirect: "follow"`. It follows at most 2 hops manually and only when the
resolved `Location` stays on `NEXT_PUBLIC_API_BASE_URL`'s origin; any other
redirect is passed back to the browser as-is. Covered by a unit test with an
off-origin `Location`.

**R2-F3** - backend connection failures now return `502` with
`{"detail": "The backend is not reachable."}` instead of an empty 500.

**R2-F4** - headers named in the request's `Connection` header are stripped in
addition to the fixed hop-by-hop list (unit-tested with `Connection: X-Custom-Hop`).

**R2-F5** - `HEAD` is implemented on the `/django` handler and returns a
bodyless response.

The proxy logic moved to `frontend/app/libs/backendProxy.ts` so both route
handlers share it. New tests: `app/libs/backendProxy.test.ts` (5) plus two URL
tests in `app/libs/api.test.ts` (18 total).

**Evidence** (Django on 127.0.0.1:8000 with a temp SQLite DB, `next dev` on
localhost:3458 - port 3000 is occupied by another app in this environment):

```
# login via /django, then the access cookie is removed to simulate expiry
$ curl -b jar -X POST -H "X-CSRFToken: <token>" http://localhost:3458/django/user/api/v1/auth/refresh/
status: 401
{"detail":"Refresh token is required."}

$ curl -v -b jar -X POST -H "X-CSRFToken: <token>" http://localhost:3458/user/api/v1/auth/refresh/
> Cookie: realestate_refresh=eyJ...; csrftoken=yLJ...
status: 200
{"message":"Token refreshed."}
# response: set-cookie realestate_access=...; Path=/
#           set-cookie realestate_refresh=...; Path=/user/api/v1/auth/refresh/; SameSite=Lax
```

The cookie jar confirms the refresh cookie is stored with
`path=/user/api/v1/auth/refresh`.

**Not verified:** no real browser is available; the refresh proof is `curl`
with a cookie jar. Port 3000 was in use by another app, so the run used 3458.
