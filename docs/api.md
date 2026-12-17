# API

The Django REST Framework API is served by the backend at
`http://127.0.0.1:8000` in development. The OpenAPI 3 contract is generated
from the DRF views with drf-spectacular:

- **Interactive docs (Swagger UI):** `/api/docs/`
- **Raw schema (YAML):** `/api/schema/`
- **Checked-in schema:** [openapi.yaml](openapi.yaml) - regenerate with
  `make schema`; `make schema-check` (and CI) fails when it is stale.
- **Generated TypeScript types:** `frontend/app/type/generated/api.ts` -
  regenerate with `cd frontend && npm run types:api`.

This page describes the registered surface; the schema is the machine-readable
source of truth for request/response shapes.

## Conventions

- **Auth:** JWT in HttpOnly cookies (or a `Bearer` header). Login/refresh:
  `/user/api/v1/auth/login/`, `/user/api/v1/auth/refresh/`, logout:
  `/user/logout/`.
- **CSRF:** cookie-authenticated `POST`/`PUT`/`PATCH`/`DELETE` requests must
  send the CSRF token. The frontend fetches one from `/user/get_csrf_token/`.
- **Pagination:** DRF `PageNumberPagination`, page size 12.
- **Errors:** one envelope enforced by `core.exceptions.api_exception_handler`:
  `{"detail": "..."}` for permission/HTTP errors (list/string payloads are
  wrapped there too) and field-keyed objects for serializer validation errors
  (`{"email": ["..."]}`); non-field validation errors keep
  `non_field_errors`.
- **Throttling:** anonymous 60/min, user 600/hour, plus scoped limits for
  login (5/min per IP and 5/min per account), register (10/hour), refresh
  (30/min), payment (5/min), payment callback (60/min), marketplace writes
  (30/min) and provider applications (3/day).
- **Trailing slashes** are generally expected (`APPEND_SLASH=True`).

### Deprecated aliases

These paths still work but are deprecated: responses carry
`Deprecation: true` and an RFC 8594 `Sunset` header (default
`Sat, 12 Jun 2027 00:00:00 GMT`, configurable with `LEGACY_API_SUNSET`), and
every hit is logged so an alias can be deleted once its traffic is zero.

| Deprecated | Canonical |
| --- | --- |
| `/propertylist/` | `/api/v1/listings/` |
| `/property/<slug>/` | `/api/v1/listings/<slug>/` |
| `/notifications` | `/api/v1/notifications/` |
| `/notification/read` | `/api/v1/notifications/read/` |
| `/user/register/` | `/user/api/v1/auth/register/` |
| `/user/login/` | `/user/api/v1/auth/login/` |
| `/user/check_authentication/` | `/user/api/v1/auth/me/` |
| `/payment/payment` | `/payment/` |
| `/payment/transactions` | `/payment/transactions/` |

## Endpoints

All paths below are relative to the backend root.

### Health and admin

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/health/` | public | Liveness/readiness; 200 when the DB answers, 503 otherwise. |
| - | `/admin/` | staff | Django admin. |
| - | `/api-auth/` | - | DRF browsable API login. |
| POST | `/api/token/`, `/api/token/refresh/` | public | Deprecated JWT endpoints (cookie endpoints above are canonical). |

### Marketplace (root URLconf -> `listing/urls.py`)

Canonical paths under `/api/v1/`:

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET/POST | `/api/v1/listings/` | read public, write provider | List (published) / create a property. |
| GET/PUT/PATCH/DELETE | `/api/v1/listings/<slug>/` | read public, write owner/staff | Property detail and management. |
| GET/POST | `/api/v1/provider/listings/` | approved provider | The provider's own listings. |
| PATCH | `/api/v1/listings/<slug>/moderate/` | staff | Moderation state. |
| POST | `/api/v1/listings/<slug>/favorite/` | authenticated | Toggle favorite. |
| GET | `/api/v1/favorites/` | authenticated | Saved properties. |
| POST | `/api/v1/listings/<slug>/inquiries/` | authenticated | Create inquiry. |
| POST | `/api/v1/listings/<slug>/offers/` | authenticated seeker | Create offer. |
| GET | `/api/v1/account/inquiries/` | authenticated | Seeker's inquiries. |
| GET | `/api/v1/account/offers/` | authenticated | Seeker's offers. |
| PATCH | `/api/v1/account/offers/<id>/withdraw/` | authenticated | Withdraw offer. |
| GET | `/api/v1/provider/inquiries/`, `/api/v1/provider/offers/` | approved provider | Provider inbox. |
| PATCH | `/api/v1/provider/inquiries/<id>/`, `/api/v1/provider/offers/<id>/` | approved provider | Respond / accept / reject. |
| GET | `/api/v1/notifications/`, POST `/api/v1/notifications/read/` | authenticated | Notifications. |
| POST | `/create/device/` | authenticated | Register an FCM device. |

Legacy aliases also exist (`/propertylist/`, `/property/<slug>/`,
`/notifications`, `/notification/<id>/`, `/notification/read`). They are kept
for compatibility only - do not build new clients against them.

### Accounts (`/user/...`)

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/user/register/`, `/user/api/v1/auth/register/` | public | Registration (legacy + canonical alias). |
| POST | `/user/login/`, `/user/api/v1/auth/login/` | public | Set auth cookies. |
| POST | `/user/api/v1/auth/refresh/` | public (refresh cookie + CSRF) | Rotate access/refresh tokens. |
| GET | `/user/api/v1/auth/me/` | authenticated | Current user. |
| POST | `/user/logout/` | public (cookies + CSRF) | Clear cookies / blacklist refresh token. |
| GET/POST | `/user/api/v1/provider/applications/` | authenticated | Apply to become a provider. |
| PATCH | `/user/api/v1/provider/applications/<id>/review/` | staff | Approve/reject. |
| GET | `/user/profile/{client,agent,owner,tenant}/` | authenticated | Legacy profile views. |
| GET | `/user/get_csrf_token/` | public | Bootstrap the CSRF cookie. |
| GET/POST | `/user/verify/`, `/user/check_authentication/`, `/user/appointment/` | mixed | Verification, auth probe, appointment stub. |

### Payments (`/payment/...`)

See [payments.md](payments.md).

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET/POST | `/payment/intents/` | authenticated | List/create payment intents (`Idempotency-Key` required on POST). |
| POST | `/payment/callback/mpesa/<token>/` | provider callback | Idempotent M-Pesa callback. |
| GET | `/payment/`, `/payment/transactions/` | authenticated | The user's ledger rows. |

### Orders (`/order/...`) - retired

The cart, checkout and order API is retired. Every path under `/order/`
(including `/order/order`, `/order/cart/` and `/order/checkout`) now returns
HTTP 410 with a `Sunset` header and a JSON `detail`. The include stays mounted
for one release so old clients get an explicit signal instead of a 404. Use the
payment intent API above instead.
