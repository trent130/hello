# Edge review: API input handling (malformed, hostile and boundary input)

Adversarial probe of the Nyumba API (Django 6.1.4 + DRF 3.18.3, Python 3.12),
run 2026-12-13/14 against throwaway SQLite databases under `/tmp/opencode`.
Source was read-only; this report and `/tmp/opencode/edge/*` are the only files
written. 671 request/response pairs were recorded.

## Scope and harness

- Read first: `AGENTS.md`, `main/urls.py`, every app `urls.py`, `main/settings.py`,
  `listing/{views,serializers,models,filters,permissions}.py`,
  `user/{views,serializers,models,authentication}.py`,
  `payment/{views,serializers,models,services,throttles}.py`,
  `core/{views,exceptions,middleware}.py`.
- Standalone scripts (`DJANGO_SETTINGS_MODULE=main.settings`, `django.setup()`,
  `call_command("migrate")`, `rest_framework.test.APIClient`) with
  `DB_NAME=/tmp/opencode/edge/edge-api.sqlite3` and
  `MEDIA_ROOT=/tmp/opencode/edge/media` - the repo `db.sqlite3` and `media/`
  were never touched.
- Fixtures: staff, two approved providers, two seekers, published and
  pending-review listings (owned, unowned, other-provider), accepted/submitted
  offers, inquiries, notifications, payment intents, a payment and a transaction.
- Two passes: `DEBUG=True` (to surface unhandled exceptions) and `DEBUG=False`
  (production response hygiene). Throttling was tested separately with the
  cache left intact. CSRF was tested with `APIClient(enforce_csrf_checks=True)`
  because the default test client bypasses CSRF.
- No DoS, no payload over 12 MB, no external network.

## Summary

| ID | Severity | Area | Finding |
| --- | --- | --- | --- |
| EI-01 | Medium | Payment intents | 500 on idempotency replay when the body is JSON `null` or an array (`payment/views.py:140`) |
| EI-02 | Medium | Listing moderation | 500 on JSON `null`, array body, or a list-valued `moderation_status` (`listing/views.py:144-146`) |
| EI-03 | Medium | Provider applications | 500 on JSON `null`/array body for the staff review endpoint (`user/views.py:59`) |
| EI-04 | Low | Listing search | 60,000-char `search` value raises SQLite `OperationalError: LIKE or GLOB pattern too complex` → 500 |
| EI-05 | Low | Routing | `POST` to a slashless URL: 500 with `DEBUG=True`, 301 (body dropped) in production |
| EI-06 | Low | Listing create | `bedrooms=99999` accepted and stored; exceeds `PositiveSmallIntegerField` (PostgreSQL would 500) |
| EI-07 | Low | Listing create | Negative `bathrooms` accepted and stored |
| EI-08 | Low | Listing detail | Staff get 404 for an unpublished listing they can moderate |
| EI-09 | Low | Health | `HEAD /health/` returns 405 (RFC 9110 requires HEAD where GET is supported) |
| EI-10 | Info | Registration / devices | Unbounded password (10k accepted) and FCM `registration_id` (TextField) stored at 10k chars |
| EI-11 | Info | Listing create/update | `status` is writable by the provider (e.g. `status=sold`); `moderation_status` is correctly protected |
| EI-12 | Info | Error messages | `get_object_or_404` details expose internal model names |

No blocker or high findings. No cross-user data leak, no mass-assignment
escalation, no injection, and no traceback/SQL/path leak in any 4xx body was
found. All 500s are unhandled-exception robustness bugs, enumerated below.

---

## EI-01 · Medium · Payment intent replay crashes on a non-object JSON body

**Endpoint:** `POST /payment/intents/` (authenticated), with an
`Idempotency-Key` already used by the caller.

**Exact request**

```
POST /payment/intents/
Authorization: (forced user)
Idempotency-Key: <key of an earlier intent>
Content-Type: application/json

null
```

