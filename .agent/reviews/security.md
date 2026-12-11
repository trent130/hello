# Security audit

**Repo:** `/home/desterio/Documents/projects/hello` · **Auditor:** security subagent · **Date:** 2026-12-12
**Scope:** Django 5.2 + DRF backend (`main/`, `user/`, `listing/`, `order/`, `payment/`, `core/`), settings/env/container configuration, tracked-file and git-history secret scan, dependency audit. Frontend is out of scope except where it intersects CSRF/cookie design.
**Mode:** report-only. No repository source was edited. Probes ran against a throwaway SQLite DB at `/tmp/opencode/sec_probe.sqlite3`; scripts live in `/tmp/opencode/`.

**Environment:** Linux, Python 3.14.0 (`.venv`), Django 5.2.16, DRF 3.15.2, SimpleJWT 5.5.1, Pillow 12.3.0. Audit tooling installed into `.venv` only (`uv pip install --python .venv/bin/python pip-audit bandit` → pip-audit 2.10.1, bandit 1.9.4).

## Commands run

```bash
# Deploy checks (production-like env)
DEBUG=False SECRET_KEY=<50+ random chars> ALLOWED_HOSTS=example.com \
  CACHE_URL=redis://localhost:6379/0 PAYMENT_PROVIDER=disabled \
  .venv/bin/python manage.py check --deploy
DEBUG=False SECRET_KEY=<same> ALLOWED_HOSTS=example.com CACHE_URL=redis://localhost:6379/0 \
  PAYMENT_PROVIDER=mpesa .venv/bin/python manage.py check
DEBUG=False SECRET_KEY=<same> ALLOWED_HOSTS=example.com CACHE_URL= \
  .venv/bin/python manage.py check
DEBUG=False SECRET_KEY=short ...                # settings validation probe
DEBUG=False CACHE_URL=not-a-url ...             # settings validation probe

# Dependency audit
.venv/bin/pip-audit -r requirements.txt         # exit 1, 79 advisories / 7 packages
.venv/bin/pip-audit --local                     # identical result

# Static analysis
.venv/bin/bandit -r . -x ./.venv,./frontend/node_modules,./.git,./media,./staticfiles -f txt

# Secret scan: custom script over `git ls-files` + `git log -p -20` + full-history grep
# for AKIA keys, PEM private-key blocks, gh*_/xox*/sk_live_/AIza tokens, DB URLs with
# passwords, and secret/password/api-key assignments (values masked).

# Baseline tests
SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py test   # 50 tests, 2 failures

# Probes (temp DB): /tmp/opencode/security_probe.py, /tmp/opencode/security_probe2.py
rm -f /tmp/opencode/sec_probe.sqlite3 && DB_NAME=/tmp/opencode/sec_probe.sqlite3 \
  .venv/bin/python manage.py migrate
DB_NAME=/tmp/opencode/sec_probe.sqlite3 ALLOWED_HOSTS=testserver,localhost \
  .venv/bin/python /tmp/opencode/security_probe.py
```

---

# Tooling results

## 1. `check --deploy`

With a production-like environment and `PAYMENT_PROVIDER=disabled`:

```
System check identified some issues:

WARNINGS:
?: (security.W005) You have not set the SECURE_HSTS_INCLUDE_SUBDOMAINS setting to True. ...
?: (security.W021) You have not set the SECURE_HSTS_PRELOAD setting to True. ...

System check identified 2 issues (0 silenced).
```

A third warning appears only when the secret key is shorter than 50 characters (the first run used a 48-char key):

```
?: (security.W009) Your SECRET_KEY has less than 50 characters ... Please generate a long and random value ...
```

With `PAYMENT_PROVIDER=mpesa` and no M-Pesa variables, `manage.py check` **fails closed** (exit 1) as designed:

```
SystemCheckError: System check identified some issues:

ERRORS:
?: (payment.E001) MPESA_CALLBACK_BASE_URL must be configured when M-Pesa payments are enabled.
?: (payment.E003) M-Pesa configuration is incomplete: MPESA_CONSUMER_KEY, MPESA_CONSUMER_SECRET,
    MPESA_ENVIRONMENT, MPESA_PASSKEY, MPESA_SHORTCODE.
```

With all M-Pesa variables set, only `W005`/`W021` remain. `payment.E006` also fires when `MPESA_CALLBACK_TTL_SECONDS=0`. **`core.E001` never fires** even with `DEBUG=False` and `CACHE_URL` empty (confirmed with `run_checks()` directly) - see S-08.

## 2. `pip-audit` (79 advisories, 7 packages, exit code 1)

`-r requirements.txt` and `--local` produce the same set. Direct = declared in `requirements.txt`.

| Package | Installed | Direct? | Unique advisory IDs | Fixed in |
|---|---|---|---|---|
| Django | 5.2.16 | yes | PYSEC-2026-3717 (CVE-2026-15830), PYSEC-2026-4035 (CVE-2026-15307) | 5.2.17 |
| djangorestframework | 3.15.2 | yes | CVE-2026-114136, CVE-2026-114137, CVE-2026-114138, PYSEC-2026-3827, PYSEC-2026-3828 | 3.18.2 |
| Pillow | 12.3.0 | yes | CVE-2026-112390, CVE-2026-112391, CVE-2026-112393, CVE-2026-112395, CVE-2026-112399, CVE-2026-112400, CVE-2026-112401, CVE-2026-112404, CVE-2026-112406, CVE-2026-112891, CVE-2026-112892, CVE-2026-112893, CVE-2026-112894, CVE-2026-112895, CVE-2026-112897, CVE-2026-112899, CVE-2026-112900, CVE-2026-128066, CVE-2026-128067, CVE-2026-96638, CVE-2026-96640, CVE-2026-96778, GHSA-78g4-xqwv-q3g8, PYSEC-2026-4326, PYSEC-2026-4327, PYSEC-2026-4328, PYSEC-2026-4329, PYSEC-2026-4330, PYSEC-2026-4331, PYSEC-2026-4332, PYSEC-2026-4333, PYSEC-2026-4334, PYSEC-2026-4335, PYSEC-2026-4336, PYSEC-2026-4337, PYSEC-2026-4338, PYSEC-2026-4339, PYSEC-2026-4340, PYSEC-2026-4341, PYSEC-2026-4342, PYSEC-2026-4343, PYSEC-2026-4363 | 13.0.0 |
| PyJWT | 2.13.0 | yes | GHSA-pxh4-856f-4h89, PYSEC-2026-4140, PYSEC-2026-4141, PYSEC-2026-4142, PYSEC-2026-4143, PYSEC-2026-4144, PYSEC-2026-4145, PYSEC-2026-4146, PYSEC-2026-4147, PYSEC-2026-4148, PYSEC-2026-4149, PYSEC-2026-4150, PYSEC-2026-4151, PYSEC-2026-4152, PYSEC-2026-4183 | 2.15.0 |
| urllib3 | 2.7.0 | yes (also via requests) | PYSEC-2026-4175, PYSEC-2026-4176, PYSEC-2026-4177 | 2.8.0 |
| sqlparse | 0.5.4 | yes (also via Django) | PYSEC-2026-3696, PYSEC-2026-3697, PYSEC-2026-3698, PYSEC-2026-3699, PYSEC-2026-3923 | 0.6.0 |
| certifi | 2024.8.30 | no (via requests) | PYSEC-2026-4320 (GHSA-6q48-6c7w-9gw2) | 2026.10.18 |

