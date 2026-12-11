# Verification: fix-dependencies (S-01, S-12, A-17, B-42)

**Reviewer:** independent subagent (did not write these changes)
**Date:** 2026-12-12
**Scope files:** `requirements.txt`, `payment/serializers.py` (compat edit only), `.agent/fixes/fix-dependencies.md`
**Starting point:** `git status` at review time showed the expected dirty tree (`requirements.txt` and `payment/serializers.py` modified, `.agent/` untracked) plus concurrent backend/frontend edits from other workstreams. Those were ignored; only the scope files were judged.

## VERDICT: PASS

Every acceptance criterion was verified by execution. No blocking findings.

## Evidence

### 1. S-01: pip-audit (executed)

```
$ .venv/bin/python -m pip_audit --version
pip-audit 2.10.1
$ .venv/bin/python -m pip_audit -r requirements.txt
No known vulnerabilities found
EXIT=0
```

No remaining advisories, so no transitive exceptions need documenting.

### 2. S-12: pins match the environment

Parsed all 28 lines of `requirements.txt` against installed distributions (`pip list --format=freeze`):

```
28 pinned entries
Mismatches: none
$ .venv/bin/python -m pip check
No broken requirements found.
```

- No duplicate entries (`sort | uniq -d` empty), no unpinned/unescaped lines (`grep -cvE '...=='` = 0).
- `django-storages[s3]==1.14.6`, `psycopg[binary]==3.3.10`, `gunicorn==27.0.1` are pinned (previously ranges/unpinned).
- Removed packages are no longer installed: `channels`, `django-crispy-forms`, `django-widget-tweaks`, `django-phone-field` absent from `pip list`; only one phone stack remains (`django-phonenumber-field` + `phonenumbers`).

### 3. A-17/B-42: removed packages truly unused

```
$ grep -rniE "crispy|widget_tweaks|channels|phone_field|django_phone" . \
    --exclude-dir=.venv --exclude-dir=node_modules --exclude-dir=.git --exclude-dir=.next --exclude-dir=.agent -l
./CODE_OF_CONDUCT.md      # prose only ("community channels")
```

Targeted import/template-tag grep (`import/from channels|crispy_forms|widget_tweaks|phone_field`, `load crispy_forms_tags|widget_tweaks`, quoted app names) returned **zero** matches. `main/settings.py` `INSTALLED_APPS` contains none of them, and `main/asgi.py` is plain `get_asgi_application()` (no Channels).

Kept packages are still used:
- `phonenumber_field` comes from `django-phonenumber-field` (`user/models.py:4`, user migrations).
- `fcm_django` imported in `listing/serializers.py:9` and `listing/views.py:20`.

`django-daraja` (also dropped from requirements) has zero references anywhere and is not installed; consistent with the working tree.

### 4. Compatibility edit in `payment/serializers.py`

`git diff -- payment/serializers.py` contains exactly one hunk: the explanatory comment plus `validators = []` in `PaymentIntentSerializer.Meta`. Nothing else changed.

- The DB constraint still exists: `payment/models.py` declares `one_active_payment_intent_per_offer` (`UniqueConstraint(fields=['offer'], condition=Q(status__in=('pending','processing','succeeded')))`) and `payment/migrations/0006_paymentintent_one_active_payment_intent_per_offer.py:19` applies it.
- `PaymentIntentView.create` (`payment/views.py`) still handles replay by `Idempotency-Key` (returns 200, lines 117-129) and wraps creation in `try/except IntegrityError` that falls back to the idempotency-key row, then the active intent, and re-raises otherwise (lines 160-170).
- The remaining `Meta.validators = []` side effect is acceptable: `user`/`idempotency_key` are not serializer fields, and `provider_reference`/`callback_token` are read-only, so no other serializer-level uniqueness check was being relied on.

### 5. Django checks and migrations

```
$ SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py check
System check identified no issues (0 silenced).
EXIT=0
$ SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py makemigrations --check --dry-run
No changes detected
EXIT=0
```

### 6. Tests vs the documented baseline

Payment app (`manage.py test payment`):

```
Ran 13 tests in 7.101s
FAILED (failures=1)
FAIL: test_uncertain_gateway_response_remains_reconcilable (503 != 202)
```

Full suite (`manage.py test`):

```
Ran 50 tests in 42.524s
FAILED (failures=2)
FAIL: payment.tests.PaymentApiTest.test_uncertain_gateway_response_remains_reconcilable  (503 != 202)
FAIL: user.tests.RegistrationApiTest.test_registration_rejects_common_passwords       ('password' not in non_field_errors)
```

Exactly the two documented baseline failures, no new ones. In particular
`test_configured_mpesa_provider_starts_processing_intent` passes, confirming the DRF 3.18
validator workaround is what keeps the intended 200-replay behavior.

### 7. Unused-package probe

No direct pin is dead weight:

| Package | Why it stays |
| --- | --- |
| `gunicorn` | production WSGI server (runtime, not imported) |
| `psycopg[binary]` | PostgreSQL driver used in Docker/production |
| `whitenoise` | staticfiles storage + middleware in `main/settings.py` |
| `django-storages[s3]` | S3 storage backends in `main/settings.py` |
| `fcm_django` | imported by `listing` |
| `python-dotenv` | `import dotenv` in `main/settings.py:16` |
| `requests` | imported by `payment/services.py:7` and `payment/tests.py:4` |
| `asgiref`, `sqlparse`, `tzdata` | Django runtime dependencies |
| `PyJWT`, `cryptography`, `cffi`, `pycparser`, `typing_extensions`, `urllib3`, `certifi`, `idna`, `charset-normalizer` | transitive (simplejwt/firebase-admin/requests) |

## Non-blocking notes

- `fcm_django` and `gunicorn` sit at the end of `requirements.txt` rather than in alphabetical order (cosmetic only).
- `phonenumbers` is pinned as its own line instead of using `django-phonenumber-field[phonenumbers]`; it is still a single phone stack and the pin is explicit, so this is fine.
- The local `.venv` runs Python 3.14 (per test tracebacks); AGENTS.md allows this, and CI/Docker use 3.12.
