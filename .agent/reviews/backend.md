# Backend review

**Repo:** `/home/desterio/Documents/projects/hello` · **Reviewer:** backend subagent · **Date:** 2026-12-12
**Scope:** all Python source in `main/`, `user/`, `listing/`, `order/`, `payment/`, `core/`, migrations, admin, urls, serializers, views, services, permissions, authentication, checks, throttles, filters, plus the uncommitted diff and the new untracked files (`core/checks.py`, `payment/throttles.py`, `payment/migrations/0007_paymentintent_callback_safety.py`).

## Summary

The backend is a Django 5.2 + DRF app whose marketplace core (Property / Inquiry / PropertyOffer / Favorite) and M-Pesa payment-intent flow are reasonably well structured. The uncommitted work hardens payments (idempotency, callback token + identifier + provider-confirmation checks, sanitized callback payload, throttles), settings, image uploads, permissions and tests. That work is a genuine improvement and should be kept.

However there are still several correctness holes in the money paths and in the older order/profile code:

- Payment intents can get stuck in `pending`/`processing` forever. The partial unique constraint then blocks any new payment for the same offer, and a late *successful* M-Pesa callback is rejected because of the TTL check. There is no reconciliation command, no expiry sweep and no cancel endpoint.
- Deleting a listing either raises an unhandled `ProtectedError` (500) or silently cascade-deletes `Payment`/`Transaction` rows.
- Multi-item checkout always raises `IntegrityError` because `bulk_create` bypasses `OrderItem.save()` slug generation.
- `ProviderOfferUpdateView` PATCH without `status` raises `KeyError` (500).
- The M-Pesa `confirm()` HTTP request runs while holding a `select_for_update` row lock and an open DB transaction.
- Several order/profile endpoints are mis-wired or dead.

**Test status observed (run myself):**

```
$ SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py check
System check identified no issues (0 silenced).

$ SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py makemigrations --check --dry-run
No changes detected

$ SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py test
Ran 50 tests in 40.827s
FAILED (failures=2)
  FAIL payment.tests.PaymentApiTest.test_uncertain_gateway_response_remains_reconcilable  (503 != 202)
  FAIL user.tests.RegistrationApiTest.test_registration_rejects_common_passwords  ('password' not in {'non_field_errors': ...})
```

The two failures are analysed in the Tests section: the payment one is a **test bug**, the registration one is an **API-shape bug in the serializer**. Because the full suite fails, the `Quality` GitHub workflow (`.github/workflows/quality.yml`) is red.

---

## Findings index (ordered by severity)

| ID | Severity | Finding | Section |
|----|----------|---------|---------|
| B-01 | blocker | Payment-intent lifecycle locks offers out of retries and drops late successful callbacks | Bugs |
| B-02 | blocker | Listing deletion destroys payment history or 500s on `ProtectedError` | Data model |
| B-03 | high | Multi-item checkout always fails with `IntegrityError` | Bugs |
| B-04 | high | Provider offer PATCH without `status` → `KeyError` 500 | Bugs |
| B-05 | high | M-Pesa `confirm()` HTTP call inside a DB transaction/row lock | Bugs |
| B-06 | high | Test suite is red; CI quality workflow will fail | Tests |
| B-07 | high | Order endpoints are mis-wired (cart update, cancel, item detail) | Bugs |
| B-08 | medium | Profile `.get()` on non-unique FKs → `MultipleObjectsReturned` 500 | Bugs |
| B-09 | medium | Agent/Client serializer fields silently dropped; `AppointmentSerializer` crashes on instantiation | Bugs |
| B-10 | medium | Registration password errors are `non_field_errors`, not `password` | API design |
| B-11 | medium | Checkout is non-atomic and wipes the previous order | Bugs |
| B-12 | medium | Appointment / ChangeUserType / Verification flows are dead or incomplete | Missing implementation |
| B-13 | medium | `Transaction.date_paid` (`auto_now`) is rewritten on every save | Data model |
| B-14 | medium | Money precision is inconsistent and lossy (`IntegerField`, 10 vs 12 digits) | Data model |
| B-15 | medium | Owner phone numbers are exposed in public listing payloads | Security |
| B-16 | medium | `CustomUserAdmin` is a plain `ModelAdmin` → raw password edits | Security |
| B-17 | medium | Scoped throttles also throttle read endpoints | API design |
| B-18 | medium | M-Pesa callback throttle is IP-keyed and returns a non-M-Pesa 429 body | Security |
| B-19 | medium | New `core/checks.py` is never imported → cache check is dead | Missing implementation |
| B-20 | medium | No reconciliation/expiry sweep or cancel endpoint for intents | Missing implementation |
| B-21 | medium | Expired-callback test asserts the buggy stuck state | Tests |
| B-22 | medium | Significant test coverage gaps | Tests |
| B-23 | low | Favorite POST returns 201 for an existing favorite | Bugs |
| B-24 | low | Cart accepts quantity 0 and duplicate lines | Bugs |
| B-25 | low | `ProviderApplication` pending uniqueness only enforced in a serializer | Data model |
| B-26 | low | Tenant profile GET creates rows | Bugs |
| B-27 | low | `Notification` has no `(user, is_read)` index | Data model |
| B-28 | low | Pillow decompression-bomb error is not caught | Security |
| B-29 | low | `PropertySerializer.update` lost-update race; unreachable `stock`; dead `save_stock` | Bugs |
| B-30 | low | Slug generation couples listing→order/payment and can race | Data model |
| B-31 | low | CSRF enforcement uses private `_check_token` and skips origin/referrer checks | Security |
| B-32 | low | `USE_X_FORWARDED_PROTO` defaults False while production forces HTTPS redirects | Security |
| B-33 | low | Refresh cookie not path-scoped; logout hard-codes cookie names | Security |
| B-34 | low | `VerificationSerializer` allows mass assignment (latent) | Security |
| B-35 | low | Login throttle leaves zero headroom in the test suite | Tests |
| B-36 | low | API error shape is inconsistent (`{'error'}`, `{'detail'}`, bare strings, 403 vs 404) | API design |
| B-37 | low | Media files are not served in development | Missing implementation |
| B-38 | low | FCM devices are registered but no push is ever sent | Missing implementation |
| B-39 | low | Duplicate legacy/v1 routes and inconsistent versioning | Overreach |
| B-40 | low | Dead modules, artifacts, empty app and junk `INSTALLED_APPS` entry | Overreach |
| B-41 | low | `TimeStampedModel` is not abstract → junk table | Data model |
| B-42 | low | Unpinned, unused duplicate dependency `django-phone-field` | Overreach |
| B-43 | low | `api-auth/` is dead without `SessionAuthentication` | Overreach |
| B-44 | info | `CustomUserManager.create_user` has an unused `default` argument | Bugs |
| B-45 | low | `payment/filters.py` is unused and references a non-existent field | Overreach |

