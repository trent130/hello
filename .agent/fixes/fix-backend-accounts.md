# Fix log - backend accounts / listing / core / settings

**Workstream:** `fix-backend-accounts` (merged from the backend review and the security audit)
**Date:** 2026-12-12
**Files:** `user/**`, `listing/**` (except `PropertyDetailView.destroy`), `core/**`,
`main/settings.py`, `main/urls.py`, `.env.example` (new settings appended only).

## Migrations

| App | Migration | Contents |
| --- | --- | --- |
| `user` | `0008_alter_agent_agent_alter_client_customer_and_more.py` | `RunPython` dedupe (keeps one Owner/Agent/Client row per user and one pending ProviderApplication), then `Owner.owner`, `Agent.agent`, `Client.customer` → `OneToOneField`, then `UniqueConstraint(user, condition=status='pending')`. |
| `listing` | `0008_notification_listing_not_user_id_6f1878_idx.py` | `(user, is_read, received_at)` index on `Notification`. |
| `core` | `0002_delete_timestampedmodel.py` | Drops `core_timestampedmodel` after `TimeStampedModel` became abstract. |

## Findings

### Fixed

| ID | What changed |
| --- | --- |
| **B-04** | `ProviderOfferUpdateView.update` reads `validated_data.get('status')`; a PATCH with only `provider_response` no longer raises `KeyError`. |
| **B-06** (registration half) | Password validation moved to `CustomUserSerializer.validate_password`, so Django's password errors land under `password`. The existing `RegistrationApiTest` now passes for the right reason. (The payment test is owned by the money workstream.) |
| **B-08** | `Owner.owner`, `Agent.agent`, `Client.customer` are `OneToOneField`s with a data-cleanup migration; profile views `.get()` can no longer raise `MultipleObjectsReturned` and return 404 when absent. |
| **B-09** | `AgentSerializer.user` uses `source='agent'`, `ClientSerializer.tenant` uses `source='customer'`; `AppointmentSerializer` no longer sets `source='user'` on its `user` field. |
| **B-10 / S-19 (partial)** | Duplicate email/username now surface under their field keys (DRF unique validators). Documented decision for S-19 below. |
| **B-15 / S-02** | `OwnerSerializer.phone_number` is a `SerializerMethodField` that returns the number only to the owner themselves or staff; anonymous listing payloads get `null`. Owner profile flow still shows the owner their own number. |
| **B-16 / S-07** | `CustomUserAdmin` subclasses `UserAdmin` with `CustomUserChangeForm`/`CustomUserCreationForm`; the change form uses `ReadOnlyPasswordHashField` and the add form uses `password1`/`password2`. |
| **B-19 / S-08** | `CoreConfig.ready()` imports `core.checks`; `core.E001` now fires with `DEBUG=False` and no `CACHE_URL`. The check is skipped when `TESTING` (Django forces `DEBUG=False` under the test runner, and the suite has no Redis). |
| **B-23** | Favorite POST returns 201 only when created, 200 for an existing favorite. |
| **B-25** | Partial unique constraint `unique_pending_provider_application`; `perform_create` maps a race `IntegrityError` to a 400. |
| **B-26** | `TenantProfileView` GET reads the row and returns 404 when absent; it no longer creates rows. Registration still creates the tenant. |
| **B-27** | `Notification` index on `(user, is_read, received_at)`. |
| **B-28 / S-20** | `ImageSerializer` catches `PIL.Image.DecompressionBombError` and returns a 400 validation error. |
| **B-29** | `PropertySerializer.update` only writes fields present in `validated_data` whose value changed (`update_fields`), avoiding lost updates; `Property.save_stock` deleted. `stock` stays a legacy, unexposed column. |
| **B-31 / S-18** | `enforce_csrf` uses the public `CsrfViewMiddleware.process_view` hook with a dummy view (token + Origin/Referer checks); the private `_check_token` call is gone. |
| **B-32 / S-09** | `USE_X_FORWARDED_PROTO` is a named setting; new `core.W001` warns when `DEBUG=False`, `SECURE_SSL_REDIRECT=True` and `SECURE_PROXY_SSL_HEADER` is unset. Defaults were not weakened. |
| **B-33 / S-10** | Refresh cookie is scoped to `reverse('api-auth-refresh')`; logout deletes `SESSION_COOKIE_NAME`, `CSRF_COOKIE_NAME`, and both auth cookies with their matching paths. |
| **B-34 / S-16** | `VerificationSerializer` makes `user`, `status`, `expires` (and `token`/`is_verified`/`created_at`) read-only. |
| **B-36 / S-14** | `NotificationAPIView` queryset is scoped to `request.user` (404 for other users, no 403 leak); `MarkAllAsReadView` returns `{'detail': ...}`; `VerificationView` uses `{'detail': ...}` instead of `{'error': ...}`. |
| **B-37** | `main/urls.py` serves `MEDIA_URL`/`MEDIA_ROOT` only when `DEBUG` and not `USE_S3`. |
| **B-38 / A-07** | `fcm_django` is in `INSTALLED_APPS` with `FCM_DJANGO_SETTINGS`; `FCMDeviceSerializer` was fixed (removed the non-model `action` field) and `/create/device/` is covered by tests. Push delivery is now wired into every notification path via `listing/notifications.py` (`FCM_PUSH_ENABLED`, default off until Firebase credentials are configured) - see Round 2. |
| **B-40** | Deleted `listing/viewset.py`, `listing/forms.py`, `listing/drf.txt`, `user/npm.txt`, empty `user/permissions.py`; removed dead `PaymentAdmin`/`TransactionAdmin` from `listing/admin.py`; removed `'frontend'` from `INSTALLED_APPS`. |
| **B-41** | `TimeStampedModel` is abstract and its table is dropped. |
| **B-43 / S-32** | Removed the dead `api-auth/` route (no `SessionAuthentication`). |
| **B-44** | Removed the unused `default='customer'` argument from `CustomUserManager.create_user`. |
| **A-06** | `'frontend'` removed from `INSTALLED_APPS`. |
| **S-21** | Slug generation uses `secrets.choice` instead of `random.choices` (bandit B311). |
| **S-22** | Device registration checks existing rows per user, is idempotent for the same user (200), and returns a generic 400 for a registration id owned elsewhere. |
| **S-23** | `EMAIL_BACKEND` defaults to SMTP when `DEBUG=False` and console in development (still env-overridable). |
| **S-28** | New `JWT_SIGNING_KEY` setting (defaults to `SECRET_KEY`) wired into `SIMPLE_JWT['SIGNING_KEY']`; documented in `.env.example`. |
| **S-30** | `DEFAULT_RENDERER_CLASSES` is JSON-only; `BrowsableAPIRenderer` is added only when `DEBUG`. |
| **S-34** | `ALLOWED_HOSTS` containing `*` raises `ImproperlyConfigured` when `DEBUG=False`. |
| **S-11 / B-17 (settings half)** | `NUM_PROXIES` is read from the environment and passed to DRF; `ProviderApplicationCreateView.get_throttles` applies the scoped throttle only to unsafe methods (4 GETs then a POST succeeds in the test). `JWT_SIGNING_KEY`/`NUM_PROXIES` appended to `.env.example`. |

