# Architecture

Nyumba (`hello` in the repository) is a two-part application: a Django REST
API and a Next.js App Router frontend. This document describes what lives
where and which boundaries the code is expected to respect.

## Runtime shape

```
Browser ──► Next.js (frontend/, :3000) ──► Django REST API (main/, :8000) ──► PostgreSQL
                    │                              │                        (SQLite locally)
                    └── HttpOnly JWT cookies ──────┘
                                                   └──► M-Pesa (payment intents)
```

The frontend never handles JWTs in JavaScript: tokens are set as HttpOnly
cookies by the backend and sent with `credentials: "include"`.

## Django apps

| App | Owns | Notes |
| --- | --- | --- |
| `main` | Settings, root URLconf, WSGI/ASGI | All configuration enters through environment variables. |
| `user` | `CustomUser`, cookie JWT authentication, provider applications | The role model is `CustomUser.user_type` plus `provider_status`. The legacy profile models (`Owner`, `Client`, `Agent`, `Tenant`, `Verification`, `Appointment`) were retired on 2026-12-12. |
| `listing` | `Property`, `Image`, `PropertyFeature`, `Favorite`, `Inquiry`, `PropertyOffer`, `Notification` | The marketplace domain. |
| `order` | `Order`, `OrderItem`, `Cart`, `CartItem` | Legacy cart/checkout flow, not connected to payment intents. |
| `payment` | `PaymentIntent`, `Payment`, `Transaction`, M-Pesa gateway/service | The money domain; the intent flow is the modern path. |
| `core` | Health endpoint, Django system checks, `TimeStampedModel` | Shared infrastructure; must not import domain apps. |

## Request and auth flow

1. `POST /user/api/v1/auth/login/` validates credentials and sets the access
   and refresh JWTs in HttpOnly cookies (`AUTH_ACCESS_COOKIE`,
   `AUTH_REFRESH_COOKIE`; see `user/authentication.py`).
2. `CookieJWTAuthentication` accepts either a Bearer header or the access
   cookie. Unsafe cookie-authenticated requests must pass CSRF validation.
3. `POST /user/api/v1/auth/refresh/` rotates the refresh token; rotated tokens
   are blacklisted (`SIMPLE_JWT` in `main/settings.py`).
4. DRF defaults to `IsAuthenticated`; individual views opt into public access
   or marketplace/provider/staff permission classes (`listing/permissions.py`).

## Frontend

- `frontend/app/` is the App Router tree (`properties`, `offers`, `saved`,
  `provider`, `account`, `login`, `register`, ...).
- `frontend/app/libs/api.ts` is the single typed API client; it bootstraps CSRF
  and sends cookies.
- `frontend/app/Components/` holds reusable UI, `frontend/app/type/` shared
  types.
- A legacy `frontend/app/Pages/` tree still coexists with the modern routes;
  consolidate rather than extend it.

## Data and money

- SQLite is the zero-configuration local default; PostgreSQL is used by the
  Docker stack and in production.
- `PaymentIntent` represents a payment attempt for an accepted offer;
  `Payment` and `Transaction` are the immutable ledger written from a validated
  provider callback. See [payments.md](payments.md).
- The legacy `order` flow and the legacy `Payment`/`Transaction` models overlap
  with the intent flow. Retiring or integrating them is an open product
  decision, tracked in `.agent/reviews/MASTER-FINDINGS.md`.

## Known boundary debt

The 2026-12 review (`.agent/reviews/architecture.md`) records the current debt:

- cross-app model coupling (`generate_unique_slug` in `listing` reaches into
  `order`/`payment`);
- business logic in views outside `payment/` (no service layer yet);
- duplicated URL aliases;
- `frontend` is a Next.js tree, not a Django app (it should not be in
  `INSTALLED_APPS`).

Do not add new violations. New shared code goes in `core`; new state
transitions go in a service module inside one transaction.