Most relevant to this codebase (see S-01): DRF request-body/Accept-header DoS (`CVE-2026-114136`, `CVE-2026-114138`, `PYSEC-2026-3827`), and Pillow's decoder memory-safety/DoS bugs, reachable through the image-upload endpoint. `.github/workflows/quality.yml:22-25` runs `pip-audit`, so CI is red until dependencies are upgraded.

## 3. `bandit` (19 findings: 0 high, 0 medium, 19 low; 4,690 LOC scanned)

| # | Rule | Location | What | Verdict |
|---|---|---|---|---|
| 1 | B311 (low/high conf) | `listing/models.py:13` | `random.choices` for slug generation | **True positive, low impact** - slugs are not used as capabilities (every slug lookup is user-scoped); see S-21 |
| 2-8 | B106 | `listing/tests.py:17,29,116,214,277,280,284` | hardcoded `password` in test fixtures | **False positive** - test data |
| 9-10 | B106 | `order/tests.py:13,42` | hardcoded `password` in test fixtures | **False positive** |
| 11-12 | B106 | `payment/tests.py:21,127` | hardcoded `password123` in test fixtures | **False positive** |
| 13 | B105 | `payment/tests.py:156` | `MPESA_CONSUMER_SECRET: "consumer-secret"` mock | **False positive** - mock value |
| 14 | B105 | `payment/tests.py:165` | `{"access_token": "access-token"}` mock | **False positive** - mock value |
| 15 | B106 | `user/tests.py:14,104,109` | hardcoded `password123` in test fixtures | **False positive** |
| 16-17 | B105 | `user/tests.py:23,154` | hardcoded login password in test requests | **False positive** |

No `B608` (SQL injection), `B307` (eval), `B602` (subprocess), `B301` (pickle) or `B104` (hardcoded bind) findings.

## 4. Secret scan

**Method:** `git ls-files` (186 tracked files) fed to a pattern scanner for AWS keys (`AKIA…`), PEM private-key blocks, GitHub/Slack/Stripe/Google token prefixes, JWT-shaped strings, DB/Redis URLs with passwords, and generic `secret|password|api_key|token|consumer_secret|passkey` assignments; then `git log -p -20` and a full `git log --all -p` (73.5 MB) grep for the high-signal patterns. Values are masked in all output.

**Results:**
- No tracked `.env`, key, credential or certificate file. `.env.example` is the only environment file ever tracked (confirmed with `git log --diff-filter=A` over all history).
- No high-signal secret in any tracked file or anywhere in git history (0 matches for key/token/private-key patterns across the full history).
- Only matches were test-fixture passwords: `listing/tests.py`, `order/tests.py`, `payment/tests.py`, `user/tests.py` (e.g. `pa***`, `pass…23`). These are not credentials.
- Working tree has no `.env`; `db.sqlite3`, `media/`, `staticfiles/` and `.venv` are untracked/ignored.

**Verdict:** clean. No secret rotation required.

---

# Endpoint / serializer inventory

## Views (50 routed or defined)

Legend: **OK** = auth + object scoping correct; **issue** = see finding.

| App | View | Permission | Tenant scoping | Verdict |
|---|---|---|---|---|
| user | `ChangeUserTypeView` | IsAuthenticated | `get_object` = request.user | OK (unrouted) |
| user | `ProviderApplicationCreateView` | IsAuthenticated | list filtered by user; create forces user | OK, throttle issue S-11 |
| user | `ProviderApplicationReviewView` | IsAdminUser | n/a | OK |
| user | `UserRegistrationView` | AllowAny + CSRF | n/a | OK (S-19 enumeration) |
| user | `UserLoginView` | AllowAny + CSRF | n/a | OK |
| user | `AgentProfileView` / `ClientProfileView` / `OwnerProfileView` | IsAuthenticated | `.get(<fk>=request.user)` | OK (500 on duplicates = B-08) |
| user | `TenantProfileView` | IsAuthenticated | get_or_create for self | OK (write on GET = B-26) |
| user | `AppointmentView` | IsAuthenticated | n/a | No HTTP methods (B-12) |
| user | `check_authentification` | AllowAny | self only | OK |
| user | `logout_view` | AllowAny + CSRF | own refresh cookie | OK (cookie names S-10) |
| user | `CookieTokenRefreshView` | AllowAny + CSRF | own refresh cookie | OK |
| user | `auth_me` | IsAuthenticated | self | OK |
| user | `deprecated_token_endpoint` | AllowAny | n/a | OK (410) |
| user | `VerificationView` | IsAuthenticated | token filtered by user | OK (serializer S-16) |
| user | `get_csrf_token` | AllowAny | n/a | OK |
| listing | `PropertyListCreateView` | CanManageListings | GET public published; POST provider | PII S-02 |
| listing | `ProviderPropertyListCreateView` | IsApprovedProvider | own listings (staff all) | OK |
| listing | `PropertyDetailView` | CanManageListings | published public, own/staff drafts | Delete S-04 |
| listing | `PropertyModerationView` | IsStaff | n/a | OK |
| listing | `FavoriteToggleView` / `FavoriteListView` | IsAuthenticated | own favorites | OK |
| listing | `InquiryCreateView` | IsAuthenticated | self seeker; published property | OK |
| listing | `SeekerInquiryListView` | IsAuthenticated | own inquiries | OK |
| listing | `ProviderInquiryListView` / `ProviderInquiryUpdateView` | IsApprovedProvider | property owner only | OK |
| listing | `PropertyOfferCreateView` | IsAuthenticated | self seeker; no self-offer | OK |
| listing | `SeekerOfferListView` / `SeekerOfferWithdrawView` | IsAuthenticated | own offers | OK |
| listing | `ProviderOfferListView` / `ProviderOfferUpdateView` | IsApprovedProvider | provider only | OK |
| listing | `NotificationListView` / `MarkAllAsReadView` | IsAuthenticated | own notifications | OK |
| listing | `NotificationAPIView` | IsAuthenticated | manual check | 403 leak S-14 |
| listing | `CreateDeviceAPIView` | IsAuthenticated | user forced | S-22 |
| order | `CartDetailView` / `CartAddItemView` | IsAuthenticated | own cart | S-15 |
| order | `CartUpdateItemView` / `CartDeleteItemView` | IsAuthenticated | `cart__user` | OK (broken URL = B-07) |
| order | `CheckoutView` | IsAuthenticated | own cart/order | OK (bugs B-03/B-11) |
| order | `OrderView` / `OrderDetailView` / `CancelOrderView` / `OrderItemListView` / `OrderItemDetailView` | IsAuthenticated | `user`/`order__user` | OK (broken URL = B-07) |
| payment | `PaymentIntentView` | IsAuthenticated | own intents + offer ownership | OK (lifecycle S-03) |
| payment | `PaymentView` / `TransactionView` | IsAuthenticated | own payments/transactions | OK |
| payment | `mpesa_callback` | AllowAny + URL capability token | token-scoped intent | S-03/S-05/S-06 |