### Partial

| ID | Status | Reason |
| --- | --- | --- |
| **S-15** (unpublished listing part) | Not fixed here | The cart serializer/view live in `order/**`, which this workstream is explicitly forbidden to touch (`CartItemSerializer.property = PrimaryKeyRelatedField(queryset=Property.objects.all())` still accepts drafts). The quantity-0/duplicate parts were already fixed by the money workstream. Needs an `order` owner: restrict the queryset to `moderation_status='published'`. |
| **S-19** | Documented decision | Registration keeps field-scoped errors (`email`/`username`) for usable UX, per B-10. Full enumeration resistance requires an always-successful response plus email verification, which is a product/email-infrastructure decision. The password errors no longer leak anything beyond the password policy. |
| **S-27** | Verified, no code change | `SECURE_HSTS_INCLUDE_SUBDOMAINS`/`SECURE_HSTS_PRELOAD` are already environment-driven with intentional `False` defaults (not forced on). `check --deploy` W005/W021 remain until every subdomain is HTTPS-only. |
| **B-17 / S-11** (payment intent list) | Not fixed here | `PaymentIntentView` is in `payment/views.py`, owned by the money workstream. It still has `throttle_scope = 'payment'` on the list view. Settings/`NUM_PROXIES` and the provider-application half are done. |