---

## Bugs

### B-01 · blocker · Payment-intent lifecycle can permanently lock an offer and drop late successful callbacks

**Where:** `payment/views.py:144-149`, `payment/views.py:245-247`, `payment/views.py:270-272`, `payment/models.py:68-72`

**What is wrong:**
1. `PaymentIntentView.create` looks for an active intent (`pending`, `processing`, `succeeded`) and returns it with 200 without considering `callback_expires_at`. Combined with the partial unique constraint `one_active_payment_intent_per_offer`, a single timed-out/uncertain attempt blocks every future payment for that offer forever.
2. `mpesa_callback` rejects callbacks after `callback_expires_at` with 400 **without changing the intent status**. A late but genuine successful callback is therefore never recorded.
3. A successful callback received while `PAYMENT_PROVIDER != 'mpesa'` returns 503 and also leaves the intent `processing`.
4. There is no expiry sweep and no cancel endpoint, so nothing ever releases the constraint.

**Evidence (executed against a throwaway DB):**
```
3. New payment attempt for offer with expired stuck intent: status=200
   data={'id': 'fa2aa431-...', 'offer_id': 1, ..., 'status': 'processing', ...}
4. Callback for expired intent: status=400
   intent status after expired callback: processing
D1. Success callback with PAYMENT_PROVIDER=disabled: status=503
   intent status after disabled-provider callback: processing
```
After this, `Payment.objects.filter(payment_intent=intent)` is empty and the user cannot start a new STK push for the offer.

**Fix:**
- Before the active-intent lookup, expire stale intents: `PaymentIntent.objects.filter(user=..., status__in=('pending','processing'), callback_expires_at__lte=now()).update(status='failed', failure_reason='expired')` (or exclude them from the active query and set `failed` in the same transaction).
- In the callback, do not reject a success callback on TTL alone. Either accept and verify it with `confirm()` (the token + checkout/merchant IDs + STK query already authenticate it), or mark the intent `failed` when rejecting and provide a reconciliation path that re-queries Safaricom.
- Mark the intent `failed` (or leave `processing` but retryable) when the provider is disabled.
- Add a management command `reconcile_payment_intents` that calls `confirm()` for stale `processing` intents and records the Payment/Transaction idempotently.

**Acceptance criteria:** after the callback TTL has passed, a new `POST /payment/intents/` with a new `Idempotency-Key` reaches the gateway (or returns a clear "previous attempt expired" error) instead of replaying the stuck intent; a late success callback either reconciles to `succeeded` with exactly one `Payment`/`Transaction`, or is recorded with a reason and reconciled by the command; no intent can remain `pending`/`processing` past TTL + sweep interval.

### B-03 · high · Multi-item checkout always raises `IntegrityError`

**Where:** `order/views.py:57-76`, `order/models.py:26-38`

**What is wrong:** `CheckoutView` builds `OrderItem` objects and calls `OrderItem.objects.bulk_create(...)`. `bulk_create` does not call `save()`, so `slug` stays `''`. With two or more cart items both rows get `slug=''`, violating `OrderItem.slug`'s unique constraint. The whole view is also not wrapped in a transaction, so the earlier `order.order_items.all().delete()` is already committed when the insert fails.

**Evidence (executed):**
```
multi-item checkout: EXCEPTION IntegrityError: UNIQUE constraint failed: order_orderitem.slug
order items: []
```

**Fix:** wrap the checkout in `transaction.atomic()`, and either generate a slug per item before `bulk_create`, or use `OrderItem.objects.create(...)` (or a `bulk_create` followed by per-row slug assignment). Also consider removing the slug from `OrderItem` entirely.

**Acceptance criteria:** a cart with 2+ items checks out with 201, creates one `OrderItem` per cart line each with a unique slug, empties the cart, and leaves the previous order intact on failure.

### B-04 · high · Provider offer PATCH without `status` crashes with `KeyError`

**Where:** `listing/views.py:385-397`

**What is wrong:** `ProviderOfferUpdateView.update` does `serializer = self.get_serializer(offer, data=request.data, partial=True)` and then reads `serializer.validated_data["status"]` directly. With `partial=True`, `status` is optional, so a request that only sends `provider_response` raises `KeyError` → 500.

**Evidence (executed):**
```
1. PATCH provider offer without status: EXCEPTION KeyError: 'status'
```