## Serializers (29)

| App | Serializer | Writable surface | Verdict |
|---|---|---|---|
| user | `CustomUserSerializer` | username, names, email, password; `user_type`/`provider_status`/`id` read-only | OK (proven: extra `is_staff`/`is_superuser` ignored) |
| user | `ProviderApplicationSerializer` | requested_type, org, phone, message; status/review fields/user read-only | OK (proven) |
| user | `LoginSerializer` | email, password | OK |
| user | `ChangeUserTypeSerializer` | `new_user_type` choice | OK |
| user | `VerificationSerializer` | **status, expires, user writable** | S-16 (latent) |
| user | `OwnerSerializer` | phone_number writable; nested in public PropertySerializer | S-02 (phone leak) |
| user | `AgentSerializer` / `ClientSerializer` / `TenantSerializer` | FK/M2M/`has_paid`/email/phone/lease writable | Latent only (read-only views); note in S-17 |
| user | `AppointmentSerializer` | user read-only; rest writable | Unused (B-09/B-12) |
| listing | `PropertySerializer` | listing fields + nested images/features; moderation/owners/is_featured/created_by read-only | OK (proven) |
| listing | `ImageSerializer` | image, alt, cover, order | OK validation (S-20 bomb) |
| listing | `InquirySerializer` / `PropertyOfferSerializer` | seeker fields read-only, status read-only | OK |
| listing | `InquiryStatusSerializer` / `PropertyOfferStatusSerializer` | intended provider fields | OK |
| listing | `FavoriteSerializer`, `Notification*Serializer`, `FCMDeviceSerializer` | device fields; user read-only | OK |
| order | `CartItemSerializer` | **property = all Properties**, quantity | S-15 |
| order | `OrderItemSerializer` / `OrderSerializer` / `CartSerializer` | read-only outputs | OK |
| payment | `PaymentIntentSerializer` | offer (accepted only), phone; amount/currency/status read-only | OK |
| payment | `TransactionSerializer` | **payment = all Payments** | S-17 (latent) |
| payment | `PaymentSerializer` / `PaymentSummarySerializer` | price/mode/description writable | Latent only |

Admin: every model is registered (user 5, listing 8, order 4, payment 3 admins/registrations); `/admin/` is exposed and staff-gated. `CustomUserAdmin` is a plain `ModelAdmin` (S-07).

---

# Findings

## Critical

None. No unauthenticated auth bypass, RCE, SQL injection, XSS sink or object-level IDOR was found or proven.

## High

### S-01 · High · 79 known vulnerabilities in the production dependency set
**File:** `requirements.txt:1-33`
**Category:** Supply chain / vulnerable dependencies
**Exploit scenario:** An unauthenticated attacker sends a crafted `Accept` header (quadratic parsing) or a JSON body with a compression codec in the `Content-Type` charset to any DRF endpoint - including `/user/api/v1/auth/login/`, `/user/api/v1/auth/register/` and the M-Pesa callback - to exhaust worker CPU/memory (DRF CVE-2026-114136/-114138, PYSEC-2026-3827); a provider uploading a crafted image reaches Pillow's 42 decoder memory-safety/DoS advisories.
**Evidence:** pip-audit table above (79 advisories, 7 packages, exit 1). DRF advisory summaries: "unauth attacker can defeat DATA_UPLOAD_MAX_MEMORY_SIZE … 108-byte body produces a 50,331,648-character value", "content negotiation parses each Accept token several times … quadratic time". Pillow advisories include heap buffer overflows in TIFF/JPEG/BMP decoders and quadratic GIF/PDF parsing. CI runs `pip-audit -r requirements.txt` at `.github/workflows/quality.yml:22-25`, so the pipeline is currently red.
**Proven** (pip-audit).
**Fix:** bump `Django>=5.2.17`, `djangorestframework>=3.18.2`, `Pillow>=13.0.0`, `PyJWT>=2.15.0`, `urllib3>=2.8.0`, `sqlparse>=0.6.0`, `certifi>=2026.10.18`; pin all and add Dependabot. Re-run the suite after the DRF/Django bumps.
**Effort:** small (dependency update + regression run).