**Expected:** 400 (invalid body) or 409 (key reuse mismatch).
**Actual:** unhandled `AttributeError: 'NoneType' object has no attribute 'get'`
at `payment/views.py:140` → **500** in production. `[]` gives
`AttributeError: 'list' object has no attribute 'get'`. Invalid JSON with the
same key is correctly 400 (parser error happens first).

**Impact:** any authenticated client (or fuzzer) that replays a key with a
malformed body gets a 500; in `DEBUG` the technical page exposes settings.
The same body shapes without a matching key are correctly 400.

## EI-02 · Medium · Moderation endpoint crashes on null/array/list input

**Endpoint:** `PATCH` or `PUT /api/v1/listings/<slug>/moderate/` (staff).

```
PATCH /api/v1/listings/<slug>/moderate/   Content-Type: application/json
null                                   -> AttributeError at listing/views.py:144
[]                                     -> AttributeError at listing/views.py:144
{"moderation_status": ["published"]}    -> TypeError: unhashable type: 'list' (line 146)
```

**Expected:** 400 with a field error. **Actual:** 500 in all three cases
(verified in both `DEBUG` and production mode). Staff-only, so the impact is a
broken moderation UI / noisy 500s rather than an escalation.

## EI-03 · Medium · Provider application review crashes on null/array input

**Endpoint:** `PATCH /user/api/v1/provider/applications/<pk>/review/` (staff).

```
PATCH /user/api/v1/provider/applications/1/review/   Content-Type: application/json
null -> AttributeError: 'NoneType' object has no attribute 'get'
[]   -> AttributeError: 'list' object has no attribute 'get'   (user/views.py:59)
```

**Expected:** 400. **Actual:** 500 (both `DEBUG` and production). The view reads
`request.data.get(...)` directly instead of going through the serializer.

## EI-04 · Low · Unbounded search value crashes SQLite

**Endpoint:** `GET /api/v1/listings/?search=<60000 chars>` (anonymous; same on
the `/propertylist/` alias).

**Expected:** 200 with no results (10,000 chars returns 200), or a bounded 400.
**Actual:** unhandled `django.db.utils.OperationalError: LIKE or GLOB pattern too
complex` → **500**. SQLite caps LIKE patterns (~50 KB); production PostgreSQL
would not fail, but SQLite is the documented zero-config default. A max length
on free-text filters (or catching `DatabaseError`) would make this portable.

## EI-05 · Low · POST to a slashless URL is a 500 in DEBUG and a body-dropping 301 in production

```
POST /api/v1/listings        (also /user/api/v1/auth/login, /payment/intents)
Content-Type: application/json
{} 
```

