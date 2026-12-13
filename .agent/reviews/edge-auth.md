# Edge review: authentication, authorization and session handling

Adversarial probe of the Nyumba API (Django 6.1 + DRF, cookie JWT auth), run
2026-12-13/14 against throwaway SQLite databases under `/tmp/opencode`. Source
was read-only; this report is the only repository file written.

## Scope and harness

- Read first: `AGENTS.md`, `user/authentication.py`, `user/views.py`,
  `user/urls.py`, `listing/permissions.py`, `payment/views.py`, plus the
  models/serializers/settings they depend on.
- Standalone scripts (`DJANGO_SETTINGS_MODULE=main.settings`, `django.setup()`,
  `call_command("migrate")`, `APIClient`), never the repo database:
  `/tmp/opencode/edge_auth_1.py` (registration/login, CSRF, JWT),
  `edge_auth_2.py` (IDOR/roles), `edge_auth_3.py` (DEBUG=False cookie/admin
  probe on a second DB), `edge_auth_4.py` (throttling), `edge_auth_5.py`
  (email case, recovery flows), `edge_auth_6.py` (Origin/Referer),
  `edge_auth_7.py` (stale-cookie blast radius).
- 212 checks total. Two users in different roles, a staff user, two approved
  providers, one provider application, listings, offers, inquiries,
  notifications, favorites, payment intents, payments, transactions and a
  device.
- No 500 responses were observed and no cross-user data leak was found.

## Summary

| ID | Severity | Area | Finding |
| --- | --- | --- | --- |
| EA-01 | Low | Session | Access JWT stays valid after logout (up to its 5-minute lifetime) |
| EA-02 | Low | Session | An invalid/expired access cookie makes login, refresh, register, logout and even public reads return 401 |
| EA-03 | Low | Identity | Email local-part is case-sensitive while the domain is normalized: one mailbox can hold several accounts and a user can fail to log in |
| EA-04 | Medium | Account security | No password reset, e-mail verification or change-password flow exists |
| EA-05 | Low | Registration | No maximum password length: a 10,000-character password is accepted |
| EA-06 | Low | Throttling | The `payment` scoped throttle is shared by reads and writes, so five GETs block payment creation for a minute |

Observations without a finding ID are listed at the end.

---

## EA-01 · Low · Access token is not revoked by logout

**Endpoint:** `POST /user/logout/` then `GET /user/api/v1/auth/me/`

**Reproduction**

```python
client = APIClient(enforce_csrf_checks=True); login(client, "alice@example.com")
access = client.cookies["realestate_access"].value
client.post("/user/logout/", HTTP_X_CSRFTOKEN=...)     # 200, blacklists refresh only
client.cookies["realestate_access"] = access
client.get("/user/api/v1/auth/me/")                     # 200, alice's profile
```

**Expected:** 401 after logout. **Actual:** 200 with the full profile.
**Impact:** A copied or stolen access token keeps working for up to five
minutes after the user logs out; logout only blacklists the refresh token.

## EA-02 · Low · A stale access cookie locks the auth endpoints

**Endpoint:** every DRF endpoint while an invalid/expired access cookie is
present - `POST /user/api/v1/auth/login/`, `POST /user/api/v1/auth/refresh/`,
`POST /user/api/v1/auth/register/`, `POST /user/logout/`, `GET /api/v1/listings/`.

**Reproduction**

```python
expired = AccessToken.for_user(alice); expired.set_exp(from_time=now - 1h, lifetime=5m)
client.cookies["realestate_access"] = str(expired)
client.post("/user/api/v1/auth/login/", valid_credentials, HTTP_X_CSRFTOKEN=csrf)
```

**Expected:** the bad cookie is ignored (anonymous) and login/refresh/public
reads proceed. **Actual:** all five return 401
`{"detail": "Given token not valid for any token type", ...}`. The refresh
endpoint is blocked too, so the client cannot recover by refreshing.
**Impact:** A stale, corrupted or attacker-planted access cookie locks the
browser out of login, refresh and logout until the cookie expires or is
cleared; the public catalogue is also unreachable while it is present.

