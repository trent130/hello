# Frontend review

- **Repository:** `/home/desterio/Documents/projects/hello`
- **Scope:** `frontend/` (Next.js 14 App Router, React 18, TypeScript, Tailwind + daisyUI, next-auth v5 beta leftover)
- **Reviewed as-is:** uncommitted work included (`git diff -- frontend/` inspected first). Nothing in the repository was modified, reverted or deleted.
- **Method:** full `frontend/app` tree walk, read of every page/component/config, `tsc`, `next lint`, production build, a `next dev` smoke run, and cross-checking every frontend API call against `main/urls.py`, `user/urls.py`, `listing/urls.py`, `order/urls.py`, `payment/urls.py` and the matching serializers/views.
- **Date:** 2026-12-12

---

## Summary

The frontend is a half-migrated Next.js App Router project. The **modern core works**: `app/properties`, `app/properties/[slug]`, `app/saved`, `app/offers`, `app/provider/listings`, `app/login`, `app/register` are wired to the Django API with a clean typed client (`app/libs/api.ts`), and their endpoint paths, query parameters and payload shapes match the backend. TypeScript is strict and passes with zero `any`; the production build succeeds.

Around that core sits a large legacy shell: a second app tree under `app/Pages` (including empty files and redirect-only routes), a contact form that fakes a network call with `setTimeout` + `alert`, a footer full of `href="#"` links, a home page whose CTAs are inert, and roughly a dozen components that nothing imports. Authentication is cookie-based (good) but the CSRF bridge is broken whenever the browser origin host differs from the API host, and there is no per-request token refresh, so sessions die five minutes after login. The new CSP in `next.config.mjs` is well-intentioned but blocks `next dev` (eval-based source maps) and the Google-hosted font.

**Verdict:** usable demo on the main property flows; not shippable as an authenticated product until the CSRF/token-refresh issues, dead UI and dev-server CSP regression are fixed.

### Commands run

| Command | Result |
| --- | --- |
| `npx tsc --noEmit` (from `frontend/`) | ✅ exit 0, no errors |
| `npm run lint` | ❌ exit 1: `Error: NEXT_PUBLIC_API_BASE_URL must be configured for production builds.` thrown from `next.config.mjs:4` (next lint runs with `NODE_ENV=production`) |
| `NEXT_PUBLIC_API_BASE_URL=https://api.example.invalid npm run lint` | ✅ `✔ No ESLint warnings or errors` |
| `NODE_ENV=development npx next lint` (no env var) | ✅ passes — confirms the crash is caused by the production-mode config guard |
| `NEXT_PUBLIC_API_BASE_URL=https://api.example.invalid npm run build` | ✅ exit 0, Next.js 14.2.33, 20 routes, no warnings |
| `next dev -p 3456` + `curl -I` | 200 OK, but the strict CSP header is served in dev; dev chunks contain `eval(` (`.next/static/chunks/app/page.js`) → browser blocks them |
| `npm ls clsx --depth=1` | only transitive via `class-variance-authority` |
| `npm ls heroicon heroicons lib-utils-ts` | installed, zero imports in `app/` |

### Cross-check: frontend API calls vs Django URLs

| Frontend call | Backend route | Verdict |
| --- | --- | --- |
| `POST /user/api/v1/auth/login/`, `/register/` | `user/urls.py:11-12` | ✅ |
| `GET /user/api/v1/auth/me/`, `POST /auth/refresh/` | `user/urls.py:13-14` | ✅ |
| `POST /user/logout/`, `GET /user/get_csrf_token/` | `user/urls.py:15,18` | ✅ |
| `GET/POST /api/v1/listings/`, `GET /api/v1/listings/<slug>/` | `listing/urls.py:9,11` | ✅ |
| `POST .../inquiries/`, `.../offers/`, `POST/DELETE .../favorite/` | `listing/urls.py:13-16` | ✅ |
| `GET /api/v1/favorites/`, `/api/v1/account/offers/`, `PATCH .../withdraw/` | `listing/urls.py:14,18-19` | ✅ |
| `/api/v1/provider/{listings,inquiries,offers}` | `listing/urls.py:10,20-23` | ✅ |
| `POST /payment/intents/` | `payment/urls.py:5` | ✅ |
| `GET /user/profile/tenant/` | `user/urls.py:20` | ✅ |
| `GET /order` (invoices table) | actual route is `/order/order` (`main/urls.py:13` + `order/urls.py:5`) | ❌ **404** |

---

## Findings index (severity order)

| ID | Sev | Area | Summary |
| --- | --- | --- | --- |
| F-01 | blocker | Bugs/Security | CSRF token is read from `document.cookie`, which is unreadable cross-host; all auth mutations fail |
| F-02 | high | Build | CSP lacks `'unsafe-eval'`; `npm run dev` never hydrates |
| F-03 | high | Bugs | 5-minute access token expires with no 401→refresh retry; session dies until reload |
| F-04 | high | Build | `npm run lint` crashes without `NEXT_PUBLIC_API_BASE_URL` |
| F-05 | high | Bugs | Invoices table calls `/order`, which does not exist (should be `/order/order`) |
| F-06 | medium | Security | CSP `img-src` does not allow the API/media origin used in development |
| F-07 | medium | Consistency | Figtree `@import` is invalid where placed and blocked by CSP; font never loads |
| F-08 | medium | Bugs | `useDebounce` is used with a callback; search is not debounced at all |
| F-09 | medium | Bugs | DRF field errors are collapsed to `response.statusText` |
| F-10 | medium | Bugs | Saved/offers/provider lists silently ignore pagination |
| F-11 | medium | Bugs | `/Pages/profile` has no auth gate; signed-out users see a raw 401 message |
| F-12 | medium | Consistency | Header/Footer only on 2 of 14 pages; other pages pad for a header they don't render |
| F-13 | medium | Consistency | Tailwind theme lacks `muted`, `destructive`, `input`, `ring` tokens used across UI components |
| F-14 | medium | Accessibility | Header navigation is `hidden md:flex` with no mobile menu |
| F-15 | medium | Accessibility | Home hero, service cards and footer do not reflow on mobile |
| F-16 | medium | Missing | Home CTAs and Homeservice actions are inert (`console.info` only) |
| F-17 | medium | Missing | Footer has 20 `href="#"` links and a newsletter form that reloads the page |
| F-18 | medium | Missing | Contact form fakes submission (`setTimeout` + `alert`), no API call |
| F-19 | medium | Missing | M-Pesa payment status is shown once and never refreshed |
| F-20 | medium | Bugs | Properties page: aborted request's `finally` clears loading for the next request |
| F-21 | medium | Build | Dockerfile bakes `http://localhost:8000` as the production API URL by default |
| F-22 | medium | Consistency | Account hub links into the legacy `/Pages` tree |
| F-23 | medium | Missing | Profile page has three dead action buttons |
| F-24 | low | TS/React | `authenticated` option is accepted and discarded |
| F-25 | low | TS/React | `Content-Type: application/json` sent on bodyless GETs → needless CORS preflights |
| F-26 | low | TS/React | `parseJson` swallows malformed bodies; callers receive `undefined` typed as `T` |
| F-27 | low | Bugs | Saved/offers pages show error and empty state together; no abort/loading state |
| F-28 | low | Bugs | Payment idempotency key is regenerated on every attempt |
| F-29 | low | Bugs | Login/register always redirect to `/properties`, discarding the intended destination |
| F-30 | low | Bugs | Auth probe runs `/me` + refresh + CSRF for every anonymous page load |
| F-31 | low | Bugs | Network errors are treated as "signed out" |
| F-32 | low | Security | CSP uses `'unsafe-inline'` for scripts, no nonce/hash |
| F-33 | low | Security | No `Strict-Transport-Security` header |
| F-34 | low | Missing | No `error.tsx`, `not-found.tsx` or `loading.tsx` boundaries |
| F-35 | low | Missing | Notification API endpoints have no UI |
| F-36 | low | Overreach | Four unused npm dependencies (incl. `next-auth` after the auth files were deleted) |
| F-37 | low | Overreach | Dead components/assets: 10+ components, mock data, fonts, SVGs |
| F-38 | low | Overreach | Three empty source files plus empty `app/action` and `e2e` dirs |
| F-39 | low | Overreach | Unused types in `app/type/api.ts`; unused `withAuth` HOC |
| F-40 | low | Overreach | Redirect-only legacy routes and an orphan `/Pages/invoices` route |
| F-41 | low | Overreach | Invoices page keeps commented-out imports of non-existent modules |
| F-42 | low | TS/React | `tsconfig.json` includes `next.config.mjs` twice |
| F-43 | low | TS/React | `Images.d.ts` overrides Next's static-image types with `string` |
| F-44 | low | TS/React | `passHref` (Pages Router prop) used on App Router `Link`; avatar points at a non-existent image |
| F-45 | low | TS/React | Pages written as a single 3,000-character JSX line |
| F-46 | low | TS/React | Unnecessary `"use client"` on home/contact pages; stray `suppressHydrationWarning` |
| F-47 | low | TS/React | `Search` uses `useSearchParams` outside its own Suspense boundary |
| F-48 | low | Accessibility | Profile page labels are not associated with controls; checkboxes lack ids |
| F-49 | low | Accessibility | Icon-only controls have no accessible name (back arrow, social links, logo link) |
| F-50 | low | Accessibility | Provider listing form and footer newsletter input are placeholder-only |
| F-51 | low | Accessibility | Home page has no `h1` (first heading is `h2`); no skip link/nav landmarks |
| F-52 | low | Consistency | `.card` global CSS overrides daisyUI's `.card` |
| F-53 | low | Consistency | `footer.css` has an invalid value and a `40vh` padding hack; contact info is US placeholder data |
| F-54 | low | Consistency | `globals.css` dark-mode block is inverted and leaves `--text` undefined in light mode |
| F-55 | info | Consistency | Metadata is minimal (no viewport/theme-color/robots/manifest) |
| F-56 | low | Build | `eslint-config-next` 15 paired with Next 14 |
| F-57 | info | Build | No frontend tests or test runner; `frontend/e2e` is empty |
| F-58 | low | Build | Frontend README is untouched create-next-app boilerplate |
| F-59 | low | Build | No `images.remotePatterns`; every remote image relies on `unoptimized` |
| F-60 | low | Build | `@heroicons/react` is a runtime import but a devDependency; `clsx` is imported but undeclared |