**Fix:** `new_status = serializer.validated_data.get('status')` and only run the accepted-offer check when `new_status == 'accepted'`. Optionally require `status` explicitly (400 if absent).

**Acceptance criteria:** `PATCH /api/v1/provider/offers/<pk>/ {"provider_response": "..."}` returns 200 and updates only the response; a missing `status` never produces a 500.

### B-05 · high · M-Pesa confirmation HTTP call runs inside a DB transaction and row lock

**Where:** `payment/views.py:236-280` (`with transaction.atomic()` at 236, `select_for_update()` at 238, `get_payment_gateway().confirm(intent)` at 275)

**What is wrong:** The callback opens a transaction, locks the intent row, then performs two network calls to Safaricom (`oauth/generate` and `stkpushquery`) with a timeout of 5 s connect + up to 15 s read. The row lock and the DB connection are held for up to ~20 s per callback. On SQLite this locks the whole database for writes. A burst of callbacks during an M-Pesa incident can exhaust DB connections/workers. The `confirm()` result is only used inside the transaction, so the network call could be done first.

**Fix:** read the intent identifiers (without a lock or in a short transaction), call `confirm()` outside any transaction, then re-open `transaction.atomic()`, re-select the intent `select_for_update()`, re-check status, and apply the result. Keep the token/identifier validation before the network call.

**Acceptance criteria:** no external HTTP request executes while a `select_for_update` lock or an open write transaction is held; concurrent duplicate callbacks still reconcile exactly once (verified by a test with two callbacks).

### B-07 · high · Order endpoints are mis-wired

**Where:** `order/urls.py:5-14`, `order/views.py:28-35`, `order/views.py:97-125`

**What is wrong:**
- `path('cart/update/', CartUpdateItemView)` but `CartUpdateItemView` has `lookup_field='slug'` and the URL provides no `slug` → DRF raises `AssertionError` (500).
- `path('order/cancel/', CancelOrderView)` is shadowed by the earlier `path('order/<slug:slug>/', OrderDetailView)`; `DELETE /order/order/cancel/` hits the detail view and returns 405. `CancelOrderView` is unreachable.
- `path('order/<slug:slug>/items/<int:id>/', OrderItemDetailView)` but `OrderItemDetailView` uses `lookup_field='slug'`; the `<int:id>` kwarg is never used → 404 for every request.

**Evidence (executed):**
```
5a. DELETE /order/order/cancel/: status=405
5b. GET /order/order/<slug>/items/<id>/: status=404
5c. PATCH /order/cart/update/: EXCEPTION AssertionError: Expected view CartUpdateItemView to be called with a URL keyword argument named "slug".
```

**Fix:** put `cart/update/<slug:slug>/` and `order/cancel/<slug:slug>/` in the URL conf (and before the generic detail route), or change the views to use `pk`. For the item detail either use `lookup_field='id'` or change the URL to `<slug:slug>`.

**Acceptance criteria:** all three endpoints return their documented success/error statuses instead of 405/404/500; add regression tests for each.

### B-08 · medium · Profile endpoints 500 when a user has more than one profile row

**Where:** `user/views.py:116-144`, `user/models.py:119-151`

**What is wrong:** `Owner`, `Agent` and `Client` are plain `ForeignKey`s to the user, but the profile views call `.get(owner=request.user)` / `.get(agent=...)` / `.get(customer=...)`. A second row makes `.get()` raise `MultipleObjectsReturned` (500). There is no DB uniqueness guaranteeing one profile per user.

**Evidence (executed):**
```
6. GET owner profile with duplicate owner rows: EXCEPTION MultipleObjectsReturned: get() returned more than one Owner -- it returned 2!
```

**Fix:** make these `OneToOneField`s (with migrations and data cleanup) or use `.filter(...).first()` plus explicit 404. Prefer OneToOne.

**Acceptance criteria:** a user can never have two profile rows (DB constraint), and the endpoint returns 200 for one row / 404 for none, never 500.

### B-09 · medium · Agent/Client serializer fields are silently dropped; `AppointmentSerializer` crashes

**Where:** `user/serializers.py:105-126`

**What is wrong:**
- `AgentSerializer.user = CustomUserSerializer(source='CustomUser.username', read_only=True)` and `ClientSerializer.tenant = ...(source='CustomUser.username')`: `Agent`/`Client` have no `CustomUser` attribute. Because the fields are read-only, DRF catches the `AttributeError` and skips the field (`SkipField`), so responses silently omit `user`/`tenant` (verified: the agent profile response has no `user` key).
- `AppointmentSerializer.user = CustomUserSerializer(source="user", read_only=True)` sets `source` equal to the field name, which DRF rejects at bind time with an `AssertionError` (verified: `AppointmentSerializer()` raises). It only stays latent because `AppointmentView` never instantiates the serializer.

**Fix:** use the real FK names (`source='agent'`, `source='customer'`), and remove the redundant `source='user'` in `AppointmentSerializer`.

**Acceptance criteria:** agent/client profile responses include the nested user object; `AppointmentSerializer()` instantiates without error.

### B-11 · medium · Checkout is non-atomic and destroys the previous order

**Where:** `order/views.py:46-76`, `order/models.py:12`

**What is wrong:** `Order.user` is a `OneToOneField`, so each user has exactly one order. `CheckoutView` reuses it and deletes all existing `OrderItem`s before inserting the new ones, with no `transaction.atomic()`. A failed insert (see B-03) loses the old items; two concurrent checkouts can interleave. Order history is impossible by design.