## EA-03 · Low · Email case is handled inconsistently

**Endpoint:** `POST /user/api/v1/auth/register/`, `POST /user/api/v1/auth/login/`

**Reproduction**

```text
create user with email "Case@example.com"
login "Case@example.com"            -> 200
login "case@example.com"            -> 400 Invalid email or password
register "case@example.com"         -> 201   (second account, same mailbox)
register "upper@EXAMPLE.COM"        -> 201, stored as "upper@example.com"
login "upper@EXAMPLE.COM"          -> 400   (the spelling the user typed at signup)
```

**Expected:** one account per mailbox, and login accepts the address the way
it was typed at registration (case-insensitive, as e-mail domains are).
**Actual:** `normalize_email` lowercases only the domain at registration,
while `authenticate()` matches the stored string exactly. **Impact:** Duplicate
accounts share one mailbox (confusing notifications and any future
password recovery), and users who capitalize the domain at login are locked
out even though registration normalized it.

## EA-04 · Medium · No account recovery or e-mail verification

**Endpoint:** absent - `/user/password-reset/`, `/user/api/v1/auth/password-reset/`,
`/user/api/v1/auth/verify-email/`, `/user/verify/` all return 404; registration
sends no e-mail (`mail.outbox` empty); there is no change-password endpoint.

**Expected:** a password-reset flow and proof that a registered e-mail belongs
to the registrant. **Actual:** neither exists. **Impact:** Anyone can register
a victim's e-mail address and permanently block that victim from signing up
(there is no verification and no recovery), and a user who forgets a password
has no way back in; combined with EA-03's case handling this is easy to hit.

## EA-05 · Low · Unlimited password length

**Endpoint:** `POST /user/api/v1/auth/register/`

**Reproduction:** register with `password = "A1!" + "x" * 9997`.
**Expected:** 400 (sane upper bound). **Actual:** 201. **Impact:** Minor
resource-abuse/robustness gap; every login then hashes the full 10 KB input.

## EA-06 · Low · Payment throttle shared between reads and writes

**Endpoint:** `GET`/`POST /payment/intents/` (`throttle_scope = "payment"`,
5/minute).

**Reproduction:** authenticated user issues five `GET /payment/intents/`
(200 each); the sixth request, `GET` or `POST`, returns 429
`{"detail": "Request was throttled. Expected available in 59 seconds."}`.

**Expected:** reads do not consume the write budget used for creating a
payment. **Actual:** both share one scope. **Impact:** A user browsing their
payment intents five times cannot start a payment for a minute. (The provider
application view already separates reads from writes correctly.)

---

## Held up (attacks correctly blocked)

Registration / login
- Duplicate e-mail and duplicate username rejected (400, field errors).
- Privileged fields in the registration body (`is_staff`, `is_superuser`,
  `user_type`, `provider_status`) are ignored; the user is created as
  `customer`/`none`/not staff.
- Short, common and e-mail-equal passwords rejected; missing fields and wrong
  types rejected; unicode local-part e-mail rejected.
- Inactive user login returns the same generic error; unknown e-mail and wrong
  password produce identical messages and near-identical timing (Argon2 dummy
  hash: 167 ms vs 149 ms median), so no enumeration oracle.
- Login body contains no token; registration response omits the password.

CSRF (cookie-authenticated unsafe requests)
- No token, forged token, token from another session, cross-origin `Origin`,
  `Origin: null` and (over HTTPS) cross-origin `Referer` are all rejected 403.
- Tokenless requests are blocked on login, register, refresh, logout, provider
  applications, payment intents and notifications-read.
- Only the intended endpoints are exempt: the retired `/api/token/` (always
  410), the M-Pesa callback (provider-token auth, no user session) and safe GET
  bootstrap views. The CSRF cookie is JS-readable, `SameSite=Lax`, and
  `Secure` in production.