---

## Bugs

### F-01 · blocker · CSRF token is unreadable cross-host, so login/register/refresh/logout fail

**File:** `frontend/app/libs/api.ts:72-81, 104-114`

**What is wrong:** `ensureCsrfCookie()` fetches `/user/get_csrf_token/` (which makes Django set a `csrftoken` cookie) and then `getCookie("csrftoken")` reads `document.cookie` to fill the `X-CSRFToken` header. `document.cookie` only exposes cookies for the **current document host**. The API is on a different host/port (`NEXT_PUBLIC_API_BASE_URL`, default `http://127.0.0.1:8000`), so the JS running on `http://localhost:3000` can never see it. Every non-GET request then goes out without `X-CSRFToken`.

**Evidence:** `user/views.py:74,89,190,231` explicitly call `enforce_csrf(request)` for register, login, logout and refresh; Django rejects POST without the header (`CSRF validation failed` → 403). The repo default in `frontend/.env.example:2` is `http://127.0.0.1:8000`, while `next dev` serves `http://localhost:3000` — different cookie hosts. Even in production, a cookie set by `api.example.com` is invisible to JS on `app.example.com`. Additionally `SameSite=Lax` auth cookies are not sent at all if the two deployments are on different sites.

**Fix:** Pick one of:
1. **Preferred:** proxy the API through Next (`rewrites` in `next.config.mjs`, e.g. `/django/:path*` → `${API_BASE_URL}/:path*`) and set `NEXT_PUBLIC_API_BASE_URL=""`; everything becomes same-origin, CSRF cookie becomes readable, SameSite is a non-issue.
2. Use the token returned in the JSON body of `/user/get_csrf_token/` (`{"csrfToken": ...}`) instead of `document.cookie` for the header, and share the CSRF cookie via `CSRF_COOKIE_DOMAIN=.example.com`; for genuinely cross-site deployments set `AUTH_COOKIE_SAMESITE=None` + `AUTH_COOKIE_SECURE=True`.
3. Drop `enforce_csrf` on JSON auth endpoints only if they are protected by Origin checks (not recommended as-is).

Also cache the token in memory rather than re-reading `document.cookie` for every mutation.

**Acceptance criteria:** From the frontend origin, login → 200 and cookies set; logout/favorite/offer/payment POSTs succeed; after 5 minutes the refresh call succeeds; works with the documented default dev config and with frontend/API on different subdomains.

---

### F-03 · high · Five-minute access token expires with no automatic refresh

**File:** `frontend/app/Pages/API/authCheck.tsx:34-67`, `frontend/app/libs/api.ts:97-139`

**What is wrong:** The access cookie lives 5 minutes (`main/settings.py:140`), but `performCheck()` runs once per app load (guarded by `isMounted`) and `apiFetch` never refreshes on 401. After five idle minutes, every authenticated request fails with 401 and the UI just shows "Request failed"/`Bad Request`; the user must reload.

**Evidence:** `authCheck.tsx:62-67` (`isMounted` guard), `api.ts:127-131` (401 → `ApiError`, no retry).

**Fix:** In `apiFetch`, on 401 (except for auth endpoints), perform a single-flight `POST /user/api/v1/auth/refresh/`, retry the original request once, and redirect to `/login` if refresh fails. Alternatively schedule a refresh at ~80% of token lifetime and on `visibilitychange`.

**Acceptance criteria:** Idle for 6+ minutes, then click "Save property" → request succeeds without a reload; concurrent 401s trigger exactly one refresh; no infinite retry loop.

---

### F-05 · high · Invoices table calls a nonexistent endpoint

**File:** `frontend/app/Pages/invoices/table.tsx:27-33`

**What is wrong:** `apiClient.get('/order', ...)` resolves to `http://<api>/order`, but Django mounts the order app under `order/` and the view is `path('order', ...)` → the real URL is `/order/order`. The page always shows "Failed to fetch invoices" (404). The `search` parameter sent at line 24 is also ignored by `OrderView` (`order/views.py:80-85` has no filter backend).

**Fix:** Call `/order/order` (or add a clean `/api/v1/orders/` route), and either implement search on the backend or remove the search box for this page. Remove the dead `formattedTotal ?? orders.length` fallback at line 80 (it can never be null).

**Acceptance criteria:** Signed-in user sees their orders; search either filters or is removed; no 404 in the network tab.

---

### F-08 · medium · Search is not debounced

**File:** `frontend/app/Components/ui/search.tsx:14-22`

**What is wrong:** `useDebounce` from `@uidotdev/usehooks` debounces a **value**, not a callback (`node_modules/@uidotdev/usehooks/index.js:239`: `useDebounce(value, delay)` returns the debounced value). Passing an inline function means the hook returns a function immediately and every keystroke calls `router.replace(...)`.

**Fix:** Use `useDebounceCallback`, or keep `const term = useState()` and `const debounced = useDebounce(term, 300)` with a `useEffect` that updates the URL once.

**Acceptance criteria:** Typing "nairobi" quickly produces one navigation, not seven.

---

### F-09 · medium · Backend validation messages are hidden

**File:** `frontend/app/libs/api.ts:127-131`

**What is wrong:** The error message is `errorPayload?.detail ?? response.statusText`. DRF returns field errors like `{"non_field_errors": ["Invalid email or password"]}` or `{"email": ["Enter a valid email address."]}`; `detail` is absent, so the UI shows the generic "Bad Request" instead of the actual problem. Login/register/offer/inquiry forms all lose their useful messages.

**Fix:** When `detail` is missing, flatten the payload: prefer `non_field_errors[0]`, else the first field's first message, e.g. `Object.entries(data).flatMap(([k,v]) => Array.isArray(v) ? v.map(m => k === 'non_field_errors' ? m : `${k}: ${m}`) : [])[0]`.

**Acceptance criteria:** Wrong password shows "Invalid email or password"; registration with a common password shows the backend password policy message.

---

### F-10 · medium · Pagination ignored on list pages

**Files:** `frontend/app/saved/page.tsx:16-21`, `frontend/app/offers/page.tsx:49-54`, `frontend/app/provider/listings/page.tsx:50-66`

**What is wrong:** Each page reads `response.results` and drops `next`/`previous`. DRF paginates these endpoints (`PageNumberPagination`), so anything beyond page 1 (default page size) is invisible with no pager and no indication.

**Fix:** Either add a pager (the properties page already has a pattern) or fetch all pages with a small helper in `api.ts` (`fetchAllPages` following `next`).

**Acceptance criteria:** With more records than the page size, every record is reachable in each list.

---

### F-11 · medium · Profile page has no auth gate

**File:** `frontend/app/Pages/profile/page.tsx:39-41, 105-109`

**What is wrong:** The page always calls the authenticated tenant endpoint. A signed-out visitor gets a 401 turned into a red error box ("Failed to load tenant profile" / `Bad Request`) instead of a sign-in prompt. `{ authenticated: true }` does nothing (see F-24).