**Fix:** make `Order.user` a `ForeignKey` (or add an order number/status) so checkout creates a new order, wrap checkout in `transaction.atomic()`, and only clear the cart after the order is successfully created.

**Acceptance criteria:** checkout is atomic, creates a new order per checkout, preserves previous orders, and concurrent checkouts don't lose items.

### B-23 · low · Favorite POST returns 201 for an existing favorite

**Where:** `listing/views.py:133-141`

`get_or_create` returns the existing row but the view always responds 201. Return 200 for an existing favorite (or 201 only when created). Acceptance: repeated POST returns 200 and the count stays 1.

### B-24 · low · Cart accepts quantity 0 and duplicate lines

**Where:** `order/serializers.py:35-47`, `order/views.py:19-25`

`quantity=0` is accepted by `PositiveIntegerField` and creates a meaningless line (`line_total: 0`) - verified with `status=201`. Adding the same property twice creates two lines instead of merging. Fix: validate `quantity >= 1` and merge by `(cart, property)` (or add a unique constraint). Acceptance: quantity 0 → 400; adding the same property twice yields one line with summed quantity.

### B-26 · low · Tenant profile GET creates rows

**Where:** `user/views.py:147-159`

`get_object` uses `get_or_create` on a GET, so a read mutates the database - verified (`tenant before=0 after=1`). Move creation to registration/signals and return 404 on GET when absent. Acceptance: GET is side-effect free.

### B-29 · low · `PropertySerializer.update` lost-update race, unreachable `stock`, dead `save_stock`

**Where:** `listing/serializers.py:111-139`, `listing/models.py:103-112`

`instance.save(update_fields=[*editable_fields, 'updated_at'])` writes every editable field from the in-memory instance, including fields not present in the request, so a concurrent update can be overwritten with stale values. `stock` is in `editable_fields` but not in `Meta.fields`, so it can never be validated; `Property.save_stock` is never called. Fix: save only changed fields, add `stock` to the serializer or drop it, and remove `save_stock`. Acceptance: a PATCH of one field does not revert another field changed concurrently.

### B-44 · info · `CustomUserManager.create_user` has an unused `default` argument

**Where:** `user/models.py:10`

`def create_user(self, email, password=None, default='customer', **extra_fields)` - `default` is never used. Remove it or make it set `user_type`. Acceptance: signature matches call sites (`create_user(email=..., password=..., ...)`), no positional surprise.

---

## Security

### B-15 · medium · Owner phone numbers are exposed in public listing payloads

**Where:** `listing/serializers.py:52` (`owners = OwnerSerializer(many=True, read_only=True, source='owned_properties')`), `user/serializers.py:10-20`

`PropertySerializer` is returned by the anonymous listing endpoints, and `OwnerSerializer` includes `phone_number`. Any visitor can scrape owner phone numbers from every published listing. If contact details are intended to be public, make that explicit; otherwise remove/mask the field for anonymous users or expose it only through an authenticated contact endpoint.

**Acceptance criteria:** anonymous `GET /api/v1/listings/` does not return owner phone numbers; providers can still be contacted through the intended flow.

### B-16 · medium · `CustomUserAdmin` is not a `UserAdmin`

**Where:** `user/admin.py:4-8`, `user/admin.py:33`

Registering the custom user with a plain `ModelAdmin` means the admin edit form shows the hashed password in an editable text input. Typing a new password there stores it raw (the user can no longer log in) and there is no password-change form or fieldset handling. Fix: subclass `django.contrib.auth.admin.UserAdmin` (with custom `add_form`/`change_password_form` if needed). Acceptance: the admin password field is the standard "change password" link and raw passwords can never be saved.

### B-18 · medium · M-Pesa callback throttle is IP-keyed and returns a non-M-Pesa 429 body

**Where:** `payment/throttles.py:1-5`, `main/settings.py:120-135`, `payment/views.py:216-220`

`MpesaCallbackThrottle(AnonRateThrottle)` keys on the client IP at `60/minute`. All Safaricom callbacks arrive from a small set of IPs, so a legitimate burst (or retries during an incident) is throttled; DRF's 429 body `{"detail": "Request was throttled..."}` is not the `{"ResultCode": ...}` shape M-Pesa expects. Also `NUM_PROXIES`/`X-Forwarded-For` handling is not configured, so behind a proxy every request may share one bucket. Consider a higher/global limit, keying by token/checkout id for valid callbacks, and returning the M-Pesa-shaped body on 429. Acceptance: a burst of 100 valid callbacks is not throttled; invalid-token probing still is.

### B-28 · low · Pillow decompression-bomb error is not caught

**Where:** `listing/serializers.py:23-48`

`PillowImage.open(value)` can raise `Image.DecompressionBombError` (a plain `Exception`), which is not in the caught `(OSError, SyntaxError, ValueError)` tuple → 500 instead of a 400 validation error. Add `PillowImage.DecompressionBombError` (and consider lowering `PIL.Image.MAX_IMAGE_PIXELS`). Acceptance: a crafted bomb image returns 400.

### B-31 · low · CSRF enforcement uses a private API and skips origin/referrer checks

**Where:** `user/authentication.py:26-30`

`CsrfViewMiddleware(...)._check_token(request)` is a private method and performs only the token check, not `_check_referer` (the Origin/Referer verification that `process_view` does). Since the CSRF token itself is secret, this is defense-in-depth only, but relying on a private method is fragile across Django upgrades. Prefer a small `csrf_protect`-style wrapper or `CsrfViewMiddleware.process_view` with a dummy view, and document why only the token check is used. Acceptance: behavior is covered by a test and no private API is used.