### S-03 · High · A successful M-Pesa payment can be silently dropped and the offer locked out of retries
**File:** `payment/views.py:144-149`, `payment/views.py:245-247`, `payment/views.py:270-272`, `payment/models.py:68-78`
**Category:** Payment integrity / state confusion
**Exploit scenario:** A customer pays via STK push but the callback arrives after `callback_expires_at` (or during a provider outage): the callback is rejected with 400/503 while the intent stays `processing`; the partial unique constraint `one_active_payment_intent_per_offer` then blocks any new intent for that offer, so the money left the customer's account but no `Payment`/`Transaction` is ever recorded and the customer cannot retry.
**Evidence (probe):**
```
10e callback after TTL: (400, {'ResultCode': 1, 'ResultDesc': 'Callback expired'}, 'intent_status=processing')
10f callback while PAYMENT_PROVIDER=disabled: (503, {... 'Payment provider is disabled'}, 'intent_status=processing')
```
No sweep, reconciliation command or cancel endpoint exists (`PaymentIntent.STATUS_CHOICES` includes `cancelled`, never used).
**Proven.**
**Fix:** expire stale intents before the active-intent lookup; do not reject a genuine success callback on TTL alone (the token + checkout/merchant IDs + `confirm()` already authenticate it); add a `reconcile_payment_intents` management command and an owner cancel endpoint.
**Effort:** medium.

### S-04 · High · Deleting a listing cascade-deletes its `Payment` and `Transaction` records
**File:** `payment/models.py:107-111` (`Payment.property_paid_for = CASCADE`), `listing/views.py:85-108`
**Category:** Data integrity / audit-trail destruction
**Exploit scenario:** A provider (or staff) deletes one of their listings; every payment and transaction tied to it vanishes irreversibly, destroying financial evidence - or, if a `PaymentIntent` exists, the delete raises an unhandled `ProtectedError` (500).
**Evidence (probe):**
```
payment survives property delete: False
transaction survives property delete: False
```
**Proven.**
**Fix:** `PROTECT` (or `SET_NULL`) on `Payment.property_paid_for`; map `ProtectedError` to 409 in `PropertyDetailView.destroy`.
**Effort:** small.

## Medium

### S-02 · Medium · Owner phone numbers are exposed anonymously in every listing payload
**File:** `listing/serializers.py:52` → `user/serializers.py:10-20` (`OwnerSerializer.phone_number`), `listing/views.py:37-56`
**Category:** PII disclosure
**Exploit scenario:** An unauthenticated scraper pages through `GET /api/v1/listings/` and harvests every property owner's phone number together with the property title, then uses it for spam/phishing/SIM-swap pretexting.
**Evidence (probe, anonymous):**
```
1a anon listings status: 200
1b owners payload exposed anonymously:
   [{'id': 1, 'properties': 1, 'property_details': 'Published Home', 'phone_number': '+254712345678'}]
```
The `user` field in `OwnerSerializer` is silently dropped (no `Owner.user` attribute), so only the phone leaks - not the email. Cross-ref B-15 (verified; email is *not* leaked).
**Proven.**
**Fix:** remove `phone_number` from the public serializer, or mask it and expose it only via an authenticated contact endpoint.
**Effort:** small.

### S-05 · Medium · Safaricom `confirm()` HTTP call runs while a DB transaction and row lock are held
**File:** `payment/views.py:236` (`transaction.atomic()`), `:238` (`select_for_update`), `:275` (`get_payment_gateway().confirm(intent)`)
**Category:** Resource exhaustion / DoS
**Exploit scenario:** A burst of callbacks (or an M-Pesa incident) holds the intent row lock and a DB connection for up to ~20 s each (5 s connect + 15 s read); on SQLite this serializes all writes, and on Postgres it exhausts workers/connections.
**Evidence:** code excerpt - the network call is inside the `with transaction.atomic():` block that started at line 236 and after `select_for_update()` at 238. `MPESA_REQUEST_TIMEOUT_SECONDS` defaults to 15.
**Code-inspection.**
**Fix:** read the identifiers, call `confirm()` outside any transaction, then re-open an atomic block, re-lock, re-check status and apply the result.
**Effort:** medium.

### S-06 · Medium · M-Pesa callback throttle is IP-keyed and returns a non-M-Pesa 429 body
**File:** `payment/throttles.py:4-5`, `main/settings.py:132` (`payment_callback: 60/minute`), `payment/views.py:216-220`
**Category:** DoS / availability of the payment channel
**Exploit scenario:** All Safaricom callbacks arrive from a few IPs (or one proxy IP, since `NUM_PROXIES` is not configured), so 60 callbacks/minute across all customers throttles legitimate payments during a burst, and the 429 body (`{"detail": ...}`) is not the `{"ResultCode": ...}` shape M-Pesa expects.
**Evidence (probe):** 60 requests from one IP return 404, the 61st returns:
```
11 callback throttle statuses: {'first_60': [404], '61st': 429,
   '61st_body': {'detail': 'Request was throttled. Expected available in 60 seconds.'}}
```
**Proven** (429 body); IP keying is code-inspection.
**Fix:** raise/remove the IP rate for valid callbacks (the URL token already limits abuse), key invalid-token probes separately, return an M-Pesa-shaped 429, and document `NUM_PROXIES`.
**Effort:** small.

### S-07 · Medium · Admin lets staff edit the password hash as plain text
**File:** `user/admin.py:4-8`, `user/admin.py:33`
**Category:** Auth/admin hardening
**Exploit scenario:** A staff member edits a user in `/admin/` and types a new password into the hash text box; the raw string is stored, locking the user out (and silently disabling the password validators).
**Evidence (probe):**
```
14a admin password field class: CharField
14b admin password field disabled: False
14c admin password initial is hash: pbkdf2_sha25…
```
**Proven.**
**Fix:** subclass `django.contrib.auth.admin.UserAdmin` (with custom forms), so the field is `ReadOnlyPasswordHashField` and passwords are changed via the standard form.
**Effort:** small.

### S-08 · Medium · The cache check is dead, so production throttling silently degrades to per-process memory
**File:** `core/checks.py:1-15`, `core/apps.py:1-6`, `main/settings.py:230-247`
**Category:** Misconfiguration / brute-force protection
**Exploit scenario:** With `DEBUG=False` and no `CACHE_URL`, each Gunicorn worker gets its own `LocMemCache`, multiplying every throttle limit by the worker count (login 5/min becomes 15/min with 3 workers) and making rate limits ineffective against distributed password guessing.
**Evidence:** `run_checks()` with `DEBUG=False CACHE_URL=` returns no `core.E001` because `CoreConfig` never imports `core.checks` (`payment/apps.py` does it correctly; `core/apps.py` has no `ready()`).
**Proven.**
**Fix:** add `ready()` importing checks (and set `CACHE_URL` in the Docker build/run env so the check passes).
**Effort:** small.