### Deferred (explicitly, with reason)

| ID | Reason |
| --- | --- |
| **S-26** | Argon2 needs a new dependency (`argon2-cffi`); dependency ownership is elsewhere. |
| **S-29** | `__Host-` cookie prefix is a breaking cookie rename. |
| **S-24** | Admin throttling needs an edge/design decision. |

## Tests added

- `user/tests.py` (18): refresh-cookie path, foreign-origin CSRF rejection, configured cookie names on logout; provider-application read/write throttle isolation, DB pending-uniqueness and duplicate 400; duplicate-email and successful-registration (tenant creation); profile nested user fields, 404 without profile, OneToOne integrity, `AppointmentSerializer` instantiation; tenant GET side-effect-free/404 and existing-row 200; verification read-only fields; admin password field read-only and add form password confirmation.
- `listing/tests.py` (10): decompression-bomb 400; changed-fields-only property update; notification index; anonymous owner phone hidden, owner profile phone visible; favorite idempotency; offer PATCH without status; notification 404 for another user; mark-all-read object response; device registration scoping/idempotency.
- `core/tests.py` (8): `core.E001` fires/passes matrix, `core.W001` proxy warning matrix, `frontend` not installed, `TimeStampedModel` abstract, `api-auth/` removed.

## Commands and results

```
SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py check
  System check identified no issues (0 silenced).

SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py makemigrations --check --dry-run
  No changes detected

.venv/bin/ruff check user listing core main/settings.py main/urls.py
  All checks passed!

SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py test user listing core
  Ran 70 tests ... OK

SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py test
  Ran 119 tests ... OK

DEBUG=False SECRET_KEY=<long> ALLOWED_HOSTS=example.com CACHE_URL= ... manage.py check
  ERRORS: core.E001 (cache)  WARNINGS: core.W001 (proxy/TLS)

DEBUG=False SECRET_KEY=<long> ALLOWED_HOSTS='*' ... manage.py check
  ImproperlyConfigured: ALLOWED_HOSTS must not contain '*' when DEBUG is False.
```

## Round 2

Reviewer verdict: FAIL on **B-38** only (A-07 half was accepted).

### B-38 - fixed (push delivery wired)

- New `listing/notifications.py`:
  - `send_push_notification(user, message, data=None)` - iterates `FCMDevice.objects.filter(user=user, active=True)`, calls `device.send_message(messaging.Message(...))`, counts deliveries. It is a no-op returning `0` when `FCM_PUSH_ENABLED` is off (the default) or the user has no devices, and every delivery error is logged (`listing.notifications` logger) instead of raised so Firebase can never break the business flow.
  - `queue_push_notification(...)` - schedules the send with `transaction.on_commit`, matching the existing email hooks.
- Wired at all five `Notification` creation sites in `listing/views.py`: inquiry created, provider replied to an inquiry, offer created, seeker withdrew an offer, provider updated an offer.
- New setting `FCM_PUSH_ENABLED` (`main/settings.py`, default `False`, env-overridable) documented in `.env.example`: push stays a no-op until Firebase credentials are configured; enabling it is an operator decision. The device feature was kept (not removed).
- Tests (4, in `listing/tests.py::PushNotificationTest`, commit callbacks captured with `captureOnCommitCallbacks`):
  - inquiry with two devices → `send_message` called twice;
  - accepted offer → push sent once to the seeker's device;
  - `send_message` raising → request still 201, both attempts logged, `Notification` row still created;
  - push disabled → `send_message` never called.

### Verification (round 2)

```
.venv/bin/ruff check listing/notifications.py listing/views.py listing/tests.py main/settings.py
  All checks passed!

SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py check
  System check identified no issues (0 silenced).

SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py makemigrations --check --dry-run
  No changes detected

SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py test user listing core
  Ran 74 tests ... OK

SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py test
  Ran 123 tests ... OK
```
