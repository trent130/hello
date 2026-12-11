# Review: fix-frontend workstream

**Date:** 2026-12-12
**Reviewer:** independent subagent (did not write these changes)
**Scope reviewed:** the frontend files listed in `.agent/fixes/fix-frontend.md`
**Verdict:** **FAIL** - F-01 (the top-priority blocker) is not actually fixed.

## What I ran (from `frontend/`)

| Check | Command | Result |
| --- | --- | --- |
| Types | `npx tsc --noEmit` | PASS (exit 0) |
| Lint, no env | `env -u NEXT_PUBLIC_API_BASE_URL npm run lint` | PASS (`No ESLint warnings or errors`) |
| Lint, with env | `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run lint` | PASS |
| Build, with env | `NEXT_PUBLIC_API_BASE_URL=https://api.example.invalid npm run build` | PASS (14 app routes + `_not-found`) |
| Build, no env | `env -u NEXT_PUBLIC_API_BASE_URL npm run build` | PASS (fails fast, exit 1, `NEXT_PUBLIC_API_BASE_URL must be configured for production builds.`) |
| Build, non-HTTPS remote | `NEXT_PUBLIC_API_BASE_URL=http://example.com npm run build` | PASS (fails fast with the HTTPS error) |
| Tests | `npm test` | PASS (9/9, Vitest) |
| Lockfile | `npm ls --depth=0` | PASS (tree resolves; removed deps gone, `clsx`/`vitest` present) |
| Dev CSP | `curl -I http://localhost:3100/` on `next dev` | PASS (contains `'unsafe-eval'`, `ws:`, `wss:`; production drops them by code inspection) |
| Proxy round-trip | Django `runserver` :8000 + `next dev` :3100, `curl` chains | **FAIL - see F1** |

## Findings

### F1 (blocker) - F-01: the same-origin proxy never reaches Django for trailing-slash endpoints

All API calls in `app/libs/api.ts` use endpoints that end in `/`
(`/user/get_csrf_token/`, `/user/api/v1/auth/login|register|refresh|me/`,
`/user/logout/`, `/api/v1/.../`, `/payment/intents/`). Next.js's default
`trailingSlash: false` (no `trailingSlash` or `skipTrailingSlashRedirect` in
`next.config.mjs`, no middleware) 308-redirects those paths *before* the
`/django/:path*` rewrite is considered:

1. `GET /django/user/get_csrf_token/` -> `308 Location: /django/user/get_csrf_token` (Next)
2. rewrite -> Django `GET /user/get_csrf_token`
3. Django `APPEND_SLASH` -> `301 Location: /user/get_csrf_token/` (relative)
4. browser resolves that against `http://localhost:3000` -> `/user/get_csrf_token/`
   -> Next `308` -> `/user/get_csrf_token` -> **404 HTML**

Reproduced (no browser needed, `curl -L` follows exactly what `fetch` does):

```
$ curl -sS -o /dev/null -w "%{http_code} %{redirect_url}\n" http://localhost:3100/django/user/api/v1/auth/me/
308 http://localhost:3100/django/user/api/v1/auth/me
$ curl -sS -o /dev/null -w "%{http_code} %{redirect_url}\n" http://localhost:3100/django/user/api/v1/auth/me
301 http://localhost:3100/user/api/v1/auth/me/
# final hop of the chain: 404 from the Next app (not-found page)
```

Expected: the proxied request reaches the backend and returns 200/401.
Actual: `requestCsrfToken()` gets the 404 HTML page, `response.ok` is false,
the `csrftoken` cookie was never set, the `getCookie("csrftoken")` fallback
returns null, so `apiFetch` sends **no** `X-CSRFToken` header. The backend
`enforce_csrf` (`user/authentication.py`, used by login, register, logout,
refresh and cookie-authenticated writes) then rejects with 403. Login,
registration and every authenticated API call are broken through the new
proxy.

The backend side is correct and was verified directly (not through the proxy):

```
GET  http://127.0.0.1:8000/user/get_csrf_token/   -> 200 {"csrfToken": ...} + Set-Cookie csrftoken
POST http://127.0.0.1:8000/user/api/v1/auth/refresh/  with X-CSRFToken + cookie -> 401 (view reached)
POST http://127.0.0.1:8000/user/api/v1/auth/refresh/  without header          -> 403 (CSRF rejected)
```