### S-09 · Medium · Proxy/TLS defaults break secure-cookie + SSL-redirect deployments
**File:** `main/settings.py:178` (`SECURE_SSL_REDIRECT` default `not DEBUG`), `:227-228` (`SECURE_PROXY_SSL_HEADER` only if `USE_X_FORWARDED_PROTO`), `docker-compose.yml:26-56`, `.env.example:6-12`
**Category:** Transport security / availability
**Exploit scenario:** Behind a TLS-terminating proxy that does not set `X-Forwarded-Proto` (and with the default `USE_X_FORWARDED_PROTO=False`), Django sees HTTP and redirects every request forever; `Secure` auth cookies are never sent over plain HTTP. In `docker-compose` (`DEBUG=False`) with the default `SECURE_SSL_REDIRECT=True`, `GET /health/` returns 301 to `https://127.0.0.1:8000/health/`, which the HTTP healthcheck cannot follow - the backend never becomes healthy and the frontend never starts. Conversely, copying `.env.example` (`SECURE_SSL_REDIRECT=False`, `*_COOKIE_SECURE=False`, HSTS 0) into production disables the secure defaults.
**Evidence (probe):**
```
13b health with DEBUG=False + SSL redirect: (301, 'https://testserver/health/')
SECURE_PROXY_SSL_HEADER: None   (with USE_X_FORWARDED_PROTO=False)
```
**Proven** (301 + unset proxy header); compose consequence is code-inspection.
**Fix:** emit a system check when `not DEBUG and not USE_X_FORWARDED_PROTO`; set the flag in compose behind a proxy; split `.env.example` dev values from a documented production contract, or set the proxy header by default.
**Effort:** small.

### S-10 · Medium · Refresh cookie is scoped to `/`, so the long-lived token is sent to every endpoint
**File:** `user/views.py:206-223`
**Category:** Session/cookie handling
**Exploit scenario:** The 1-day refresh token is attached to every request (including public listing and callback traffic); any XSS or a compromised dependency on any path can exfiltrate the long-lived credential. `logout_view` also deletes hard-coded `sessionid`/`csrftoken` names instead of the settings values.
**Evidence (probe):** `Set-Cookie` attributes: `{'realestate_access': {'path': '/', ...}, 'realestate_refresh': {'path': '/', ...}}`.
**Proven.**
**Fix:** set `path=reverse('api-auth-refresh')` on the refresh cookie, and use `settings.SESSION_COOKIE_NAME`/`CSRF_COOKIE_NAME` when deleting. (Cross-ref F-01: the frontend must be able to read the CSRF token - see S-18.)
**Effort:** small.

### S-11 · Medium · Scoped throttles are shared between read and write endpoints
**File:** `user/views.py:29-32`, `payment/views.py:96-99`, `main/settings.py:120-135`
**Category:** DoS / brute-force budget
**Exploit scenario:** Three page loads of the provider-application list exhaust the 3/day application budget, so a provider cannot apply; likewise listing payment intents consumes the 5/min payment budget. An attacker who knows a user's browsing pattern can also starve their own writes only - impact is availability, not privilege.
**Evidence (probe):**
```
12 provider_application GETx3 then POST: ([200, 200, 200], 429)
```
**Proven.**
**Fix:** override `get_throttles()` so the scoped throttle applies only to unsafe methods.
**Effort:** small.

### S-12 · Medium · Dependencies are unpinned and unhashed
**File:** `requirements.txt:1` (`django-phone-field[phonenumbers]`), `:14`, `:19`, `:33` (`gunicorn`)
**Category:** Supply chain
**Exploit scenario:** A fresh `pip install -r requirements.txt` can resolve a different (or compromised) version on every build; a malicious release of an unpinned package executes in CI/build and production.
**Evidence:** the four entries have no version specifier and the file has no hashes; `pip-audit` also can't audit them until resolved.
**Code-inspection.**
**Fix:** pin every direct dependency and install with `--require-hashes`; drop the unused `django-phone-field` (B-42).
**Effort:** small.

### S-13 · Medium · Money fields are inconsistent, so a successful callback can fail to record the payment
**File:** `payment/models.py:101` (`Payment.price max_digits=10`), `:145` (`Transaction.amount = IntegerField`), `:46` (`PaymentIntent.amount max_digits=12`), `payment/views.py:282-301`
**Category:** Financial integrity
**Exploit scenario:** An offer amount above `Payment.price`'s range (allowed by `PropertyOffer.amount`/`PaymentIntent.amount` 12 digits) passes M-Pesa confirmation, then `Payment.objects.get_or_create` raises `DataError` on Postgres inside the atomic block: the callback 500s, the payment is rolled back, and the intent stays `processing` despite the customer paying. `Transaction.amount` truncates decimals.
**Evidence:** field definitions excerpt; the callback path is `intent.amount → Payment.price` and `int(intent.amount)`.
**Code-inspection** (the whole-KES check reduces but does not remove the range mismatch).
**Fix:** align all money fields to `DecimalField(max_digits=12, decimal_places=2)` and validate the intent amount against the Payment field before confirming.
**Effort:** medium.

## Low

### S-14 · Low · Notification detail returns 403 for another user's object (existence leak)
**File:** `listing/views.py:425-446`
**Category:** Broken access control (information disclosure)
**Exploit scenario:** An authenticated attacker enumerates sequential notification IDs; 403 vs 404 reveals which IDs exist.
**Evidence (probe):** `8e B GET A notification (403 = existence leak): 403`.
**Proven.**
**Fix:** scope the queryset to `request.user` and return 404.
**Effort:** small.