- `DEBUG=True`: `RuntimeError: You called this URL via POST, but the URL doesn't
  end in a slash...` → **500** (Django's `CommonMiddleware`).
- `DEBUG=False`: **301** to the slash URL; the POST body is not preserved.

This is Django's documented `APPEND_SLASH` behaviour rather than app code, but
API clients get a 500 (dev) or a silent body loss (prod) instead of 404/308.
Consider `APPEND_SLASH=False` plus explicit slashless routes, or document it.

## EI-06 · Low · `bedrooms` accepts values beyond the model's small-int range

```
POST /api/v1/listings/  {"bedrooms": 99999, ...}  -> 201, stored as 99999
```

`Property.bedrooms` is a `PositiveSmallIntegerField` (max 32767) but DRF's
generated `IntegerField` has no `max_value`, and SQLite does not enforce it.
On PostgreSQL this insert raises `DataError` → 500. `-1` is correctly rejected.

## EI-07 · Low · Negative bathrooms accepted

```
POST /api/v1/listings/  {"bathrooms": "-1.5", ...} -> 201, stored -1.5
```

No `MinValueValidator` on the model or serializer (unlike `price`).

## EI-08 · Low · Staff cannot read an unpublished listing via the detail endpoint

```
GET /api/v1/listings/<pending_review slug>/     as staff -> 404
PATCH /api/v1/listings/<pending_review slug>/moderate/  as staff -> 200
```

`PropertyDetailView.get_queryset` limits even staff to published-or-own, while
the moderation view uses `Property.objects.all()`. A moderator cannot inspect
the listing they are asked to review. Could be intentional; flagged for a
product decision.

## EI-09 · Low · `HEAD /health/` returns 405

`@require_GET` rejects HEAD (`Allow: GET`). RFC 9110 requires HEAD to be
supported wherever GET is. Trivial, but reverse proxies and uptime checks often
use HEAD.

## EI-10 · Info · Unbounded credential/device strings

- `POST /user/api/v1/auth/register/` accepts a 10,000-character password (201).
  Same class as EA-05 in `.agent/reviews/edge-auth.md`.
- `POST /create/device/` accepts and stores a 10,000-character
  `registration_id` (the `fcm_django` model field is a `TextField`, unique;
  the endpoint is throttled at 30/min). Not a model violation - just unbounded.

## EI-11 · Info · `status` is writable on listings

`PropertySerializer` marks `moderation_status`, `slug`, `is_featured`, etc.
read-only but leaves `status` writable, so a provider can create/update a
listing as `status=sold`. No privilege impact (it is their listing) and the
public list filters it out; noting it because the brief asked about `status`
mass assignment. `moderation_status` was correctly forced to `pending_review`
on both create and update, including when sent explicitly.

## EI-12 · Info · 404 details expose internal model names

`{"detail": "No Property matches the given query."}` (also `PaymentIntent`,
`PropertyOffer`). Minor fingerprinting; prefer a generic message.

---

## Attacks that held up

**Malformed bodies** - invalid JSON → 400 parse error; empty body → 400;
`text/plain` → 415; JSON `null`/array/number/boolean/string on every
serializer-driven endpoint → 400; 1000-level nested arrays and objects →
400; invalid UTF-8 bytes → 400; duplicate JSON keys → last value wins (normal
semantics, no smuggling); 3 MB body → 400 (and 413 on the callback).
`application/json; charset=bz2` → 400 "Unsupported charset" (the Django 6.1
codec-decompression guard works); UTF-16/Latin-1 JSON parsed normally.
Form-encoded and multipart bodies are accepted where DRF's default
parsers apply (a form-encoded listing create returned 201) - standard DRF
behaviour, not a vulnerability.

**Type confusion** - offer PK as string/bool, phone as list/10k chars, price
`NaN`/`Infinity`/`sNaN`/`-Infinity`, negative/zero prices and offer amounts,
12+-digit decimals, `bedrooms="NaN"`, `bathrooms=1.55`, junk dates,
`expires_at` in the past, list-for-scalar on every field: all 400.

**Boundaries** - title 51/10k chars, description 10,001, email 10k,
`currency` lowercase/4 chars/list, `image_alt` 301, inquiry/offer message 2001,
`Idempotency-Key` 129 chars: 400. Unicode titles (emoji, Hebrew RTL,
zero-width, combining mark) stored and returned intact; NUL characters
rejected by Django's validator. 10k-char slug → 404 without delay.
`?page=0/-1/abc/1e9/999999/1.5/%00` → 404, `page=last` → 200,
`page_size=10000` ignored (max stays 12), repeated `page` uses the last value.
Invalid `ordering` fields are ignored; invalid filter numbers/dates → 400.

**Mass assignment** (value checked in response and DB) -
`Property`: `slug`, `owners`, `listed_at`, `updated_at`, `created_by_name`,
`is_featured`, `moderation_status` (forced `pending_review` on create/update),
`created_by` ignored; only `status` changed (EI-11).
`CustomUser` registration: `id`, `user_type`, `provider_status`, `is_staff`,
`is_superuser` ignored. `Inquiry`: `property`, `status`, `provider_response`,
`seeker` ignored. `PropertyOffer`: `status`, `provider` ignored, `currency`
always taken from the property. `PaymentIntent`: `id`, `amount`, `currency`,
`status`, `payment_mode`, `provider_reference` ignored (amount/currency come
from the accepted offer). `ProviderApplication`: `user`, `status`,
`review_notes`, `reviewed_at` ignored on create. `FCMDevice`: `user` ignored.
`Payment`/`Transaction` are list-only.

**Path/param abuse** - malformed UUID (including uppercase) → 404; 10k slug,
`..`, `%2e%2e`, `%2F`, `;param`, invalid UTF-8 path, NUL path → 404; unknown
route, double slash, wrong case → 404; wrong methods (PUT/PATCH/DELETE on
lists, GET on cancel/callback, POST on health/mark-read) → 405 with `Allow`;
GET without trailing slash → 301; `Host: evil.example` → 400 DisallowedHost;
invalid percent-encoding in the query string → 200 (lenient decode, no crash).

**Uploads** - fake text as `.png`, SVG with `<script>` (declared and spoofed
content types), zero-byte file, 9000×9000 and 100000×100000 PNG headers,
11 MB file, 8001×1 image, 21 images, missing `image_alt`, 301-char alt:
all 400. 1×1 and 8000×1 images: 201. Filename `../../evil.png` was renamed to
`upload.png` and stored under `properties/2026/12/` (no traversal). Django's
`ImageField` re-sniffs the content type with PIL, so a declared `image/gif`
around a real PNG is accepted only because the bytes verify as PNG - no
non-image or SVG payload can pass.

**Pagination/filter leakage** - the `pending_review` fixture never appeared in
any anonymous or other-provider list response across search, ordering, status,
`moderation_status`, repeated-parameter and page-size attempts. SQL-ish
`' OR 1=1--`, `%` and `_` are treated literally (Django escapes LIKE
wildcards); no error, no injection. Another provider sees only their own
listings; hidden listing detail is 404 for others.

**Object access / IDOR** - intents, payments, transactions, notifications,
favorites, offers and inquiries are all scoped per user; non-owner access to
favorite/inquiry/offer/withdraw/cancel/notification detail returns 404 (or 403
only for a published listing managed by someone else). Cross-user list
isolation verified by re-querying as a second user.

**CSRF** (with `enforce_csrf_checks=True`) - missing or wrong token → 403 on
register, login, refresh, logout and cookie-authenticated favorite; evil
`Origin` → 403; trusted `Origin` → 200. Cookie JWT is HttpOnly and works only
with the CSRF header.

**Throttling** - login 5/min, register 10/hour, anonymous 60/min, payment
5/min, invalid callback token 10/min: 429 with `Retry-After` at the documented
limits, no earlier and no later.

**M-Pesa callback** - unknown/non-UUID token → 404; malformed/empty/array/
string/null bodies → 400; wrong `CheckoutRequestID`, `MerchantRequestID`,
amount, phone or missing receipt → 400; non-zero `ResultCode` recorded as
failure (200); oversize body → 413; valid success while payments are disabled
→ 503 with the payload kept for reconciliation; replay against a succeeded
intent → 200 without re-recording; GET → 405. Payment intent idempotency
replay with an equivalent phone format → 200, different phone or offer → 409.

**Response hygiene** - no 4xx body contained a traceback, file path, SQL
fragment or settings value. In production mode every unhandled exception
rendered the plain `Server Error (500)` page, and unknown routes the plain
Django 404 page. In `DEBUG` the 500s render the technical page (expected, not
counted as a leak).

## Not exercised

- The `confirm()` / `record_successful_payment()` success path: `PAYMENT_PROVIDER`
  is `disabled` and there is no network access to Safaricom (per the repo rule
  that collection stays disabled without the full M-Pesa configuration).
- PostgreSQL-specific behaviour (EI-06, and the SQLite-only EI-04): the local
  throwaway DB is SQLite.
- User-scope 600/hour throttle (would need 600 requests) and the admin UI
  beyond root/login routing.