So the token/header name (`X-CSRFToken`, Django's default `HTTP_X_CSRFTOKEN`)
matches; the defect is the proxy path shape, not the CSRF contract.

The fix log already flags "CSRF proxy round-trip: not run in this environment",
and the 9 unit tests mock `fetch` at the client level, so none of them can catch
this. The rewrite needs to preserve the backend path (e.g. keep the trailing
slash in the destination or configure `skipTrailingSlashRedirect` /
`trailingSlash`) and the round-trip needs a real Django check before this is
called fixed.

### F2 (minor, a11y) - FD-02/F-14 mobile nav focus management

`Header.tsx` closes the disclosure on Escape and on link click and sets
`aria-expanded`/`aria-controls`, which is good. But the panel is unmounted
conditionally (`{menuOpen && ...}`): if focus is inside the panel (user tabbed
to a link) and Escape is pressed, the focused element is removed from the DOM
and focus falls to `<body>`; it is not returned to the menu button. Also
`aria-controls="mobile-navigation"` points at an element that does not exist
while collapsed. Expected per the brief's "keyboard path (Escape closes, focus
management)": focus returns to the toggle. Actual: focus is lost.

### F3 (minor, doc accuracy) - F-30 request-count claim

The fix log says an anonymous load is "2 requests (/me, refresh)". On a cold
load it is 3: `/me` -> 401, then `ensureCsrfToken()` fetches
`/user/get_csrf_token/`, then the refresh POST. Not a functional blocker, but
the claim is wrong (and moot while F1 is open).

### F4 (note, not attributable) - out-of-scope files changed in the working tree

`frontend/README.md`, `frontend/Dockerfile`, `frontend/.gitignore` are modified
and `frontend/.env.example` is new, although the fix log says they were not
touched. These look like the concurrent docs/containers/env workstreams
(Dockerfile multi-stage rewrite, README rewrite, `.env.example` un-ignore). I
did not review them and do not attribute them to this fixer, but they mean the
frontend tree diff is not purely this workstream's.

### F5 (note) - test coverage gaps

The 9 tests are meaningful for the API client (DRF error flattening, CSRF
header, 401 -> single-flight refresh -> retry, malformed body, credentials,
content-type, pagination) and the single-flight test does assert exactly one
refresh call for two concurrent 401s. Gaps: no test for the 403 path clearing
the cached CSRF token, refresh failure, or the auth-endpoint exclusion (loop
prevention). They are unit tests with a mocked `fetch`, so they give no
confidence in the actual proxy/CSRF integration - which is where it broke.

## What checked out

- F-02/F-04: CSP is environment-aware (`unsafe-eval`, `ws:`/`wss:` only in dev;
  `img-src`/`connect-src` include the API origin); the URL assertions live in
  `rewrites()`/`headers()`, so lint works with no env while build fails fast
  without one. Verified by execution above.
- F-13/FD-01: `--muted`, `--muted-foreground`, `--destructive`, `--input`,
  `--ring` are defined in `globals.css` and mapped in `tailwind.config.ts`;
  `ring-ring` is used consistently by Button, Input, PropertyCard,
  PropertyDetails and the service card. `--ring: #059669` is ~4:1 on white.
- FD-03/FD-04/FD-05/FD-06/FD-07: global `prefers-reduced-motion` block,
  `future.hoverOnlyWhenSupported: true`, hover scale guarded by
  `(hover: hover) and (pointer: fine)` and disabled under reduced motion,
  `active:scale-*` press feedback with `motion-reduce` counterparts.
- FD-08/FD-13/FD-15/FD-16: 44px header targets, fixed-width auth skeleton,
  pending states (favourite, withdraw, accept/decline), inquiry status is a
  local draft saved by the explicit button instead of a PATCH on change.
- F-08/F-18/F-29/F-48/FD-14/FD-21/FD-30 sample: debounced search with a mount
  guard, contact form opens a prefilled mailto with an inline hint,
  `safeRedirectPath` blocks absolute/protocol-relative `next` values, profile
  preference checkboxes have ids + labels and tabs use `aria-pressed`, login and
  register error banners are focusable with `aria-invalid`/`aria-describedby`,
  confirm-password mismatch is checked on blur.