### S-15 · Low · Cart accepts unpublished listings and quantity 0, echoing hidden listing data
**File:** `order/serializers.py:35-47`, `order/views.py:19-25`
**Category:** Mass assignment / information disclosure
**Exploit scenario:** A user POSTs the ID of a draft/pending/rejected listing to `/order/cart/add/`; the response returns its title and price even though `GET /api/v1/listings/<slug>/` returns 404. Quantity 0 creates meaningless lines.
**Evidence (probe):**
```
9a B adds unpublished draft to cart: 201
9b cart response leaks draft name/price: ('Draft Secret Home', 777)
9c cart accepts quantity 0: (201, 0)
```
**Proven.**
**Fix:** restrict `property` to published listings and validate `quantity >= 1`.
**Effort:** small.

### S-16 · Low · `VerificationSerializer` allows changing user/status/expiry (latent)
**File:** `user/serializers.py:129-156`
**Category:** Mass assignment
**Exploit scenario:** If any future view uses this serializer for writes, a client can verify another user's token or set `expires` years into the future.
**Evidence (probe):**
```
VerificationSerializer accepts user/status/expires writes: valid=True, user=a-seeker@example.com, status=verified, expires=2036-…
after save: user=a-seeker@example.com, status=verified, expires_year=2036
```
**Proven** (latent - current `VerificationView` does not use the serializer). Cross-ref B-34.
**Fix:** make `user`, `status`, `expires`, `is_verified` read-only.
**Effort:** small.

### S-17 · Low · `TransactionSerializer` accepts any `Payment` ID (latent)
**File:** `payment/serializers.py:41-51`
**Category:** Mass assignment / IDOR-by-serializer
**Exploit scenario:** If the serializer is ever wired to a create/update view, user B can attach a transaction to user A's payment (the queryset is `Payment.objects.all()`).
**Evidence (probe):**
```
15 TransactionSerializer accepts other user's Payment id: (True, 'b-seeker@example.com')
```
**Proven** (latent - `TransactionView` is `ListAPIView`).
**Fix:** make `payment` read-only or scope the queryset to the request user.
**Effort:** small.

### S-18 · Low · CSRF enforcement uses a private API and skips Origin/Referer checks
**File:** `user/authentication.py:26-30`
**Category:** CSRF hardening
**Exploit scenario:** The token check alone is generally sufficient (the token is unguessable), but it does not verify the request Origin, and it relies on `CsrfViewMiddleware._check_token`, which can change across Django upgrades. Cross-site deployments also hit F-01: `document.cookie` cannot read the token when the frontend host differs from the API host.
**Evidence:** excerpt - `CsrfViewMiddleware(lambda _request: None)._check_token(request)`.
**Code-inspection.**
**Fix:** use `CsrfViewMiddleware().process_view(request, view, args, kwargs)` with a dummy view (covers `_check_referer` too), or a small `csrf_protect` wrapper; keep the frontend same-origin/proxied (F-01).
**Effort:** small.

### S-19 · Low · Registration reveals whether an email/username already exists
**File:** `user/serializers.py:22-38`, `user/views.py:67-80`
**Category:** User enumeration
**Exploit scenario:** An attacker posts a candidate email and distinguishes "already registered" from "created" (400 vs 201).
**Evidence (probe):** `3b duplicate-email register body: {'email': ['custom user with this email already exists.']}`.
**Proven.**
**Fix:** return a generic message (or always 202 with an email verification step).
**Effort:** small.

### S-20 · Low · Crafted image raises an uncaught decompression-bomb error (500)
**File:** `listing/serializers.py:32-44`
**Category:** Input validation / DoS
**Exploit scenario:** A provider uploads a tiny PNG declaring 20,000×20,000 pixels; `PIL.Image.open` raises `DecompressionBombError`, which the `(OSError, SyntaxError, ValueError)` handler does not catch → 500.
**Evidence (probe):**
```
bomb: raised PIL.Image.DecompressionBombError: Image size (400000000 pixels) exceeds limit …
bomb: would ImageSerializer's except (OSError, SyntaxError, ValueError) catch it? False
```
**Proven.**
**Fix:** catch `PIL.Image.DecompressionBombError` (and `DecompressionBombWarning` as error) and return 400. Cross-ref B-28.
**Effort:** small.

### S-21 · Low · Non-cryptographic RNG generates slugs (bandit B311)
**File:** `listing/models.py:8-15`
**Category:** Weak randomness
**Exploit scenario:** Mersenne-Twister output is predictable, so slugs are guessable - but every slug lookup is additionally scoped by user (`Order`, `Cart`, `OrderItem`) or is public (`Property`), so prediction does not grant access.
**Evidence:** bandit B311 at `listing/models.py:13`; authorization scoping in `order/views.py` and `payment/views.py`.
**Code-inspection.**
**Fix:** use `secrets.choice` (or UUIDs) for slugs.
**Effort:** small.

### S-22 · Low · Device registration checks `registration_id` globally
**File:** `listing/views.py:456-470`
**Category:** Information disclosure
**Exploit scenario:** A user can probe whether an FCM registration ID exists anywhere (406 vs 201), and the check is not user-scoped.
**Evidence:** excerpt - `FCMDevice.objects.filter(registration_id=registration_id, type=type)`.
**Code-inspection.**
**Fix:** scope the check to the user (or rely on a unique constraint) and return a generic error.
**Effort:** small.

### S-23 · Low · Console email backend is the production default
**File:** `main/settings.py:189`
**Category:** Data handling
**Exploit scenario:** If `EMAIL_BACKEND` is not configured in production, inquiry/offer notifications (including user content in the body) are written to stdout logs and never delivered; logs then contain personal data.
**Evidence:** `EMAIL_BACKEND = config('EMAIL_BACKEND', default='django.core.mail.backends.console.EmailBackend')`.
**Code-inspection.**
**Fix:** require an SMTP backend when `DEBUG=False`, and keep the console backend for development only.
**Effort:** small.

### S-24 · Low · Admin is exposed with no throttling or lockout
**File:** `main/urls.py:8`
**Category:** Authentication hardening
**Exploit scenario:** Credential stuffing against `/admin/login/` has no rate limit or lockout (Django ships none by default); a weak staff password gives full data access, including editable payment records.
**Evidence:** no throttle/axes configuration; `admin.site.urls` mounted at `/admin/`.
**Code-inspection.**
**Fix:** rate-limit at the proxy, enable 2FA/`django-axes`, and enforce strong admin passwords (SECURITY.md already recommends 2FA).
**Effort:** small-medium.

