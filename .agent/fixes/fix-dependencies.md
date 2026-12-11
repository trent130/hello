# Fix log: dependency security (S-01, S-12, A-17, B-42)

**Date:** 2026-12-12
**Scope:** `requirements.txt` (owned), one compatibility edit in `payment/serializers.py`.
**Not touched:** `frontend/package.json`, `main/settings.py`, payment/user/listing/order logic beyond the compatibility edit.

## Version changes (working-tree baseline -> new)

| Package | Old | New | Why |
| --- | --- | --- | --- |
| Django | 5.2.16 | **5.2.20** | 4 advisories, fixed in 5.2.17; latest 5.2.x patch |
| djangorestframework | 3.15.2 | **3.18.3** | 5 advisories, fixed in 3.17.2/3.18.2; latest 3.x |
| Pillow | 12.3.0 | **13.0.0** | 42 advisories, fixed in 13.0.0 (major required to clear them) |
| PyJWT | 2.13.0 | **2.15.1** | 15 advisories, fixed in 2.14.0/2.15.0 |
| urllib3 | 2.7.0 | **2.8.0** | 3 advisories, fixed in 2.8.0 |
| sqlparse | 0.5.4 | **0.6.1** | 9 advisories, fixed in 0.6.0 |
| certifi | 2024.8.30 | **2026.11.20** | 2 advisories, fixed in 2026.10.18 |
| django-storages[s3] | `>=1.14,<2` | **1.14.6** | pin (S-12) |
| psycopg[binary] | `>=3.2,<4` | **3.3.10** | pin (S-12) |
| gunicorn | unpinned | **27.0.1** | pin (S-12) |

Major bump: **Pillow 12 -> 13** was required (all 42 advisories only have fix 13.0.0). Compatibility checked: the only Pillow usage is `listing/serializers.py` (`Image.open`, `format`, `width`, `height`, `verify()`), all stable Pillow APIs; image-upload tests pass.

Every other entry was pinned with `==` to the version already installed in `.venv` (no behavior change): `asgiref==3.8.1`, `cffi==2.0.0`, `charset-normalizer==3.3.2`, `cryptography==50.0.0`, `django-cors-headers==4.4.0`, `django-filter==24.3`, `django-phonenumber-field==8.0.0`, `djangorestframework-simplejwt==5.5.1`, `idna==3.15`, `phonenumbers==8.13.47`, `pycparser==2.22`, `python-decouple==3.8`, `python-dotenv==1.2.2`, `requests==2.33.0`, `typing_extensions==4.12.2`, `tzdata==2024.2`, `whitenoise==6.7.0`, `fcm_django==2.2.1` (kept - feature decision belongs to another workstream).

## Removed packages (verified unused)

- `django-phone-field[phonenumbers]` (B-42) - duplicate phone stack, never imported.
- `channels==4.1.0`
- `django-crispy-forms==2.3`
- `django-widget-tweaks==1.5.0`

Evidence:

```
$ grep -rniE "crispy|widget_tweaks|channels|phone_field|django_phone" . \
    --exclude-dir=.venv --exclude-dir=node_modules --exclude-dir=.git --exclude-dir=.agent -l
./CODE_OF_CONDUCT.md          # prose ("community channels")
./frontend/.next/...          # build artifact
./requirements.txt            # the entries themselves
$ grep -rn "phone_field|phonenumber_field" --include=*.py
./user/models.py, user/migrations/*: from phonenumber_field...   # django-phonenumber-field only
$ pip show <each removed package> | grep Required-by
# all four: Required-by: (empty)
```

`INSTALLED_APPS` in `main/settings.py` contains none of them. They were also uninstalled from `.venv`
(`uv pip uninstall ...`) so the test run proves nothing silently depends on them. `uv pip check` reports
all installed packages compatible.

## Compatibility edit (required by the DRF upgrade)

`payment/serializers.py` (`PaymentIntentSerializer.Meta`):

```python
# DRF 3.18+ auto-generates a UniqueTogetherValidator for the partial
# `one_active_payment_intent_per_offer` constraint, ...
validators = []
```

DRF 3.18 now derives a `UniqueTogetherValidator` from conditional `UniqueConstraint`s
(`rest_framework/serializers.py::get_unique_together_validators`). The partial constraint on
`PaymentIntent.offer` made a replay with a *new* `Idempotency-Key` fail with 400
(`The fields offer must make a unique set.`) before `PaymentIntentView.create` could return the
existing active intent with 200 - breaking
`payment.tests.PaymentApiTest.test_configured_mpesa_provider_starts_processing_intent`.
The view already owns this workflow and catches `IntegrityError` from concurrent inserts, so the
database constraint remains the guard and the serializer-level duplicate check is skipped.
No behavior changed for other validations (`ruff check` passes; existing tests cover the flow).

## pip-audit

- **Before:** `Found 80 known vulnerabilities in 7 packages` (pillow 42, pyjwt 15, sqlparse 9,
  djangorestframework 5, django 4, urllib3 3, certifi 2).
- **After:** `No known vulnerabilities found` (`pip-audit -r requirements.txt`, pip-audit 2.10.1).
- Remaining advisories: none.

## Tests

| Run | Result |
| --- | --- |
| Before changes | `Ran 50 tests`, `FAILED (failures=2)`: `payment...test_uncertain_gateway_response_remains_reconcilable`, `user...test_registration_rejects_common_passwords` (documented baseline) |
| After install, before compatibility edit | `FAILED (failures=3)` - new failure `payment...test_configured_mpesa_provider_starts_processing_intent` (400 != 200), caused by the DRF 3.18 validator |
| Final | `Ran 50 tests`, `FAILED (failures=2)` - exactly the baseline failures, no new ones |

Also: `manage.py check` -> `System check identified no issues (0 silenced)`;
`makemigrations --check --dry-run` -> `No changes detected`.