### B-32 · low · `USE_X_FORWARDED_PROTO` defaults to False while production forces HTTPS redirects

**Where:** `main/settings.py:178`, `main/settings.py:227-228`

`SECURE_SSL_REDIRECT` defaults to `not DEBUG` (True in production) but `SECURE_PROXY_SSL_HEADER` is only set when `USE_X_FORWARDED_PROTO=True`, whose default was just changed to False. Behind a TLS-terminating proxy that doesn't set the header, Django sees HTTP and redirects forever. The README documents this, but the default combination is a deployment footgun; at minimum emit a system check warning when `not DEBUG` and `not USE_X_FORWARDED_PROTO`. Acceptance: a production check warns about the proxy configuration.

### B-33 · low · Refresh cookie not path-scoped; logout hard-codes cookie names

**Where**: `user/views.py:199-223`

Both auth cookies are set on `/`, so the long-lived refresh token is sent to every endpoint. Scope the refresh cookie to the refresh URL path. `logout_view` deletes `"sessionid"`/`"csrftoken"` by literal name instead of `settings.SESSION_COOKIE_NAME`/`settings.CSRF_COOKIE_NAME`. Acceptance: refresh cookie is only sent to the refresh endpoint; cookie deletion uses settings.

### B-34 · low · `VerificationSerializer` allows mass assignment (latent)

**Where:** `user/serializers.py:129-156`

`user`, `status` and `expires` are writable; `save()` toggles `is_verified` based on expiry. Today `VerificationView` does not use the serializer, so it is latent, but any future use would let a client set `expires` far in the future or verify another user's token. Make `user`, `status`, `expires`, `is_verified` read-only and verify only through the view. Acceptance: serializer cannot change user/expiry/status.

---

## Missing implementation

### B-12 · medium · Appointment / ChangeUserType / Verification flows are dead or incomplete

**Where:** `user/views.py:20-26` (`ChangeUserTypeView`), `user/views.py:166-172` (`AppointmentView`), `user/views.py:269-290` (`VerificationView`), `user/urls.py:21`, `user/urls.py:25`

- `ChangeUserTypeView` has no URL entry → unreachable.
- `AppointmentView` is a `GenericAPIView` with only a misspelled `get_objects()` helper and no `get`/`post`; every request is 405 (verified: `POST /user/appointment/` → 405). Nothing creates `Appointment`s.
- `VerificationView` consumes tokens, but **nothing in the codebase ever creates a `Verification` row or sends the token** (grep: only the model, serializer and view reference it). The endpoint is unusable end-to-end.

**Fix:** either implement the flows (create/verify tokens with expiry, wire the appointment create/list with validation, route the type-change view) or remove the dead views/models/routes. If kept, add tests for the happy path and expiry.

**Acceptance criteria:** every routed endpoint has a working implementation covered by a test, or is deleted.

### B-19 · medium · New `core/checks.py` is never imported (cache check never runs)

**Where:** `core/checks.py:1-15`, `core/apps.py:4-6`

`payment/checks.py` is wired via `PaymentConfig.ready()`, but `CoreConfig` has no `ready()` method, so the new `core.E001` check (require a shared cache when `DEBUG=False`) is dead. I verified it never fires: with `DEBUG=False` and `CACHE_URL` unset, `manage.py check` still passes even though the function would return an error. This matters because throttling silently degrades to per-process memory in production (which is exactly what the check is meant to prevent).

**Fix:** add `def ready(self): from . import checks  # noqa: F401` to `CoreConfig` (and an `# noqa` for the circular-import pattern), or register the check in `main` startup. Acceptance: `DEBUG=False CACHE_URL= manage.py check` fails with `core.E001`, while `DEBUG=True` or a Redis URL passes.

### B-20 · medium · No reconciliation/expiry sweep or cancel endpoint for intents

**Where:** `payment/models.py:8-15` (`cancelled` is never used), `payment/views.py` (no cancel action), no `management/commands/` anywhere

`PaymentGatewayError.uncertain` explicitly creates `processing` intents "needing reconciliation", but there is no code path that ever reconciles them, expires them, or cancels them. This is the counterpart of B-01.

**Fix:** add a management command (cron) that: expires intents past `callback_expires_at`; calls `confirm()` for `processing` intents with a checkout id and records success/failure idempotently; and an authenticated `POST /payment/intents/<id>/cancel/` that releases the active-intent constraint. Acceptance: a stuck intent can be resolved by the command or cancelled by its owner; tests cover both.

### B-37 · low · Media files are not served in development

**Where:** `main/urls.py`, `main/settings.py:290-291`

`MEDIA_URL`/`MEDIA_ROOT` are configured, but with `DEBUG=True` there is no `static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)` URL pattern. Uploaded listing images will 404 from the dev server. Acceptance: an uploaded image is fetchable at its `MEDIA_URL` in dev.

### B-38 · low · FCM devices are registered but no push is ever sent

**Where:** `listing/views.py:456-470`, `listing/serializers.py:141-154`

`FCMDevice`s are stored, but there is no `FCMDevice.objects.send_message(...)` anywhere; notifications are only DB rows + email. Either wire push sending (on the same `on_commit` hooks as the emails) or drop the device registration endpoint/dependency. Acceptance: a new inquiry sends an FCM push in a test, or the dead device feature is removed.

---

## Overreach

### B-39 · low · Duplicate legacy/v1 routes and inconsistent versioning