### S-25 · Low · Database backups are unencrypted; directory created before `umask`
**File:** `scripts/backup_postgres.sh:8-14`
**Category:** Secrets/data at rest
**Exploit scenario:** A dump containing password hashes, phone numbers and payment data sits unencrypted on disk; the backup directory is created with the process umask (typically 0755) before `umask 077` is applied, so other local users can list it.
**Evidence:** `mkdir -p -- "$backup_dir"` at line 9 precedes `umask 077` at line 10; `pg_dump` output is not encrypted.
**Code-inspection.**
**Fix:** set `umask 077` first, encrypt dumps (age/gpg) and document key handling.
**Effort:** small.

## Info

All info items below are **code-inspection** unless stated otherwise.

### S-26 · Info · Password hashing uses Django's PBKDF2 default
**File:** `main/settings.py:251-267`
**Category:** Credential protection
**Evidence:** `PASSWORD_HASHERS[0] = django.contrib.auth.hashers.PBKDF2PasswordHasher`; `argon2` is not installed. Validators are all four Django defaults (good).
**Fix:** install `argon2-cffi` and put `Argon2PasswordHasher` first (PBKDF2 remains a fallback).
**Effort:** small.

### S-27 · Info · HSTS subdomain/include and preload are disabled
**File:** `main/settings.py:179-185`
**Category:** Transport hardening
**Evidence:** `check --deploy` → `security.W005`, `security.W021`. Intentional while other subdomains may be served over HTTP.
**Fix:** enable once every subdomain is HTTPS-only.