**Fix:** Use `useAuth()` like `/saved` and `/offers`, render a sign-in card when `!user`, and redirect to `/login?next=/Pages/profile` if desired.

**Acceptance criteria:** Signed-out visit shows a sign-in CTA, no API error text; signed-in tenant sees their data.

---

### F-20 · medium · Properties fetch: stale `finally` clears the loading state of the next request

**File:** `frontend/app/properties/page.tsx:45-84`

**What is wrong:** On every URL change the effect aborts the previous controller and starts a new request with `setLoading(true)`. The aborted request still runs `.finally(() => setLoading(false))` (line 81), so the skeleton disappears while the new request is in flight and the page can flash the empty state. `.then(setData)` also has no guard against an out-of-order response.

**Fix:** Track a request id or check `if (controller.signal.aborted) return;` inside `finally`/`then`; only the current request may set state.

**Acceptance criteria:** Rapidly changing filters never shows "No matching properties" while loading; the last request always wins.

---

### F-27 · low · Saved/offers pages: error and empty state shown together, no abort

**Files:** `frontend/app/saved/page.tsx:16-26`, `frontend/app/offers/page.tsx:49-59`

**What is wrong:** The error banner renders *and* the "Nothing saved yet"/"No offers yet" empty state renders because the empty state is chosen only from `favorites.length`. Neither effect aborts on unmount, and offers has no loading state at all (empty state flashes before data arrives).

**Fix:** Render error → return; add `loading` flags and `AbortController`s like the properties page.

---

### F-28 · low · Payment idempotency key is regenerated every attempt

**File:** `frontend/app/offers/page.tsx:37-40`

**What is wrong:** `crypto.randomUUID()` is created per click. If a request times out after the backend created the intent, retrying creates a second intent; the backend's idempotency support (`payment/views.py:104-129`) is bypassed.

**Fix:** Generate and store one key per offer (e.g. `useRef(new Map<number,string>())`) and reuse it until the payment reaches a terminal state. `crypto.randomUUID` also requires a secure context.

---

### F-29 · low · Login/register discard the intended destination

**Files:** `frontend/app/login/page.tsx:25`, `frontend/app/register/page.tsx:29`

**What is wrong:** Both hardcode `router.push("/properties")`. A user sent to `/login` from `/saved` or `/provider/listings` lands somewhere else. The login page also redirects even if `refreshAuth()` failed.

**Fix:** Honor a `next`/`callbackUrl` search param (validate it starts with `/` to avoid open redirects), default to `/properties`.

---

### F-30 · low · Auth probe fires three requests for every anonymous page load

**File:** `frontend/app/Pages/API/authCheck.tsx:34-60`

**What is wrong:** On mount the provider calls `/me` (401), then `/refresh` (401), and `ensureCsrfCookie` may add a third request. This happens on public pages (`/about`, `/properties`, ...) for every anonymous visitor, and the result is never cached across navigations (full reload only).

**Fix:** Skip the probe on public pages, or cache "anonymous" in memory/sessionStorage for a short period; short-circuit the refresh attempt when there is no refresh cookie hint.

---

### F-31 · low · Transient network errors log the user out of the UI

**File:** `frontend/app/Pages/API/authCheck.tsx:43-54`

**What is wrong:** Any error other than 401 (offline, CORS, 500) falls through to `setUser(null)`; the header shows signed-out state even though the session may be valid.

**Fix:** Only clear the user on 401/403 after a failed refresh; keep the previous user on network/5xx errors and surface a retry.

---

## Security

### F-06 · medium · CSP `img-src` does not allow the API/media origin used in development

**File:** `frontend/next.config.mjs:32`

**What is wrong:** Property images are absolute URLs served by Django (`ImageSerializer.image`, media under the API origin). In dev that is `http://127.0.0.1:8000`, but `img-src` allows only `'self' data: blob: https:`. Every listing image is blocked by CSP in development (in production it only works if media is HTTPS).

**Fix:** Build the CSP from `NEXT_PUBLIC_API_BASE_URL`: add its origin to `img-src` (and `connect-src`) when it is not HTTPS; keep `https:` in production.

**Acceptance criteria:** Property cards and detail images load in dev with no CSP violation in the console.

### F-32 · low · CSP allows inline scripts and has no nonce/hash

**File:** `frontend/next.config.mjs:32`

`script-src 'self' 'unsafe-inline'` weakens the XSS protection the CSP is supposed to add. Next.js supports nonce-based CSP via middleware. If that is deferred, document the tradeoff. Acceptance: either a nonce-based policy or a written rationale in `SECURITY.md`.

### F-33 · low · No HSTS header

**File:** `frontend/next.config.mjs:27-32`

The header block sets nosniff, frame options, referrer policy and permissions policy but not `Strict-Transport-Security`. Add `max-age=31536000; includeSubDomains` for production responses (the backend already configures HSTS, the frontend should match).

---

## Missing implementation

### F-16 · medium · Home CTAs and service actions do nothing

**Files:** `frontend/app/page.tsx:28-33`, `frontend/app/Components/ui/Homeservice.tsx:7-17`

**What is wrong:** "Start exploring" / "List property" have no `onClick` or `href`; "Browse homes", "See your options", "Find rentals" only `console.info(...)`. The four statistics (`$802,906,041`, `7,366%`, ...) at `page.tsx:50-69` are hardcoded marketing numbers that look like live data.

**Fix:** Turn the CTAs into `Link`s (`/properties`, `/provider/listings`) and the card actions likewise; either fetch stats from the API or label them as illustrative.

**Acceptance criteria:** Every visible button navigates or submits; no console-only handlers remain.

### F-17 · medium · Footer is entirely placeholder

**File:** `frontend/app/Components/Layouts/Footer.tsx:35-201`

**What is wrong:** 20 links are `href="#"` (Company/Support/Links/legal/social); the newsletter `<form>` has no `onSubmit` and its `<Button>` defaults to `type="submit"` → the browser does a GET reload with the email in the query string. Copyright says "Codedui", copy is Lorem ipsum, contact is `support@mail.com` / a US phone, and `md:textF-left` (line 27) is a typo class that doesn't exist.

**Fix:** Replace with real routes (`/about`, `/properties`, `/Pages/contact`), wire or remove the newsletter (and give the input a label), add `aria-label`s to social links or remove them, and fix the typo/copy.

### F-18 · medium · Contact form fakes success

**File:** `frontend/app/Pages/contact/contactform.tsx:20-31`

**What is wrong:** Submission is `await new Promise(r => setTimeout(r, 1000))`, then `reset()` and `alert('Message sent successfully!')`. `void data` explicitly discards the payload; the `catch` is unreachable. No message is ever sent.

**Fix:** Post to a real backend endpoint (none exists today) or use `mailto:`; show inline success/error instead of `alert`.

**Acceptance criteria:** Submitting either reaches the backend (visible in the network tab) or opens a mail client; no fake delay, no `alert`.

### F-19 · medium · Payment status is never refreshed

**File:** `frontend/app/offers/page.tsx:27-47`

**What is wrong:** The intent is created and its initial status (`pending`/`processing`) is displayed forever. The copy says "only marked successful after the provider callback", but nothing polls or re-fetches, so a successful M-Pesa payment still shows "pending" until a full reload.

**Fix:** Poll `GET /payment/intents/<id>/` (exists via the `ListCreateAPIView` detail route) with backoff until `succeeded/failed/cancelled`, or refresh on window focus and show "refresh to see the latest status".

### F-23 · medium · Profile page buttons are dead

**File:** `frontend/app/Pages/profile/page.tsx:253-255, 275-277, 336-338`

**What is wrong:** "New Request", "View" (lease document) and "Update Emergency Contact" render as actionable buttons but have no handlers. The Preferences tab checkboxes are uncontrolled and never saved.

**Fix:** Wire them to real endpoints or render them as disabled with "coming soon" copy (the maintenance tab already says "coming soon" elsewhere).

### F-34 · low · No route-level error/loading/not-found boundaries

No `app/error.tsx`, `app/not-found.tsx`, `app/loading.tsx` or `app/global-error.tsx` exist; a thrown render error shows the Next default dev overlay in production too. Add them (with a reset action and a link home).

### F-35 · low · Notification API has no UI

`listing/urls.py:24-25` exposes notifications list/read endpoints, `NotificationRecord` is typed in `app/type/api.ts:141-147`, but nothing renders or marks them read.

---

## Overreach

### F-36 · low · Four unused npm dependencies

**File:** `frontend/package.json:16-18, 21`

