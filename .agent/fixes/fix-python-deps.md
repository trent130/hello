# Fix log: Python dependency bumps (Dependabot)

**Date:** 2026-12-12
**Scope:** `requirements.txt`, canonical Django version in `AGENTS.md`/`README.md`.
**Not touched:** `frontend/**`, `.github/**`, `payment/**` behavior, `.venv` interpreter (Python 3.12.13).

## Method

Baseline: `SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py test` → **122 tests, OK**
(Django 5.2.20). Each bump was applied alone, installed with
`uv pip install --python .venv/bin/python -r requirements.txt`, then gated on
`manage.py check` + full suite (+ `makemigrations --check --dry-run` where models were
involved, `make schema-check` for Django). `pip-audit -r requirements.txt` was run after
each decision; it reported **No known vulnerabilities found** at every step.

## Decisions

| Package | Old → New | Decision | Evidence |
| --- | --- | --- | --- |
| cffi | 2.0.0 → **2.1.1** | taken | check clean, 122 tests OK |
| typing_extensions | 4.12.2 → **4.16.0** | taken | check clean, 122 tests OK |
| django-phonenumber-field | 8.0.0 → **9.0.0** | taken | check clean, `No changes detected`, 122 tests OK |
| fcm_django | 2.2.1 → **3.2.1** | taken | check clean, `No changes detected`, 122 tests OK |
| Django | 5.2.20 → **6.1.4** | taken | check clean, `No changes detected`, 122 tests OK, `make schema-check` unchanged |
| asgiref | 3.8.1 → **3.13.0** | taken (required by Django 6.1.4) | `uv pip check` all compatible |

Nothing was reverted or deferred.

## Compatibility notes

- **django-phonenumber-field 9.0.0** – the only usage is
  `user/models.py` `PhoneNumberField(blank=True, null=True)` plus historical migrations;
  no serializer usage. Model state is unchanged (`makemigrations --check` clean).
- **fcm_django 3.2.1** – no code edits needed. Verified against the installed 3.x API:
  `FCMDevice.send_message(message, app=None, **kwargs)` still accepts a
  `firebase_admin.messaging.Message` (used in `listing/notifications.py`); the model
  fields used by `FCMDeviceSerializer` (`user`, `registration_id`, `name`, `device_id`,
  `type`, `date_created`, `active`) are unchanged; the `FCM_DJANGO_SETTINGS` keys in
  `main/settings.py` (`DEFAULT_FIREBASE_APP`, `ONE_DEVICE_PER_USER`,
  `DELETE_INACTIVE_DEVICES`) still exist.
- **Django 6.1.4** – required a newer `asgiref` than pinned (Django 6.1.4 declares
  `asgiref>=3.9.1`); `asgiref==3.13.0` is the only requirements change beyond the
  Dependabot pin. No backend code changes were needed. One deprecation warning remains:
  `RemovedInDjango2028Warning: The EMAIL_BACKEND setting is deprecated. Migrate to
  MAILERS before Django 2028.` Not changed here (migration is a behavior change and is
  due by 2028, not by this bump).
- Fallback was not needed: the latest 5.2.x is 5.2.20, already pinned.

## Final state

```
$ uv pip install -r requirements.txt     # no changes
$ uv pip check                          # All installed packages are compatible
$ manage.py check                       # System check identified no issues
$ manage.py makemigrations --check --dry-run   # No changes detected
$ manage.py test                        # Ran 122 tests ... OK
$ pip-audit -r requirements.txt          # No known vulnerabilities found
$ make schema-check                     # docs/openapi.yaml unchanged
```