### S-28 · Info · `SECRET_KEY` minimum is 32 chars and is reused as the JWT signing key
**File:** `main/settings.py:38-42`, `:139-144`
**Category:** Key management
**Evidence:** length check is `< 32` (Django's own `W009` threshold is 50); `SIMPLE_JWT` sets no `SIGNING_KEY`, so `SECRET_KEY` signs JWTs too.
**Fix:** require 50+ chars and set a separate `SIMPLE_JWT['SIGNING_KEY']`.

### S-29 · Info · Auth cookies lack the `__Host-` prefix
**File:** `main/settings.py:165-168`
**Evidence:** cookie names are plain config values (`realestate_access`/`realestate_refresh`).
**Fix:** consider `__Host-` prefixes in production (requires `Secure`, `Path=/`, no `Domain`).

### S-30 · Info · Browsable API renderer is enabled by default
**File:** `main/settings.py:110-136`
**Evidence:** no `DEFAULT_RENDERER_CLASSES` override, so `BrowsableAPIRenderer` is active; it renders forms and exposes serializer structure. The DRF `AdminRenderer` advisory (PYSEC-2026-3828) does **not** apply.
**Fix:** restrict to `JSONRenderer` in production.

### S-31 · Info · No Safaricom source-IP allowlist on the callback
**File:** `payment/views.py:216-220`
**Evidence:** the endpoint relies on the URL token, identifier matching and `confirm()`.
**Fix:** optional defense-in-depth (Safaricom IP ranges change, so keep the token/confirm checks as primary).

### S-32 · Info · `api-auth/` is mounted but unusable without `SessionAuthentication`
**File:** `main/urls.py:10`, `main/settings.py:111-114`
**Evidence:** `DEFAULT_AUTHENTICATION_CLASSES` has no `SessionAuthentication`; the login/logout views there cannot authenticate API requests.
**Fix:** remove the route (B-43) or add session auth deliberately with CSRF review.

### S-33 · Info · Redis has no authentication in `docker-compose`
**File:** `docker-compose.yml:17-24`
**Evidence:** `image: redis:7-alpine`, no `requirepass`; it publishes no host port, so only reachable on the compose network.
**Fix:** add `requirepass` if the network is shared.

### S-34 · Info · `ALLOWED_HOSTS` accepts `*` from the environment without validation
**File:** `main/settings.py:44-48`
**Evidence:** the list is taken verbatim from `ALLOWED_HOSTS`.
**Fix:** reject `*` when `DEBUG=False` (Host-header poisoning protection).

### S-35 · Info · `failure_reason` echoes gateway/configuration error text to the payer
**File:** `payment/views.py:174-181`
**Category:** Error-message information disclosure
**Evidence:** `intent.failure_reason = str(exc)[:255]` can include "Missing: MPESA_CONSUMER_KEY, …".
**Fix:** map errors to stable user-facing messages and log details server-side.

---

# Dedupe map to prior IDs

| Security ID | Prior ID(s) | Relationship |
|---|---|---|
| S-01 | new | Dependency audit was outside the prior backend review's scope (CI coverage: D-12) |
| S-02 | B-15 | Verified; prior said phone exposure - my probe confirms phone leaks and email does not |
| S-03 | B-01, B-20, B-21 | Verified from the security/financial-integrity angle |
| S-04 | B-02 (also A-05) | Verified with a cascade probe |
| S-05 | B-05 | Verified by code location |
| S-06 | B-18 | Verified 429 body; IP keying is code-inspection |
| S-07 | B-16 | Verified admin form field |
| S-08 | B-19 | Verified `core.E001` never fires |
| S-09 | B-32, D-17, D-07 | Merged: proxy header + insecure `.env.example` overrides + compose healthcheck |
| S-10 | B-33 (also F-01 for CSRF readability) | Verified cookie path |
| S-11 | B-17 | Verified GET consuming the write budget |
| S-12 | B-42 (also A-16) | Unpinned/unused dependency |
| S-13 | B-14 (also B-13) | Financial-integrity angle on the callback |
| S-14 | B-36 | 403 existence leak |
| S-15 | B-24 (partly) | New: unpublished listing disclosure; quantity 0 is B-24 |
| S-16 | B-34 | Verified serializer accepts user/status/expires |
| S-17 | new | Latent serializer IDOR |
| S-18 | B-31 (also F-01) | Verified private CSRF API |
| S-19 | new | Registration enumeration |
| S-20 | B-28 | Verified exception is not caught |
| S-21 | new (bandit) | Weak RNG |
| S-22 | new | Device existence probe |
| S-23 | new | Email backend |
| S-24 | new | Admin hardening |
| S-25 | new | Backup handling |
| S-26 | new | Password hashers |
| S-27 | new (`check --deploy`) | W005/W021 |
| S-28 | new | SECRET_KEY/JWT key |
| S-29 | new | Cookie naming |
| S-30 | new | Renderer config |
| S-31 | new | Callback defense-in-depth |
| S-32 | B-43 | Dead api-auth route |
| S-33 | new | Compose Redis |
| S-34 | new | ALLOWED_HOSTS |
| S-35 | new | Error text |

---

# Verify these are false positives

1. **Bandit B105/B106 (18 hits)** in `listing/tests.py`, `order/tests.py`, `payment/tests.py`, `user/tests.py` - test fixtures and mock values (`pa***`, `pass…23`, `consumer-secret`, `access-token`), not credentials.
2. **Django PYSEC-2026-3717 / PYSEC-2026-4035** - both are GeoDjango (`django.contrib.gis`) issues; GIS is not installed or used here. Still upgrade.
3. **DRF PYSEC-2026-3828 (AdminRenderer)** - `AdminRenderer` is not configured.
4. **DRF CVE-2026-114137 (TokenProxy)** - the project uses SimpleJWT, not DRF token auth.
5. **PyJWT advisories** - most require `PyJWK`/`PyJWKClient`/JWKS or mixing HMAC with asymmetric algorithms; SimpleJWT here uses HS256 with a symmetric `SECRET_KEY` only. Upgrade anyway.
6. **sqlparse advisories** - sqlparse is only used by Django tooling (`sqlmigrate`, debug SQL), not on attacker input.
7. **certifi PYSEC-2026-4320** - a CA-store issue rather than an app bug; update the pin, no code change.
8. **Bandit B311** - not a false positive, but not a security boundary: slugs are not capabilities.
9. `.env.example` values (`SECRET_KEY=replace-me`, `AUTH_COOKIE_SECURE=False`, …) - placeholders/dev values; the danger is copying them to production (S-09), not the values themselves.
10. `Client.phone_number` default `+25470000000` - a placeholder default, not a secret.

# Keep, this is good

- **Every API view declares an explicit permission class**; the default is `IsAuthenticated`. Object queries are user-scoped: probes returned 404 for another user's order, order items, payment intents, offers, cart item, verification token and provider offers (`8a-8k`), and provider offers were only the provider's own (`8h`).
- **Mass assignment is correctly constrained** on the real write paths: registration ignores `is_staff`/`is_superuser`/`user_type`/`provider_status` (`2b-2d`), provider applications force `user`/`status` (`5b`), and property create/patch force `created_by`/`moderation_status` while `is_featured` stays read-only (`6b`, `7b`).
- **M-Pesa callback authentication design**: unguessable UUID capability token, exact `CheckoutRequestID`+`MerchantRequestID` match, amount/phone/receipt validation, provider-side `confirm()` before recording money, sanitized stored payload, and idempotent replay (`10b-10d` rejected, `10g-10h` exactly one Payment/Transaction).
- **Payment amount is derived server-side** from the accepted offer (`payment/views.py:151-159`), and the offer must belong to the caller (`8d` → 404).
- **Cookie JWT auth with CSRF enforcement on unsafe cookie-authenticated requests**: proven 403 without `X-CSRFToken` and 201 with a Bearer token (`4c`, `4d`); access token 5 min, refresh rotation + blacklist.
- **`SECRET_KEY` and `CACHE_URL` validation** fail closed in production (`ImproperlyConfigured` probes).
- **CORS/CSRF use explicit origins with credentials** (no wildcard), and cookies default to `Secure`/`HttpOnly`/`SameSite=Lax` outside `DEBUG`.
- **Security headers**: HSTS 1 year, SSL redirect, `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`, COOP `same-origin`.
- **All four Django password validators** are enabled; login errors are generic.
- **No injection sinks**: grep found no `raw(`, `extra(`, interpolated `cursor.execute`, `mark_safe`, `|safe`, `format_html`, `eval`, `exec`, `pickle`, `yaml.load` or `subprocess`; the only `cursor.execute` is the constant `SELECT 1` in `core/views.py`.
- **Image upload validation**: size, content type, Pillow format, dimensions, verify, filename normalization, nested-count limits.
- **S3 config**: credentials required when `USE_S3`, `AWS_DEFAULT_ACL=None`, signed URLs on by default.
- **Logging contains no secrets or PII**, only intent IDs and generic messages.
- **Container posture**: non-root `app` user, `.env` excluded from the build context, DB/Redis ports not published.
- **Secret scan clean** across all tracked files and full git history.
- **Provider workflow**: anonymous users see only published listings; drafts are 404 for other providers and anonymous (`8j`, `8k`); moderation and application review are staff-only.

---

# Prioritized shortlist - first 5 by risk reduction per effort

1. **S-01 - Upgrade Django/DRF/Pillow/PyJWT/urllib3/sqlparse/certifi** (small). Clears 79 advisories including unauthenticated DRF DoS and Pillow memory-safety bugs; also turns the CI audit step green.
2. **S-04 - `PROTECT` `Payment.property_paid_for` and map `ProtectedError` to 409** (small). Stops irreversible loss of financial records from a single listing delete.
3. **S-02 - Remove/mask `Owner.phone_number` from the public listing serializer** (small). Ends anonymous bulk PII harvesting.
4. **S-08 - Wire `core.checks` via `CoreConfig.ready()` and require `CACHE_URL` in production** (small). Restores real rate limiting across Gunicorn workers.
5. **S-06 - Rework the M-Pesa callback throttle** (small). Prevents legitimate payment callbacks from being throttled and returns the body M-Pesa expects.

Next by value: **S-03** (payment lifecycle/reconciliation, medium) and **S-05** (move `confirm()` out of the transaction, medium).

---

## Verification notes

- `manage.py test`: **50 tests, 2 failures** (`payment.tests...test_uncertain_gateway_response_remains_reconcilable` 503 != 202; `user.tests.RegistrationApiTest.test_registration_rejects_common_passwords` expects a `password` key). Cross-ref B-06 - the payment one is a test bug, the registration one reflects the serializer's `non_field_errors` shape.
- Probe DB and scripts: `/tmp/opencode/sec_probe.sqlite3`, `/tmp/opencode/security_probe.py`, `/tmp/opencode/security_probe2.py`, `/tmp/opencode/secret_scan.py`, `/tmp/opencode/pip-audit.json`.
- No repository file was modified by this audit; the only deliverable is this report.