`heroicon`, `heroicons`, `lib-utils-ts` and `next-auth` are installed and never imported (`next-auth` became dead when `app/Pages/API/auth/nextauth.js` and `auth.config.ts` were deleted — that deletion itself is correct). Remove all four (`npm uninstall ...`).

### F-37 · low · Dead components and assets

Never imported (verified by import graph):
`app/Components/ui/PropertyCard.tsx`, `app/Components/ui/Cardproperties.tsx`, `app/Components/ui/select.tsx`, `app/Components/Pagination.tsx`, `app/Components/property/PropertyList.tsx`, `app/Components/property/filters.tsx`, `app/Components/ui/alert.tsx`, `app/Components/ui/label.tsx`, `app/Pages/Search/Property-search.tsx` (its only consumer, `checkbox.tsx`, is then dead too), `app/data/properties.ts` + `app/type/property.ts`, `app/fonts/Lusitana-Regular.ttf`, `app/Public/Image/apartment.svg`, `public/{file,globe,next,vercel,window}.svg`.
There are also three different "property card" implementations (`Components/property/PropertCard.tsx` typo included, `Components/ui/PropertyCard.tsx`, `Components/ui/Cardproperties.tsx`) and two card systems (`ui/Card.tsx` mixes the marketing `Card` with shadcn primitives `Card1/CardHeader/...`).

**Fix:** Delete, or adopt one card and one primitive set. Keep `Components/property/PropertCard.tsx` (it is the one actually used) and rename it `PropertyCard.tsx`.

### F-38 · low · Empty files and directories