The same view is mounted twice or more, and versioning is inconsistent:
- `listing/urls.py`: `propertylist/` vs `api/v1/listings/`; `notifications` vs `api/v1/notifications/`; `notification/read` vs `api/v1/notifications/read/`.
- `user/urls.py`: `register/` vs `api/v1/auth/register/`; `login/` vs `api/v1/auth/login/`; `profile/tenant` vs `profile/tenant/` (both mount the same view).
- `payment/urls.py`: `payment` vs ``, `transactions` vs `transactions/`.
- `main/urls.py`: `api/token/` and `api/token/refresh/` both return 410 (fine as tombstones, but they are two names for the same dead endpoint).

**Recommendation:** keep one canonical `/api/v1/...` surface and either delete the legacy aliases or move them under an explicitly documented `/legacy/` prefix. Acceptance: each view is routed once; the frontend uses only canonical URLs.

### B-40 · low · Dead modules, artifacts, empty app and junk `INSTALLED_APPS` entry

- `listing/viewset.py` - entirely commented out.
- `listing/forms.py` - entirely commented out.
- `listing/drf.txt` - notes, not code.
- `user/npm.txt` - Windows Node install path + stray notes.
- `user/permissions.py` - empty file.
- `'frontend'` in `INSTALLED_APPS` (`main/settings.py:74`) - there is no Python app; it resolves to the Next.js directory as a namespace package (`apps.get_app_config('frontend')` works but has no models/apps.py).
- `listing/admin.py:21-31` - `PaymentAdmin`/`TransactionAdmin` are defined but never registered (and belong to `payment`).
- `core/models.py` `TimeStampedModel` is unused (see B-41).

**Recommendation:** delete all of the above except `'frontend'` (remove from `INSTALLED_APPS`). Acceptance: `grep` finds no references; `manage.py check` still passes.

### B-42 · low · Unpinned, unused duplicate dependency

`requirements.txt:1` has `django-phone-field[phonenumbers]` (unpinned) while `django-phonenumber-field==8.0.0` is also listed and is the one actually imported (`phonenumber_field`). `django-phone-field` provides `phone_field` and is never imported. Remove it and pin everything that remains. Acceptance: a fresh `pip install -r requirements.txt` has no duplicate phone packages and no unpinned direct dependencies.

### B-43 · low · `api-auth/` is dead without `SessionAuthentication`

`main/urls.py:10` exposes DRF's login/logout views, but `DEFAULT_AUTHENTICATION_CLASSES` contains only JWT-based classes, so a session created there cannot authenticate any API request. Either add `SessionAuthentication` (and think about CSRF implications) or remove the route. Acceptance: either the browsable API login works, or the route is gone.

### B-45 · low · `payment/filters.py` is unused and references a non-existent field

`PaymentFilters` filters `Payment.transaction_type`, but `Payment` has no such field (it lives on `Transaction`); it is also never wired to a view. Delete it or fix and wire it to `PaymentView`. Acceptance: no dead filter module.

---

## Tests

### B-06 · high · Test suite is red; CI quality workflow will fail

**Where:** `payment/tests.py:321-336`, `user/tests.py:143-161`, `.github/workflows/quality.yml`

**Observed:** `Ran 50 tests`, `FAILED (failures=2)`.

**Verdict 1 - `test_uncertain_gateway_response_remains_reconcilable` is a TEST bug.**
The test only sets `@override_settings(PAYMENT_PROVIDER="mpesa")` and patches `requests.Session`. It never provides the M-Pesa environment variables, so `_required_mpesa_environment()` (`payment/services.py:24-41`) raises `PaymentProviderNotConfigured` (a `PaymentGatewayError` with `uncertain=False`) before the mocked session is used. The view correctly maps that to 503 (`payment/views.py:174-181`). The mocked `requests.Timeout` is never reached.
**Fix:** add `@patch.dict("os.environ", {...})` with the same keys as `test_configured_mpesa_provider_starts_processing_intent` (or patch `_required_mpesa_environment`). Then `Session.get` raises `Timeout`, `start()` wraps it as `uncertain=True`, and the view returns 202.
**Acceptance:** the test passes for the right reason, and a second assertion checks that replaying the same idempotency key returns the same intent (the "remains reconcilable" contract).