- Deletions: `grep` over `frontend/app` finds no remaining import of any deleted
  component/module (`Pagination`, `PropertyList`, `filters`, `Buttonsearch`,
  `Cardproperties`, `Input-search`, `ui/PropertyCard`, `ui/alert`,
  `ui/checkbox`, `ui/label`, `ui/select`, `button.css`, `nextauth`,
  `API/register`, `Lib/Api`, `Lib/Utils`, `Property-search`, `Search/page`,
  `login/page`, `login/register`, `propertypage`, `data/properties`,
  `type/property`, `Lusitana`, `Images.d`). The deleted legacy pages were
  redirect-only routes (`redirect("/login")`, `redirect("/properties")`) with no
  remaining links to them and no `redirect(` left anywhere in `app/` - no
  redirect loops.
- `package.json`: removed deps (`next-auth`, `heroicon`, `heroicons`,
  `lib-utils-ts`, `@heroicons/react`) are unimported; added `clsx` (used by
  `libs/utils.ts`) and `vitest` (used by `npm test`); `eslint-config-next` is
  pinned back to `^14.2.23` (resolves 14.2.35); lockfile is consistent.
- Visual verification: the fix log explicitly states no browser/Playwright is
  available and every visual claim is code-level only. No claim of visual
  confirmation was found.

---

# Round 2 (re-verification of F-01, mobile-nav minors, and proxy security)

**Date:** 2026-12-12
**Round-2 verdict:** FAIL - F-01 and the mobile-nav items are fixed, but the
proxy has a cross-origin redirect-following gap and the refresh cookie is never
sent through the `/django` prefix, so silent refresh cannot work in a browser.

## What I ran

- `npx tsc --noEmit` - pass.
- `npm run lint` with no env and with `NEXT_PUBLIC_API_BASE_URL` - pass.
- `NEXT_PUBLIC_API_BASE_URL=https://api.example.invalid npm run build` - pass.
- `npm test` - 11/11 pass (the 2 new tests check `resolveApiUrl` keeps the
  trailing slash and prefixes `/django` in browser mode; `resolveApiUrl` is used
  by all three fetch paths, so they guard the round-1 root cause but do not
  exercise the route handler).
- Django on `:8000` with a temp SQLite DB
  (`DB_NAME=/tmp/opencode/review2.sqlite3`), a test user, and `next dev` on
  `:3200` (3000 was occupied by another app).
- Proxy security probes against a stub backend on `:8000` and a landing
  listener on `:9999`.

CSRF round-trip through the proxy (the round-1 failure):

```
curl -sL -c jar http://localhost:3200/django/user/get_csrf_token/
  -> 200, {"csrfToken": "..."} , jar: localhost csrftoken ...
POST /django/user/api/v1/auth/login/  without X-CSRFToken -> 403 {"detail":"CSRF validation failed."}
POST /django/user/api/v1/auth/login/  with X-CSRFToken    -> 200, auth cookies forwarded
GET  /django/user/api/v1/auth/me/     with jar            -> 200, user JSON
```

## Confirmed fixed

- **F-01**: the 404 chain is gone. `skipTrailingSlashRedirect: true` plus exact
  path forwarding reaches Django, the token endpoint returns the JSON token and
  sets the cookie, and login succeeds with the header (403 without it). App
  pages with and without a trailing slash still return 200 (`/properties`,
  `/properties/`, `/Pages/contact`, `/Pages/contact/`, `/login`, `/login/`).
- **Mobile nav**: Escape now calls `toggleRef.current?.focus()`; `aria-controls`
  is only set while the panel is open; the panel is absolutely positioned, so
  no layout shift. Keyboard path is sound.
- **Request count**: the fix log now says 3 anonymous requests, which matches
  `/me` -> CSRF fetch -> refresh.
- **Round-2 scope**: only `frontend/app/Components/Layouts/Header.tsx`,
  `frontend/app/django/[...path]/route.ts` (new), `frontend/app/libs/api.ts`,
  `frontend/app/libs/api.test.ts`, `frontend/next.config.mjs` and the fix log
  changed; `frontend/tsconfig.tsbuildinfo` is a git-ignored build artifact.

## Findings

### R2-F1 (functional, blocking) - the refresh cookie is never sent through `/django`