`app/Pages/API/register.js`, `app/Pages/Lib/Api.tsx`, `app/Pages/Lib/Utils.js` are 0 bytes; `app/action/` and `frontend/e2e/` are empty. Delete (git doesn't track empty dirs).

### F-39 · low · Unused types and HOC

`app/type/api.ts`: `ApiErrorResponse` (61-64), `CartItemRecord`/`CartRecord` (66-79), `TransactionRecord`/`PaymentRecord` (108-122), `NotificationRecord` (141-147), `AuthCheckResponse` (182-186) are unused. `withAuth` (`app/Pages/API/authCheck.tsx:108-126`) is never used, and its `error` branch is unreachable because `performCheck` always resets `error` to null and `logout`'s error is never displayed.

### F-40 · low · Legacy redirect routes and an orphan route

`/Pages/login`, `/Pages/login/register`, `/Pages/propertypage`, `/Pages/Search` exist only to redirect; `/Pages/invoices` is reachable only by typing the URL (no link anywhere). After the modern pages exist, delete the redirects; keep `/Pages/contact` and `/Pages/profile` only until they are migrated.

### F-41 · low · Commented-out imports of nonexistent modules

**File:** `frontend/app/Pages/invoices/page.tsx:2-5`

`@/app/ui/invoices/pagination`, `@/app/ui/invoices/buttons`, `@/app/ui/skeletons` do not exist; keeping them commented invites someone to uncomment and break the build. Delete the comments (and the commented `<Pagination>` at line 33).

---

## TypeScript / React quality

### F-24 · low · `authenticated` option is a no-op

**File:** `frontend/app/libs/api.ts:101-102`

It is destructured, voided and ignored; cookies are always sent. Implement it (e.g. `credentials: authenticated ? "include" : "omit"`) or remove it from `ApiRequestOptions` and all call sites (`properties/page.tsx:62`, `properties/[slug]/page.tsx:93`, `invoices/table.tsx:30`, `profile/page.tsx:40`).

### F-25 · low · JSON `Content-Type` on bodyless GET requests

**File:** `frontend/app/libs/api.ts:62-70, 109`

`defaultHeaders(undefined)` returns `{"Content-Type": "application/json"}`, turning every cross-origin GET into a preflighted request. Only set the header when a body exists.

### F-26 · low · Malformed success bodies become `undefined`

**File:** `frontend/app/libs/api.ts:83-95, 133-138`

`parseJson` returns `null` on invalid JSON (only `console.error`), and `apiFetch` returns `undefined as TResponse`. A backend regression that returns HTML with 200 silently yields `undefined` at the call site. Throw an `ApiError` instead.

### F-42 · low · `tsconfig.json` includes `next.config.mjs` twice

**File:** `frontend/tsconfig.json:25` (`"next.config.mjs", "next.config.mjs"`). Remove the duplicate.

### F-43 · low · `Images.d.ts` shadows Next's image types

**File:** `frontend/app/Images.d.ts:1-19`

Declaring `*.png` as `string` overrides Next's `StaticImageData`, so genuinely static images lose `width`/`height` typing and `placeholder="blur"` support. Next already ships these declarations via `next-env.d.ts`; delete this file.

### F-44 · low · Header uses a Pages Router prop and a broken avatar URL

**File:** `frontend/app/Components/Layouts/Header.tsx:28, 86`

`<Link passHref>` is a Pages Router-only prop (ignored in the App Router), and `<AvatarImage src="/path-to-user-avatar">` requests a nonexistent asset on every page that renders the header. Remove `passHref`; omit `AvatarImage` (the fallback icon is fine) or use a real avatar URL.

### F-45 · low · Entire pages written as one JSX line

Examples: `login/page.tsx:33`, `register/page.tsx:41`, `saved/page.tsx:26`, `offers/page.tsx:59`, `provider/listings/page.tsx:148`, `properties/[slug]/page.tsx:124`, `account/page.tsx:4`, `about/page.tsx:4`. This makes review, diffing and editing error-prone. Add Prettier (or an agreed print width) and format these files.

### F-46 · low · Unnecessary client components / stray hydration prop

**Files:** `frontend/app/page.tsx:1`, `frontend/app/Pages/contact/page.tsx:1`, `frontend/app/Components/Layouts/Header.tsx:76`

`Home` and `Contact` have no client-only logic themselves (their children are client components, which is fine from a server page); mark them server components unless there is a reason. `suppressHydrationWarning` on a plain `<div>` in the header does nothing useful.

### F-47 · low · `Search` uses `useSearchParams` outside its own Suspense boundary

**File:** `frontend/app/Pages/invoices/page.tsx:25`

It works today only because the page is dynamic (it reads `searchParams`). If the page ever becomes static, the build fails with the "missing Suspense boundary" error. Wrap `<Search />` in `<Suspense>` (the properties page does this correctly at `properties/page.tsx:200-202`).

---

## Accessibility

### F-14 · medium · No mobile navigation

**File:** `frontend/app/Components/Layouts/Header.tsx:35-74`

The primary nav is `hidden md:flex` and there is no hamburger/sheet alternative; on phones only the auth buttons remain. Add a mobile menu (dialog/drawer) with the same links, focus trapping and `aria-expanded`.

### F-15 · medium · Key layouts don't reflow on mobile

**Files:** `frontend/app/page.tsx:17-46`, `frontend/app/Components/ui/Homeservice.tsx:20-42`, `frontend/app/Components/ui/Card.tsx:32-39`, `frontend/app/Components/Layouts/footer.css:7-19`

The hero is a non-wrapping `flex` with a 400px image next to text, service cards are fixed `width: 300px` in a `flex-row`, and the footer's absolutely positioned "topper" (`height:250px`, `top:-50px`) plus `.lower{padding-top:40vh}` overlaps content on narrow screens. Use `flex-col md:flex-row`, `w-full max-w-*` instead of fixed widths, and grid/flex for the footer.

### F-48 · low · Profile labels are not associated with controls

**File:** `frontend/app/Pages/profile/page.tsx:159-177, 292-323`

`<label>` elements have no `htmlFor` and wrap no input; the preference checkboxes have neither `id` nor a linked label, so clicking the text does nothing and screen readers announce unlabeled checkboxes.

### F-49 · low · Icon-only controls lack accessible names

- `frontend/app/Components/property/PropertyDetails.tsx:23-28` — back arrow button, no `aria-label`.
- `frontend/app/Components/Layouts/Footer.tsx:60-71` — social links contain only an SVG.
- `frontend/app/Components/Layouts/Header.tsx:28-32` — logo link contains only an icon.
- `frontend/app/Components/Pagination.tsx` («, ») has no `aria-label` (dead code, but still).

Add `aria-label` (and `aria-hidden` on decorative icons).

### F-50 · low · Placeholder-only inputs

`frontend/app/provider/listings/page.tsx:148` (title, description, price, city, county, neighborhood, address, bedrooms, bathrooms) and `frontend/app/Components/Layouts/Footer.tsx:36-41` (newsletter email) rely on placeholders; placeholders disappear on input and are not labels. Add visible labels or at least `aria-label`s.

### F-51 · low · Heading structure and landmarks

`frontend/app/page.tsx` starts with `<h2>` (no `h1` anywhere on the home page); there is no skip link, and the nav/footer lack `aria-label`/landmark distinctions. Add an `h1` (visually hidden if needed), a skip link, and `aria-label="Main"` / `"Footer"` where multiple landmarks could exist.

### F-52 · low · Property cards are `<button>`s that navigate

**File:** `frontend/app/Components/property/PropertCard.tsx:15-19`

A full card wrapped in a button works with the keyboard but loses link semantics (no open-in-new-tab, no URL on hover, wrong role). Render the card as `<Link href={...}>` or keep the button but move the action to a real link inside the card.

---

## Consistency

### F-12 · medium · Site chrome exists on only two pages

**Files:** `frontend/app/page.tsx:16`, `frontend/app/Pages/profile/page.tsx:80` vs. the other pages

Only `/` and `/Pages/profile` render `<Header/>`, and only `/` renders `<Footer/>`. Meanwhile `/properties`, `/saved`, `/offers`, `/account`, `/about`, `/provider/listings` add `pt-28`/`pt-32` as if a fixed header were present. `/Pages/contact` (the target of the header's Contact link) has no header at all. One consequence: the home page's fixed 60px nav overlaps its hero because the first section has only `py-12`.

**Fix:** Move `Header`/`Footer` into a route-group layout `app/(site)/layout.tsx`, keep auth/checkout-style pages in another group, and remove the compensating padding. Give the fixed header a spacer (`pt-16` on main) instead of per-page guesses.

### F-07 · medium · Figtree font is never loaded

**File:** `frontend/app/style/globals.css:9`

`@import url('https://fonts.googleapis.com/...')` appears after `@tailwind` directives. Per CSS, `@import` must precede all other rules, so browsers ignore it; and even if honored, `style-src 'self' 'unsafe-inline'` blocks the Google stylesheet and `font-src` (default `'self'`) blocks `fonts.gstatic.com`. The app silently falls back to `sans-serif`.

**Fix:** Use `next/font/local` (Geist is already set up in `layout.tsx:6-15`) or `next/font/google` for Figtree, and remove the `@import`.

### F-13 · medium · Tailwind theme is missing tokens used throughout the UI

**File:** `frontend/tailwind.config.ts:9-15`

Components use shadcn-style classes `bg-muted`, `text-muted-foreground`, `border-input`, `ring-ring`, `text-destructive`, `bg-destructive`, `ring-offset-background`. Only `background`/`foreground` are defined; daisyUI supplies `primary`/`secondary`/`accent` but not `muted`, `destructive`, `input` or `ring`. Those classes compile to nothing (e.g. `PropertyCard.tsx:31` "No image" has no background; `Input.tsx:15` has no border color). Either define the CSS variables + Tailwind mapping or delete the shadcn-styled components.

### F-22 · low · Account hub sends users into the legacy tree

**File:** `frontend/app/account/page.tsx:4` links "Profile and payments" to `/Pages/profile`. Build a modern `/profile` (or rename the link to "Tenant profile (legacy)") so the account hub doesn't mix architectures.

### F-53 · low · CSS debt in the footer and contact page

- `frontend/app/Components/Layouts/footer.css:5` `background-color: transparents;` is invalid and ignored.
- `footer.css:14-19` `.lower { padding-top: 40vh; }` reserves 40% of the viewport height to make room for the absolutely positioned newsletter block; it breaks on short/mobile screens.
- `frontend/app/Pages/contact/contactinfo.tsx:14-16,25,33` shows a New York address, `+1 (555)` phone and `contact@company.com` in a Kenya-focused product.

### F-54 · low · Dark-mode block in globals.css is inverted

**File:** `frontend/app/style/globals.css:11-25`

Under `prefers-color-scheme: dark` it sets `--background: #f8faf8` (a light color) and defines `--text` only inside that block; in light mode `body { color: var(--text) }` resolves to nothing. Define both variables in `:root` and use a real dark palette.

### F-55 · info · Minimal metadata

`app/layout.tsx:17-20` sets title/description only. Consider `viewport`/`themeColor`, `robots`, an icon set (favicon is `.ico` only) and Open Graph tags for shareability.

---

## Build

### F-02 · high · CSP breaks `next dev`

**File:** `frontend/next.config.mjs:32`

**What is wrong:** The same CSP is served in development, with `script-src 'self' 'unsafe-inline'` and no `'unsafe-eval'`. Next 14 development builds use `devtool: "eval-source-map"` (`node_modules/next/dist/build/webpack/config/blocks/base.js:38`), so the client bundles call `eval` and are blocked; the page renders server HTML but never hydrates, and HMR's websocket is also blocked (`connect-src` has no `ws:`).

**Evidence:** `next dev -p 3456` returns the CSP header; `.next/static/chunks/app/page.js` contains `eval(`.

**Fix:** Build the CSP conditionally:
```js
const isDev = process.env.NODE_ENV === 'development';
const csp = [
  "default-src 'self'",
  // ...
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ''}`,
  `connect-src 'self' https:${isDev ? ' ws: http://localhost:8000 http://127.0.0.1:8000' : ''}`,
].join('; ');
```

**Acceptance criteria:** `npm run dev` hydrates and HMR connects with no CSP violations; the production build still forbids `eval`.

### F-04 · high · `npm run lint` crashes without an env var

**File:** `frontend/next.config.mjs:3-5` (with `frontend/package.json:9`)

**What is wrong:** `next lint` loads the config with `NODE_ENV=production`, so the module-level throw fires. A plain `npm run lint` fails before ESLint runs, even though linting doesn't build anything. CI happens to set the variable (`.github/workflows/quality.yml` frontend job), hiding the problem locally.

**Evidence:** `npm run lint` → `Error: NEXT_PUBLIC_API_BASE_URL must be configured for production builds.` at `next.config.mjs:4`; `NODE_ENV=development npx next lint` passes.

**Fix:** Don't throw at module scope for every Next command. Options: move the validation into a small script run only by `build`, or read the value in `headers()`/`api.ts` at build time only, or give the lint script a default.

**Acceptance criteria:** `npm run lint` exits 0 with no env var; `npm run build` still fails fast when the URL is missing.

### F-21 · medium · Dockerfile bakes `localhost` as the production API URL

**File:** `frontend/Dockerfile:10-12`

`ARG NEXT_PUBLIC_API_BASE_URL=http://localhost:8000` means a `docker build` without the arg produces a production image whose browser code calls the visitor's own machine. `NEXT_PUBLIC_*` is inlined at build time, so runtime env cannot fix it. `docker-compose.yml:62` passes the value, but the default is dangerous. Remove the default and fail the build when the arg is missing (the next.config guard already does this in production).

### F-56 · low · `eslint-config-next` version does not match Next

**File:** `frontend/package.json:20,34` (`next ^14.2.23` vs `eslint-config-next 15.0.0`). The 15.x config can enable rules for APIs that don't exist in 14. Pin `eslint-config-next` to `^14.2.x`.

### F-57 · info · No frontend tests

There is no test runner, no test files, and `frontend/e2e` is empty. At minimum add a unit test for `apiFetch` (CSRF header, error mapping) and a Playwright smoke test for login → browse → save.

### F-58 · low · Frontend README is boilerplate

`frontend/README.md` is the create-next-app text. Replace with: Node version, `npm ci`, `cp .env.example .env.local`, `npm run dev`, `npm run lint`, `npx tsc --noEmit`, `npm run build`, and the fact that the build requires `NEXT_PUBLIC_API_BASE_URL`.

### F-59 · low · No `images.remotePatterns`

`frontend/next.config.mjs` has no `images` config. Every remote image currently relies on `unoptimized` (`PropertCard.tsx:28`, `PropertyDetails.tsx:36`, `Cardproperties.tsx:61`, `PropertyCard.tsx:36`), so Next's image optimization is effectively disabled. If the `unoptimized` flags are ever removed, `next/image` throws for unconfigured hosts. Configure the API/media host and remove the flags deliberately.

### F-60 · low · Dependency classification

- `@heroicons/react` is imported at runtime (`app/Components/ui/search.tsx:3`) but listed in `devDependencies` (`package.json:28`); any install with `--omit=dev` breaks the build.
- `clsx` is imported (`app/libs/utils.ts:1`) but not declared; it only resolves transitively via `class-variance-authority`. Add `clsx` to `dependencies`.

---

## Overreach / remove list

- [ ] `next-auth`, `heroicon`, `heroicons`, `lib-utils-ts` from `package.json` (F-36)
- [ ] `Components/ui/PropertyCard.tsx`, `Cardproperties.tsx`, `select.tsx`, `alert.tsx`, `label.tsx`, `Pagination.tsx`, `property/PropertyList.tsx`, `property/filters.tsx` (F-37)
- [ ] `Pages/Search/Property-search.tsx` and `Components/ui/checkbox.tsx` (only consumer) (F-37)
- [ ] `data/properties.ts` and `type/property.ts` (F-37)
- [ ] `fonts/Lusitana-Regular.ttf`, `Public/Image/apartment.svg`, `public/*.svg` (F-37)
- [ ] `Pages/API/register.js`, `Pages/Lib/Api.tsx`, `Pages/Lib/Utils.js` (empty) (F-38)
- [ ] `app/action/`, `e2e/` empty directories (F-38)
- [ ] `withAuth` HOC and unused types in `type/api.ts` (F-39)
- [ ] Redirect-only `/Pages/login`, `/Pages/login/register`, `/Pages/propertypage`, `/Pages/Search`; orphan `/Pages/invoices` (F-40)
- [ ] Commented imports in `Pages/invoices/page.tsx` (F-41)
- [ ] `Images.d.ts` (F-43)
- [ ] `@import` of Figtree in `globals.css` (F-07)
- [ ] Duplicate `next.config.mjs` entry in `tsconfig.json` (F-42)

## Keep, this is good

- **HttpOnly cookie auth with no tokens in JS/localStorage** (`app/Pages/API/authCheck.tsx`, `app/libs/api.ts`) — the frontend never touches the JWT itself.
- **Central typed API client** (`app/libs/api.ts`): `ApiError` with status + parsed payload, query-string builder, `FormData` passthrough, `credentials: "include"`, 204 handling.
- **Consistent credentials handling** on every call, including public ones.
- **No unsafe HTML**: no `dangerouslySetInnerHTML`, no `innerHTML`; all backend strings are rendered as text by React.
- **Security headers** added in `next.config.mjs:23-36` (nosniff, frame denial, referrer policy, permissions policy) and **HTTPS enforcement for the API URL** (`next.config.mjs:16-18`) — the intent is right even though the CSP needs a dev variant.
- **Strict TypeScript** (`tsconfig.json` `"strict": true`), zero `any`, `tsc` clean.
- **Properties page** (`app/properties/page.tsx`) is the best page in the repo: Suspense-wrapped `useSearchParams`, AbortController, query params that match `PropertyFilter` (`listing/filters.py:5-20`), loading skeleton, error and empty states, and working pagination.
- **Backend contract alignment** on the modern flows: inquiry/offer payloads match `InquirySerializer`/`PropertyOfferSerializer`, favorites use the POST/DELETE toggle correctly, payment intent sends `Idempotency-Key`, and provider PATCHes match `InquiryStatusSerializer`/`PropertyOfferStatusSerializer`.
- **Provider workspace** covers the whole lifecycle (application → listing → inquiries → offers) with typed responses.
- **Auth provider** does a refresh-on-401 on mount and exposes `refreshAuth` after login.
- **`role="alert"` / `role="status"`** on errors and confirmations in the newer pages.
- **Deletion of the next-auth prototype files** was the right simplification (no code references them); only the package remains.
- **No secrets in frontend code**; only `NEXT_PUBLIC_API_BASE_URL` is exposed, which is public by design.
- **Production build is clean** with no warnings and all 20 routes generated.

---

# Design-engineering pass (emil-design-eng)

- **Scope:** interaction, motion, states, visual consistency and accessibility of the UI. Audit only; no source files were edited.
- **Method:** code inspection of every page/component plus the compiled CSS, and a mathematical contrast calculation where colors are hard-coded. No browser or Playwright tool is available in this environment, so **nothing here is visually confirmed**; motion/state/contrast issues are inferred from code and the computed class output, and are marked accordingly.
- **Verification:** source unchanged since the first pass. Re-ran `npx tsc --noEmit` → exit 0; `NEXT_PUBLIC_API_BASE_URL=https://api.example.invalid npm run lint` → no warnings/errors; the production build was run earlier in this session and passed (20 routes). No build-affecting changes have been made since.
- **Baseline:** there are no blockers in this pass. The UI is functional; it just has never had the last 10% of interaction polish.

## Design summary

The app has a coherent modern surface (`properties`, `saved`, `offers`, `provider`, auth pages) built from Tailwind utility strings, but no design system underneath: four different "primary" colors (emerald, indigo, lavender `#bdb0c7`, green `#6f9972`), two font pipelines where neither font actually renders, three card components, two icon libraries, and radii that vary per page. On the interaction side there are no press states, no reduced-motion handling, hover styles that misfire on touch, sub-44px touch targets, weak focus indicators, and several async actions with no pending state. The only intentional motion in the whole app is a 5%-scale card hover and a 300ms shadow transition.

## Motion

### FD-05 · medium · Card hover scales too far, with default easing and no guards

**File:** `frontend/app/style/Homeservice.css:10-14` (applied to `frontend/app/Components/ui/Card.tsx:32`)
**What is wrong:** `.card:hover { transform: scale(1.05) }` with `transition: transform 0.2s` (default `ease`). 5% is a large jump for a content card, the default easing is weak, and there is no `(hover: hover)` guard (it sticks after a tap) and no reduced-motion escape. Inferred from code; not visually verified.
**Fix:** `scale(1.02)`, `150ms cubic-bezier(0.23, 1, 0.32, 1)`, inside `@media (hover: hover) and (pointer: fine)`, disabled under `prefers-reduced-motion: reduce`.
**Effort:** small.

### FD-06 · medium · Property card animates box-shadow for 300ms and has no press state

**File:** `frontend/app/Components/property/PropertCard.tsx:18`
**What is wrong:** `hover:shadow-lg transition-shadow duration-300` animates a paint-only property for 300ms (upper bound for UI), is not hover-guarded, and the card has no `:active` feedback. Inferred from code.
**Fix:** keep the shadow swap at 150ms or make it instant, and add `active:scale-[0.99]` via a 150ms transform transition.
**Effort:** small.

### FD-07 · medium · No press (`:active`) feedback anywhere

**Files:** `frontend/app/Components/ui/Button.tsx:8` and every raw `<button>` (verified by grep: zero `active:` classes in the codebase).
**What is wrong:** every button, link-button and card click is visually silent on press; the interface does not acknowledge the click until the network responds.
**Fix:** add `active:scale-[0.98]` + `transition-transform duration-150 ease-out` to the shared `Button` base and to card-like pressables. Do not add motion to keyboard-driven navigation.
**Effort:** small.

### FD-03 · medium · No `prefers-reduced-motion` handling

**Files:** `frontend/app/style/Homeservice.css:10-14`, `frontend/app/Components/property/PropertCard.tsx:18`, `frontend/app/saved/page.tsx:23`, `frontend/app/properties/page.tsx:181`, `frontend/app/Pages/profile/page.tsx:145-149`, `frontend/app/Pages/contact/contactform.tsx:114`
**What is wrong:** pulsing skeletons, the spinning loader and the card scale keep animating for users who requested reduced motion (grep confirms no `prefers-reduced-motion` or `motion-reduce` anywhere).
**Fix:** `motion-reduce:animate-none` on pulse/spin, and a global `@media (prefers-reduced-motion: reduce)` that removes transforms but keeps opacity/color changes.
**Effort:** small.

### FD-27 · low · Dead or jarring hover CSS

**Files:** `frontend/app/Components/ui/button.css:9, 27-33`, `frontend/app/style/Homeservice.css:34`
**What is wrong:** `.button.primary:hover` flips a lavender button to red (`#e53935`); `.button` is not used anywhere. `.card button` declares a background transition but has no hover rule. Inferred from code.
**Fix:** delete the dead stylesheet, or replace with a subtle token-based hover.
**Effort:** small.

### Required before/after table (motion)

| Before | After | Why |
| --- | --- | --- |
| `.card:hover { transform: scale(1.05) }` + `transition: transform 0.2s` | `@media (hover:hover) and (pointer:fine) { .card:hover { transform: scale(1.02) } }` + `transition: transform 150ms cubic-bezier(0.23,1,0.32,1)` | 5% is too much; stronger ease-out feels responsive; guard touch |
| `hover:shadow-lg transition-shadow duration-300` | `transition-shadow duration-150` + `active:scale-[0.99] transition-transform duration-150` | Paint-bound property kept short; press feedback |
| No `:active` state on buttons | `active:scale-[0.98]` with `transition: transform 160ms cubic-bezier(0.23,1,0.32,1)` | Buttons must feel responsive to press |
| `animate-pulse` / `animate-spin` | `motion-reduce:animate-none` (spin: keep a static indicator) | Respect reduced motion |
| `focus-visible:ring-ring` | `focus-visible:ring-2 focus-visible:ring-emerald-600 focus-visible:ring-offset-2` | The `ring` token does not exist; the current ring falls back to 50%-opacity blue |
| `.button.primary:hover { background: #e53935 }` | Delete (unused) or `background: color-mix(in srgb, var(--color-primary) 90%, black)` | Lavender→red is jarring and the class is dead |

## Interaction details

### FD-04 · medium · Hover styles are not guarded for touch

**Files:** `frontend/app/Components/Layouts/Header.tsx:37-70`, `frontend/app/Components/Layouts/Footer.tsx:60-198`, all `hover:*` classes in `frontend/app/properties/page.tsx`, `frontend/app/properties/[slug]/page.tsx`, `frontend/app/saved/page.tsx`, `frontend/app/offers/page.tsx`
**What is wrong:** every hover effect is unconditional. On touch devices the hover state sticks after a tap and elements appear permanently highlighted. Inferred from code.
**Fix:** wrap hover styles in `@media (hover: hover) and (pointer: fine)` (or a Tailwind arbitrary variant), keep focus-visible styles separate.
**Effort:** medium (many classes, but mechanical).

### FD-08 · medium · Touch targets below 44×44px

**Files:** `frontend/app/Components/Layouts/Header.tsx:35-74` (text links ~20px tall), `frontend/app/Components/Layouts/Footer.tsx:60-71` (24px social icons) and `:79-150` (text links), `frontend/app/Components/ui/Button.tsx:24-29` (`sm` = 36px), `frontend/app/Pages/profile/page.tsx:295-305` (16px checkboxes with unassociated labels)
**What is wrong:** several primary controls are far below the 44px recommendation. Measured from the class strings (`h-9`, `size={24}`, `text-sm` with no padding); not visually verified.
**Fix:** give links/icon buttons `min-h-11 min-w-11` or padding; make `sm` 44px for touch contexts; associate checkbox labels so the label enlarges the hit area.
**Effort:** small-medium.

### FD-14 · medium · Form errors are not tied to fields or focused

**Files:** `frontend/app/login/page.tsx:33`, `frontend/app/register/page.tsx:19-22, 41`, `frontend/app/properties/[slug]/page.tsx:44, 80`
**What is wrong:** the error banner has `role="alert"` (good), but inputs have no `aria-invalid`/`aria-describedby`, and focus stays on the submit button. On a long form the message is off-screen.
**Fix:** give the error an `id`, add `aria-describedby` + `aria-invalid` to the affected fields, and focus the banner (or the first invalid field) on failure.
**Effort:** small.

### FD-15 · medium · Async actions have no pending or optimistic state

**Files:** `frontend/app/properties/[slug]/page.tsx:106-119` (favorite), `frontend/app/offers/page.tsx:59` (withdraw), `frontend/app/provider/listings/page.tsx:148` (accept/decline)
**What is wrong:** the button stays enabled and unchanged until the round-trip completes; double clicks send duplicate requests, and on slow networks nothing appears to happen.
**Fix:** disable + spinner while pending; for the favorite toggle set the state optimistically and roll back on error.
**Effort:** small.

### FD-16 · medium · Provider inquiry status mutates on select change

**File:** `frontend/app/provider/listings/page.tsx:148`
**What is wrong:** the `<select onChange>` immediately PATCHes `status`, and the same record also has a "Save response" button that PATCHes again. A stray change silently updates a seeker-visible status with no confirm/undo.
**Fix:** keep the select as local state; send it only from the explicit Save button.
**Effort:** small.

### FD-18 · low · Pagination does not reset scroll

**File:** `frontend/app/properties/page.tsx:100-104, 189-192`
**What is wrong:** after clicking Next the user stays at the bottom of the page while the grid above is replaced.
**Fix:** scroll the results container into view on page change (instant, or smooth only when reduced motion is off).
**Effort:** small.

### FD-19 · low · Saved cards navigate with a full page reload

**File:** `frontend/app/saved/page.tsx:26`
**What is wrong:** `window.location.assign(...)` instead of the router; state and the app shell are thrown away.
**Fix:** use `useRouter().push(...)`.
**Effort:** small.

### FD-33 · low · Filter submit remains enabled while loading

**File:** `frontend/app/properties/page.tsx:176`
**What is wrong:** the Search button can queue several navigations while the previous request is in flight.
**Fix:** `disabled={loading}` (the Reset button can stay enabled).
**Effort:** small.

## States

### FD-11 · medium · Offers page has no loading state

**File:** `frontend/app/offers/page.tsx:49-59`
**What is wrong:** only `authLoading` is handled; while the offers request runs, the page renders "No offers yet", then swaps to a list. That is both a wrong state and a layout shift.
**Fix:** add a `loading` flag and a skeleton matching the offer-card height; keep the empty state only for a resolved empty list.
**Effort:** small.

### FD-12 · medium · Provider workspace has no loading state

**File:** `frontend/app/provider/listings/page.tsx:50-74, 148`
**What is wrong:** sections render "0 loaded" and empty-state boxes before data arrives; errors keep the stale content visible. There is no disabled state on actions during the initial load.
**Fix:** per-section skeleton/spinner, `aria-busy`, and disable mutating controls until loaded.
**Effort:** small-medium.

### FD-13 · medium · Header auth area causes layout shift

**File:** `frontend/app/Components/Layouts/Header.tsx:76-111`
**What is wrong:** "Loading account…" is replaced by a much wider "Welcome, {name} + avatar + Log Out" block (or two buttons). The nav jumps on every first paint. `suppressHydrationWarning` on the wrapper hints at this mismatch but does not fix it.
**Fix:** reserve the final width (fixed-width skeleton), or render the signed-out buttons during loading since auth is optional on public pages.
**Effort:** small.

### FD-20 · low · Success feedback is inconsistent

**Files:** `frontend/app/provider/listings/page.tsx:148` (banner), `frontend/app/properties/[slug]/page.tsx:44, 80` (inline status), `frontend/app/saved/page.tsx` (none), `frontend/app/Pages/contact/contactform.tsx:26` (`alert`), `frontend/app/login/page.tsx:25` (redirect)
**What is wrong:** five patterns for "it worked": banner, inline status, silent label change, native alert, navigation.
**Fix:** pick one (inline `role="status"` or a toast system) and apply it to all mutations.
**Effort:** medium.

### FD-21 · low · Confirm-password error is late and detached

**File:** `frontend/app/register/page.tsx:19-22, 41`
**What is wrong:** the mismatch is only detected on submit and appears in the page-level banner, not under the field.
**Fix:** validate on blur and render the message next to the confirm field with `aria-describedby`.
**Effort:** small.

### FD-22 · low · Abrupt content swap and mismatched skeletons

**Files:** `frontend/app/properties/page.tsx:181-194`, `frontend/app/saved/page.tsx:23`, `frontend/app/Pages/profile/page.tsx:143-151`
**What is wrong:** skeletons are generic bars while the loaded content is a card grid or table, so heights differ and the swap is jarring. A short opacity-only crossfade would smooth it; transforms would be over-animation here. Inferred from code.
**Fix:** match skeleton dimensions to the real content; optionally fade content in with 150ms opacity.
**Effort:** small.

## Consistency

### FD-09 · medium · Two font pipelines, neither applied

**Files:** `frontend/app/layout.tsx:6-15`, `frontend/app/style/globals.css:24`
**What is wrong:** Geist is loaded with `next/font/local` (only the CSS variables are emitted; no `font-sans` class is used and Tailwind has no `fontFamily` mapping), while `body` sets `font-family: "Figtree", sans-serif` and Figtree is never loaded (see F-07). The rendered font is the browser's default `sans-serif`; both font assets are dead weight.
**Fix:** choose one: use Geist (`className={\`${geistSans.variable} font-sans\`}` + `fontFamily: { sans: ['var(--font-geist-sans)'] }`) and delete the Figtree import, or load Figtree properly.
**Effort:** small.

### FD-10 · medium · No design tokens for color, radius or spacing

**Files:** `frontend/app/Components/ui/Button.tsx:12, 17`, `frontend/tailwind.config.ts:9-15`, all page class strings
**What is wrong:** primary actions are emerald-700 on modern pages, indigo-600 on contact/profile, lavender `#bdb0c7` in `Button`, and green `#6f9972` in its secondary variant. Radii mix `rounded-md`, `rounded-lg`, `rounded-2xl`; top padding mixes `pt-20`, `pt-28`, `pt-32`. Every value is repeated inline instead of coming from a token.
**Fix:** define semantic tokens (`--color-primary`, `--surface`, `--border`, `--ring`, `--radius`) in `globals.css` and map them in `tailwind.config.ts`; replace the hex colors and per-page paddings.
**Effort:** medium.

### FD-23 · low · Undefined `muted` token used by skeletons, avatar and empty states

**Files:** `frontend/app/Components/ui/avatar.tsx:42`, `frontend/app/Pages/profile/page.tsx:145-149`, `frontend/app/Pages/invoices/table.tsx:63`, `frontend/app/Components/ui/Cardproperties.tsx:21-23`
**What is wrong:** `bg-muted` / `text-muted-foreground` are not generated (no theme entry, no daisyUI equivalent), so these elements have no background and inherit text color. Inferred from `tailwind.config.ts:9-15`; not visually verified.
**Fix:** define the tokens (FD-10) or switch to `bg-slate-200 text-slate-500`.
**Effort:** small.

### FD-24 · low · Two icon libraries

**Files:** `frontend/app/Components/ui/search.tsx:3` (`@heroicons/react`) vs the 10 files importing `lucide-react`
**What is wrong:** two icon sets with different stroke weights and sizing conventions.
**Fix:** standardize on lucide-react and delete the heroicons dependency.
**Effort:** small.

### FD-25 · low · daisyUI is enabled but unused (and collides)

**File:** `frontend/tailwind.config.ts:17-19`
**What is wrong:** daisyUI is loaded, but the only `btn`/`join` usage is in the dead `Pagination` component; its `.card` class is overridden by `Homeservice.css:1`. It adds CSS weight and theme conflicts without being a real part of the design.
**Fix:** either commit to daisyUI components or remove the plugin and its `card` collision.
**Effort:** small.

### FD-26 · low · Invalid `text-red` class silently drops the accent

**File:** `frontend/app/Components/ui/Card.tsx:38`
**What is wrong:** `className='text-red '` is not a Tailwind color utility, so the "Browse homes" button text stays default black. Verified by inspecting the compiled class usage (no `text-red` utility exists without a shade).
**Fix:** `text-red-600` or a semantic token.
**Effort:** small.

### FD-31 · low · Inconsistent brand and truncated copy

**Files:** `frontend/app/layout.tsx:18` ("Nyumba"), `frontend/app/page.tsx:21` ("Timberline Heights"), `frontend/app/Components/Layouts/Footer.tsx:175` ("Codedui"), `frontend/app/Components/property/PropertyDetails.tsx:134` ("realestatehub.com"), `frontend/app/Pages/contact/contactinfo.tsx:33` ("company.com")
**What is wrong:** five different product identities across screens, and the hero headline ends mid-sentence: "Timberline Heights: Your gateway platform for".
**Fix:** pick one name and finish the copy; align contact details with the Kenya-focused product.
**Effort:** small.

### FD-34 · low · Native selects don't match the custom fields

**File:** `frontend/app/properties/page.tsx:126-172`
**What is wrong:** selects keep the browser chrome and a different height/radius than the adjacent inputs (`rounded-lg border px-3 py-2.5` is shared, but the chevron and focus ring differ), and there is no shared Field component.
**Fix:** one `Field`/`Select` component with the same border, radius and focus styles.
**Effort:** small-medium.

## Accessibility

### FD-01 · high · Focus indicator is removed and replaced with a non-existent ring token

**Files:** `frontend/app/Components/ui/Button.tsx:8`, `frontend/app/Components/ui/Input.tsx:15`
**What is wrong:** both use `focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring`. `ring-ring` is not defined in `tailwind.config.ts:9-15`, so the compiled CSS falls back to Tailwind's default `--tw-ring-color: rgb(59 130 246 / 0.5)` — a faint 50%-opacity blue (confirmed in the compiled CSS). Keyboard focus is therefore much weaker than intended, and the UA outline is gone. (Inferred from compiled CSS; not visually verified.)
**Fix:** define `--ring` and map it, or use an explicit `focus-visible:ring-emerald-600` with `ring-offset-2`; never remove the outline without a ≥3:1 replacement.
**Effort:** small.

### FD-02 · high · No mobile navigation

**File:** `frontend/app/Components/Layouts/Header.tsx:35-74`
**What is wrong:** the nav is `hidden md:flex` with no menu button; on phones only the auth buttons remain, so Properties/About/Account/Contact are unreachable from the header. (Also reported as F-14.)
**Fix:** a 44px menu button with `aria-expanded`/`aria-controls`, a stacked panel (focus-trapped if it is a modal sheet), closing on route change and Escape.
**Effort:** medium.

### FD-17 · medium · Computed contrast failures in the footer

**File:** `frontend/app/Components/Layouts/Footer.tsx:27-50`, `frontend/app/Components/Layouts/footer.css:11`
**What is wrong:** the newsletter text is white on `rgb(121,121,216)` → computed contrast ≈ **3.8:1**, below the 4.5:1 AA threshold for body text (the bold `2xl` heading qualifies as large text and passes at 3:1). Social icons use `text-gray-400` on white → ≈ **2.5:1**, below the 3:1 non-text threshold. Calculated from the hard-coded colors; not visually verified.
**Fix:** darken the topper to ≤`#5d5dc4` (or use dark text), and use `text-gray-600` for icons.
**Effort:** small.

### FD-28 · low · Async changes are not announced

**File:** `frontend/app/properties/page.tsx:185` (result count), list updates in `saved`/`offers`/`provider`
**What is wrong:** the count and lists change after a fetch without an `aria-live` region or `aria-busy`, so screen-reader users get no feedback.
**Fix:** `aria-live="polite"` on the count/status text and `aria-busy` on loading regions.
**Effort:** small.

### FD-29 · low · Home heading hierarchy and landmarks

**File:** `frontend/app/page.tsx:20`, `frontend/app/Components/Layouts/Header.tsx:27`
**What is wrong:** the home page's first heading is an `h2` (no `h1`), and the nav has no accessible name.
**Fix:** add an `h1` (visually hidden if needed) and `aria-label="Primary"` on the nav. (Related: F-51.)
**Effort:** small.

### FD-30 · low · Profile "tabs" lack tab semantics

**File:** `frontend/app/Pages/profile/page.tsx:115-137`
**What is wrong:** plain buttons swap panels with no `role="tab"`/`aria-selected`/`aria-controls`, and arrow-key navigation is not supported.
**Fix:** implement the ARIA tabs pattern, or keep buttons and add `aria-pressed`.
**Effort:** medium.

## Fix order (high severity + small effort first)

1. **FD-01** focus ring on `Button`/`Input` — high, small. One component pair.
2. **FD-02** mobile navigation in `Header` — high, medium. One component.
3. **FD-03** reduced-motion + `motion-reduce` on pulse/spin/scale — medium, small. Global CSS.
4. **FD-05 / FD-06 / FD-07** press + hover motion polish on `Button`, property card and home cards — medium, small. One slice per component.
5. **FD-13** header auth layout shift — medium, small. `Header`.
6. **FD-08** touch targets in `Header`/`Footer`/`Button sm` — medium, small-medium.
7. **FD-04** hover media-query guards — medium, medium (mechanical sweep).
8. **FD-11** offers loading state + **FD-15** pending/optimistic actions — medium, small. `offers` and property detail.
9. **FD-16** provider inquiry select stops auto-PATCHing — medium, small. `provider/listings`.
10. **FD-14** form error association/focus in login/register — medium, small.
11. **FD-17** footer contrast — medium, small.
12. **FD-09 / FD-10 / FD-23** font choice and design tokens — medium, medium. Global config.
13. **FD-12** provider loading states, then the low findings by page.

## Keep, this is good (design)

- No `transition: all`, no keyframes, no JS animation libraries, no layout-property animations anywhere (verified by grep) — the motion surface is tiny and easy to fix.
- Images have `alt` text, and the property-card image alt falls back to the title.
- Loading skeletons exist on properties/saved/profile, and the properties page has a complete loading/error/empty triad.
- Errors use `role="alert"` and confirmations use `role="status"` in the newer flows.
- Forms use native `required`, `minLength`, `maxLength`, `min`/`step`, `inputMode`/`autoComplete` where relevant.
- The properties page filter form labels every control, and the provider workspace adds `aria-label`s to its selects/textareas.
- `disabled:opacity-60` + `disabled:cursor-not-allowed` give clear disabled affordances.
- `next/font` is used for the Geist assets (even though they are not applied), and the layout metadata is meaningful.
- Responsive utility usage on the modern pages (`sm:grid-cols-2 lg:grid-cols-3`, wrapping flex) is solid; the problems are concentrated in the home/footer legacy components.