**Verdict 2 - `test_registration_rejects_common_passwords` catches a CODE bug.**
`CustomUserSerializer.validate` (`user/serializers.py:30-38`) calls `django.contrib.auth.password_validation.validate_password`, which raises Django's `ValidationError`. DRF maps it to `non_field_errors` (`{'non_field_errors': ['This password is too common.']}`). The test expects `password`, which is the better client contract (the field is `password`).
**Fix:** validate in a field method instead:
```python
def validate_password(self, value):
    candidate = CustomUser(email=self.initial_data.get('email', ''), username=self.initial_data.get('username', ''), ...)
    validate_password(value, user=candidate)
    return value
```
(or catch Django's `ValidationError` in `validate()` and re-raise `serializers.ValidationError({'password': exc.messages})`).
**Acceptance:** `response.data['password']` is present for weak passwords, and valid registrations still return 201.

### B-21 · medium · Expired-callback test asserts the buggy stuck state

**Where:** `payment/tests.py:293-319`

`test_mpesa_callback_rejects_expired_intents` asserts 400 **and** `intent.status == "processing"`. That locks in the B-01 behavior where an expired intent can never be released or reconciled. Once B-01 is fixed, this test should assert that the intent is marked expired/failed (or reconciled) and that a retry is possible. Acceptance: the test encodes the fixed lifecycle, not the stuck one.

### B-22 · medium · Significant test coverage gaps

No tests cover: multi-item checkout (would have caught B-03), any order API endpoint (would have caught B-07), profile serializers (B-08/B-09), callback with wrong phone / duplicate receipt / `confirm()` returning False or raising / provider disabled (B-05, B-18), provider-application rejection and non-admin review (403), payment intent for expired offers, a valid image upload (only the oversized case), throttling, or the admin. Acceptance: add regression tests for each fixed finding; aim for at least one API test per routed view.

### B-35 · low · Login throttle leaves zero headroom in the test suite

`AuthenticationApiTest` performs exactly 5 logins (`self.login()` in 5 tests) and the `login` scope is `5/minute` keyed by anonymous IP. The locmem throttle cache persists across tests in one process, so the suite passes by exact count; adding one more login test will make unrelated tests fail with 429. Clear the cache in `setUp`/`tearDown` (`django.core.cache.cache.clear()`) or raise the test throttle rate. Acceptance: adding a login test doesn't break others.

---

## Data model

### B-02 · blocker · Listing deletion destroys payment history or 500s

**Where:** `payment/models.py:107-111` (`Payment.property_paid_for` is `CASCADE`), `payment/models.py:34-38` and `39-45` (`PaymentIntent.property_paid_for`/`offer` are `PROTECT`), `listing/views.py:85-108` (`PropertyDetailView` inherits `destroy`)

**What is wrong:** There is no protection on `Payment.property_paid_for`. Deleting a property cascade-deletes its `Payment` rows and their `Transaction` rows (verified: `payment survives property delete: False`, `transaction survives property delete: False`) - irreversible loss of financial records. If a `PaymentIntent` exists, the delete instead raises `ProtectedError`, which DRF does not handle → 500 (verified).

**Evidence (executed):**
```
2. DELETE listing with payment intent: EXCEPTION ProtectedError: ("Cannot delete some instances of model 'Property' because they are referenced through protected foreign keys: 'PropertyOffer.property', 'PaymentIntent.property_paid_for'.", ...)
payment survives property delete: False
transaction survives property delete: False
```

**Fix:** set `Payment.property_paid_for` to `PROTECT` (or `SET_NULL` with null=True if history must survive), and override `PropertyDetailView.destroy` (or add a DRF exception handler) to return 409 with a clear message on `ProtectedError`. Consider `OrderItem.property`/`CartItem.property` too.

**Acceptance criteria:** deleting a listing with any payment/intent/order history returns 409 and deletes nothing; deleting a listing with no history works; no `Payment`/`Transaction` row can be cascade-deleted by a property delete.

### B-13 · medium · `Transaction.date_paid` is rewritten on every save

**Where:** `payment/models.py:146`

`date_paid = models.DateTimeField(auto_now=True)` updates whenever the transaction is saved (verified: `date_paid changed on save: True`). A payment timestamp must be immutable. Use `auto_now_add=True` (or `default=timezone.now`) and add a separate `updated_at` if needed. Acceptance: editing a transaction's description does not change `date_paid`.

### B-14 · medium · Money precision is inconsistent and lossy

**Where:** `order/serializers.py:9` (`price_each = IntegerField(source="property.price")`), `order/serializers.py:38` (`property_price`), `payment/models.py:101` (`Payment.price max_digits=10`), `payment/models.py:145` (`Transaction.amount = IntegerField`), `payment/models.py:46` (`PaymentIntent.amount max_digits=12`)

- A property priced `1234.56` serializes as `price_each: 1234` (verified) while `line_total` keeps the decimals - the order API shows inconsistent totals.
- `Payment.price` has 10 digits while `PaymentIntent.amount`/`Property.price` have 12; a large amount would overflow on PostgreSQL at callback time.
- `Transaction.amount` is an integer and truncates decimals.

Use `DecimalField`/`SerializerMethodField` consistently and align `max_digits` across the money models. Acceptance: a 1234.56 property returns 1234.56 everywhere; a 12-digit amount can be persisted as a Payment.

### B-25 · low · `ProviderApplication` pending uniqueness only enforced in a serializer

**Where:** `user/serializers.py:79-85`, `user/models.py:112-117`

`validate()` checks for an existing pending application, but two concurrent POSTs (or admin/ORM writes) can create duplicates. Add a partial unique constraint `UniqueConstraint(fields=['user'], condition=Q(status='pending'))`. Acceptance: the second concurrent application fails at the DB level (and maps to 400).

### B-27 · low · `Notification` has no `(user, is_read)` index

**Where:** `listing/models.py:142-149`, `listing/views.py:413-423`

The list endpoint filters `user` + `is_read` and orders by `received_at`. Add `Index(fields=['user', 'is_read', 'received_at'])` (or at least `['user', 'is_read']`). Acceptance: the query plan uses the index.

### B-30 · low · Slug generation couples listing to order/payment and can race

**Where:** `listing/models.py:8-33`

`generate_unique_slug()` queries seven models across four apps for every save without a slug (7 extra queries), and two concurrent creates can still pick the same slug → `IntegrityError` from `save()` (no retry). It also references the global `Property` class while importing the others lazily. Prefer a single slug namespace (a dedicated `Slug` table or a UUID-based slug) or retry on `IntegrityError`. Acceptance: concurrent creation of two objects with empty slugs never raises; at most one query beyond the insert.

### B-41 · low · `TimeStampedModel` is not abstract → junk table

**Where:** `core/models.py:3-5`, `core/migrations/0001_initial.py`

The unused mixin is a concrete model, so the DB contains `core_timestampedmodel`. Add `class Meta: abstract = True` and a migration to drop the table. Acceptance: no `core_timestampedmodel` table.

---

## API design

### B-10 · medium · Registration password errors land in `non_field_errors`

See B-06 verdict 2. Beyond the test, the frontend (`frontend/app/libs/api.ts`) only reads `errorPayload.detail ?? response.statusText`, so any DRF validation error is shown as "Bad Request" - and `non_field_errors` is even harder to map. **Fix:** return field-scoped errors (`{'password': [...]}`) from the serializer, and consider adding a top-level `detail` for validation failures or teaching the client to render field errors. Acceptance: weak password → `{'password': [...]}`; duplicate email → `{'email': [...]}`; the UI can display both.

### B-17 · medium · Scoped throttles also throttle read endpoints

**Where:** `user/views.py:29-32`, `payment/views.py:96-99`, `main/settings.py:120-135`

`ScopedRateThrottle` is in `DEFAULT_THROTTLE_CLASSES`, so `throttle_scope` applies to every method of a view. `ProviderApplicationCreateView` is a `ListCreateAPIView` with scope `provider_application` (`3/day`): the frontend's `GET /user/api/v1/provider/applications/` on the provider page consumes the same 3/day budget as applications (evidence: `frontend/app/provider/listings/page.tsx:54,81`). After three page loads, the user cannot apply; after applying once, only two reads remain. `PaymentIntentView` (`5/min`) likewise throttles the intent list. **Fix:** override `get_throttles()` to apply scoped throttles only to unsafe methods (or use distinct scopes/classes). Acceptance: GET is throttled by the generic user rate only; POST keeps the tight scope.

### B-36 · low · Error shapes and status codes are inconsistent

- `user/views.py:277-286` returns `{'error': ...}` while the rest of the API uses `{'detail': ...}` or field errors.
- `listing/views.py:430-446` returns 403 for another user's notification (existence leak) while payment/offers return 404 for the same class of problem.
- `listing/views.py:454` returns `Response('No new notification')` (a bare JSON string) instead of an object.
- `listing/views.py:141` always 201 for favorites (B-23).
- `payment/views.py:179` returns 503 for "payments disabled" (could be 503, fine) and 202 with a body for uncertain.

**Fix:** standardize on `{'detail': ...}` for non-field errors and field-keyed dicts for validation; return 404 (not 403) for resources you don't own; return objects for action endpoints. Acceptance: a short API error-shape convention documented in the README and applied consistently.

---

## Keep, this is good

- **M-Pesa callback hardening** (`payment/views.py`): secret UUID token in the URL, exact `CheckoutRequestID` + `MerchantRequestID` matching, amount/phone/receipt validation, provider-side `confirm()` via STK Query before recording money, sanitized persisted payload, idempotent early return for repeated callbacks. The *design* is right even though the transaction boundary needs fixing (B-05).
- **Idempotency-Key requirement** with replay detection and 409 on key reuse with a different offer/phone (`payment/views.py:104-129`) and the DB unique constraint `unique_payment_intent_idempotency`.
- **Partial unique constraints** for one active intent per offer and unique non-empty `provider_reference` (`payment/models.py:62-82`).
- **Concurrency control for offer acceptance** (`select_for_update` on the offer and property, `listing/views.py:366-397`) and withdrawal.
- **Cookie JWT auth** with HttpOnly cookies, CSRF enforcement on unsafe cookie-authenticated requests, refresh rotation + blacklist, secure/same-site settings and validation (`user/authentication.py`, `user/views.py:206-243`, `main/settings.py:139-185`). Deprecated bearer endpoints return 410.
- **Settings hardening**: production `SECRET_KEY` validation, HSTS/SSL/secure cookies defaults, explicit CORS/CSRF origins, S3 configuration validation, logging (`main/settings.py`). `check --deploy` reports only the intentionally conservative HSTS subdomain/preload warnings (plus a weak-secret-key warning for the short throwaway key used during this review).
- **Payment fail-closed behavior**: disabled/unconfigured provider returns 503 and never records a Payment.
- **Image upload validation** (size, content type, Pillow format/dimensions/verify, filename normalization) and the serializer-level limits on images/features/price/currency.
- **Property permissions**: anonymous browse of published listings only; approved providers only for the workspace; object-level ownership for update/delete; moderation restricted to staff; provider applications reviewed by admins (`listing/permissions.py`, `user/permissions.py` usage).
- **Provider application workflow** with atomic approval/promotion and read-only fields.
- **Marketplace data model** for `Property`, `Inquiry`, `PropertyOffer`, `Favorite` with sensible indexes and unique constraints.
- **Query optimization** (`PROPERTY_PREFETCHES`, `select_related` in payment/order views).
- **Health endpoint** with a real DB check.
- **Test coverage that does exist** for permissions, payment idempotency, callback identifier mismatch, malformed payloads, oversized images and health.
- **Clean migration state**: `makemigrations --check --dry-run` reports no changes and every migration applies on a fresh database.

---

## Verification log

Commands run (all against the repo; DB writes only against `/tmp/opencode/review.sqlite3`):

```
SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py check                      # no issues
SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py makemigrations --check --dry-run  # no changes
SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py test                       # 50 tests, 2 failures
SECRET_KEY=... DEBUG=False PAYMENT_PROVIDER=mpesa ... manage.py check                # payment.E001/E003 fire
SECRET_KEY=... DEBUG=False (CACHE_URL empty) ... manage.py check                     # core.E001 does NOT fire (B-19)
SECRET_KEY=... DEBUG=False ... manage.py check --deploy                              # only HSTS/secret-key warnings
```

Throwaway probe scripts under `/tmp/opencode/` exercised the API with `APIClient` against a migrated temporary SQLite DB; outputs are quoted inline in the findings.