The backend scopes the refresh cookie to the refresh endpoint
(`set_auth_cookies`: `path=reverse("api-auth-refresh")` =
`/user/api/v1/auth/refresh/`). Browsers (and curl's RFC 6265 jar) only attach a
cookie when the request path starts with the cookie path. The frontend now calls
`/django/user/api/v1/auth/refresh/`, which does not start with `/user/...`:

```
$ grep realestate_refresh jar
#HttpOnly_localhost  FALSE  /user/api/v1/auth/refresh  ...  realestate_refresh  eyJ...
$ curl -b jar -X POST http://localhost:3200/django/user/api/v1/auth/refresh/
401 {"detail":"Refresh token is required."}
$ curl -b jar -b "realestate_refresh=$REFRESH" -X POST http://localhost:3200/django/user/api/v1/auth/refresh/
200 {"message":"Token refreshed."}
```

Expected: the refresh endpoint receives the cookie the backend set.
Actual: the browser never attaches it. With `ACCESS_TOKEN_LIFETIME` at 5
minutes, the first 401 after expiry triggers `refreshAccessToken()` without the
cookie, it returns 401, and `useAuth` clears the user - the user is logged out
instead of silently refreshed. The proxy forwards cookies correctly; the mount
prefix is what breaks path-scoped cookies. Frontend-side options: mount the
proxy at the backend paths (`/user/:path*`, `/api/:path*`, `/payment/:path*`,
`/order/:path*`) instead of `/django`, or add a dedicated refresh path; the
backend alternative is a refresh cookie with `Path=/`.

### R2-F2 (security) - redirect following is not restricted to the backend origin

The route uses `redirect: "follow"`, so `fetch` follows any `Location`. With a
stub backend returning `302 Location: http://127.0.0.1:9999/landed`,
`GET /django/redirect-me` hit the landing listener and returned its 200 body to
the client. The brief requires following backend-origin redirects only. Django
currently emits only relative redirects, so there is no exploit today, but any
future user-controlled redirect on the backend becomes SSRF through this route.
Use `redirect: "manual"` and re-issue only when the `Location` origin equals
`API_ORIGIN`, or pass 3xx through to the browser.

### R2-F3 (minor) - backend unreachable returns 500, not 502

With nothing listening on `:8000`, `GET /django/user/get_csrf_token/` returns
`HTTP/1.1 500` with an empty body. No stack trace is leaked to the client (the
stack is only in the server log), but the brief asks for a sensible 502. Wrap
the `fetch` in try/catch.

### R2-F4 (minor) - hop-by-hop headers named in `Connection` are not stripped

With `Connection: keep-alive, X-Custom-Hop` and `X-Custom-Hop: hopvalue`, the
stub backend received `x-custom-hop: hopvalue`. RFC 7230 requires a proxy to
remove headers listed in `Connection`; the fixed hop-by-hop list itself is
stripped correctly. `Authorization` is forwarded to the backend (intended for an
API proxy; it never reaches any other origin).

### R2-F5 (minor) - HEAD returns 501

The route exports GET/POST/PUT/PATCH/DELETE/OPTIONS but not HEAD
(`curl -I /django/user/get_csrf_token/` -> 501). The client never uses HEAD; add
`proxy as HEAD` if the proxy is meant to be a general API pass-through.

## Origin/Referer rewrite analysis (no exploit found)

The proxy rewrites `Origin` to the backend origin, so Django's origin check can
no longer distinguish a cross-site request that comes through the proxy.
Concrete cross-site attempt: an attacker page POSTs to
`http://<next-origin>/django/user/api/v1/auth/login/`. The auth and CSRF cookies
are `SameSite=Lax` (`AUTH_COOKIE_SAMESITE`/`CSRF_COOKIE_SAMESITE`), so a
cross-site POST carries no cookies; and even if they were sent, the attacker
cannot read the victim's double-submit CSRF token (cookies are per-origin and
the token endpoint is unreadable cross-origin). The token check remains the
primary defense, so this weakens defense-in-depth only - no CSRF bypass was
found. Separately, client-supplied `X-Forwarded-*` headers are forwarded
unchanged; Django ignores `X-Forwarded-Host` (`USE_X_FORWARDED_HOST` unset) but
trusts `X-Forwarded-Proto` via `SECURE_PROXY_SSL_HEADER` - pre-existing with the
rewrite approach, not introduced here.