JWT / session
- Tampered payload, `alg: none`, token signed with another key, expired access,
  expired refresh, refresh replay after rotation, blacklisted refresh after
  logout, access-as-refresh and refresh-as-access all return 401.
- Deactivated user's access token, token for a nonexistent user, and a
  correctly signed token without `exp` all return 401; refresh for a
  deactivated user is rejected.
- Cookie swap between two users behaves per JWT semantics (access identity
  first, then refresh owner) - no bypass.

Production cookie/settings probe (DEBUG=False, HTTPS)
- Access/session/CSRF cookies get the `__Host-` prefix when Secure;
  `HttpOnly`, `Secure`, `SameSite=Lax`, no `Domain`, `Path=/`, max-age equal to
  the token lifetimes; refresh cookie is path-scoped to
  `/user/api/v1/auth/refresh/` and is deleted at the same path on logout.
- Plain HTTP is redirected to HTTPS (301) by default in production.
- Admin network restriction: allowed CIDR reaches `/admin/`, outside CIDR is
  403, IPv4-mapped IPv6 is unwrapped, unparsable `REMOTE_ADDR` fails closed,
  `X-Forwarded-For` cannot spoof the address, an all-invalid allow-list fails
  closed, an IPv6 allow-list works, and an empty list disables the check.

IDOR / object authorization (70 checks, all held)
- Offers: seeker list/detail/withdraw scoped; another provider gets 404;
  customers/seekers get 403 on provider routes; staff can review.
- Inquiries: seeker list scoped, provider update 404 for a non-owner provider,
  403 for a customer, self-inquiry on own listing blocked.
- Notifications: detail/delete 404 for another user, list scoped, mark-all-read
  only affects own rows.
- Favorites: another user's favorite cannot be deleted (404) and survives;
  favorite lists are per user.
- Listings: customer and other provider get 403 on PATCH/DELETE; owner edit is
  forced back to `pending_review`; non-staff moderation 403, staff 200; pending
  listings invisible to anonymous/customers/other providers; a listing with a
  payment intent cannot be deleted (409); provider workspace is owner-scoped
  (staff sees all).
- Payment: intent list/cancel, payment list and transaction list are all
  per user; paying for another user's accepted offer is 404; `Idempotency-Key`
  is required and is per user.
- Devices: token hijack between users fails with a generic 400; re-registering
  one's own token is idempotent.
- Provider applications: list is per user (staff sees all); self-approval and
  provider approval are 403; only staff approval promotes the account.

Role escalation
- Seeker cannot reach provider workspaces (403) and cannot create listings;
  promoted provider can; only staff can moderate or review applications.

Throttling
- Login 5/min, register 10/hour, refresh 30/min, provider application 3/day and
  the global anonymous 60/min all return 429 with the DRF `detail` envelope and
  `Retry-After`; keyed per IP for anonymous and per user for authenticated
  clients; an unrelated endpoint is not starved; provider-application GETs do
  not consume the 3/day write budget.

## Observations (no finding)

- `ADMIN_ALLOWED_NETWORKS` is opt-in: with the default empty value `/admin/`
  is reachable from anywhere, and the Django admin login has no rate limit.
  This is documented in `docs/deployment.md`; recommend setting it (and the
  reverse-proxy limit) in production.
- API schema and Swagger UI (`/api/schema/`, `/api/docs/`) are anonymous in
  production - documentation exposure only.
- Refresh-token reuse detection does not revoke the rotated successor: a thief
  who refreshes first keeps the new token while the victim's replay is 401
  (SimpleJWT default; rotation + blacklist still limits the window).
- Bearer-header authentication intentionally skips CSRF (the token is not
  sent automatically by browsers), which is only abusable after token theft.
- On plain HTTP, Django does not enforce a cross-origin `Referer` (it still
  requires the CSRF token); over HTTPS it does (verified 403). Production
  redirects to HTTPS, so there is no action.
- `/admin` without the trailing slash returns 301 before the network
  restriction; the followed `/admin/` request is correctly 403.
