# Verification: fix-python-deps (Dependabot bumps, Django 6.1.4)

**Reviewer:** independent subagent (did not write these changes)
**Date:** 2026-12-12
**Scope files:** `requirements.txt`, backend code/settings compatibility edits, `AGENTS.md`/`README.md` version lines, `.agent/fixes/fix-python-deps.md`
**Starting point:** `git status` showed a dirty tree shared with a concurrent frontend upgrade. Only backend scope files were judged; `frontend/**`, `.github/workflows/quality.yml`, `Makefile` and `frontend/Dockerfile` were ignored as instructed.

## VERDICT: PASS

Every acceptance criterion was verified by execution on the final tree. No blocking findings.

## Evidence

### 1. Every pin installed, no duplicates, nothing missing

Parsed all 39 pinned entries in `requirements.txt` against the installed distributions (`pip list --format=json`) with a canonicalized-name check:

```
pins checked: 39
duplicates: none
all pins match installed versions
```

`uv pip install --dry-run -r requirements.txt`:

```
Checked 39 packages in 36ms
Would make no changes
```

Every bumped pin is present in `.venv`: `cffi==2.1.1`, `typing_extensions==4.16.0`, `django-phonenumber-field==9.0.0`, `fcm-django==3.2.1`, `Django==6.1.4`, `asgiref==3.13.0`.

### 2. `uv pip check` and Django checks

`uv` is not inside `.venv` (it lives at `~/.local/bin/uv`), so it was invoked from there:

```
$ ~/.local/bin/uv pip check --python .venv/bin/python
Checked 98 packages in 1ms
All installed packages are compatible
EXIT=0

$ SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py check
System check identified no issues (0 silenced).
EXIT=0

$ SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py makemigrations --check --dry-run
No changes detected
EXIT=0
```

### 3. Full suite

Run by the reviewer on the final tree:

```
$ SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py test
Found 122 test(s).
...
Ran 122 tests
OK
```

Matches the expected 122 OK.

### 4. pip-audit

```
$ .venv/bin/python -m pip_audit -r requirements.txt
No known vulnerabilities found
EXIT=0
```

### 5. OpenAPI schema unchanged

```
$ make schema-check
.venv/bin/python manage.py spectacular --file docs/openapi.yaml --validate
...
git diff --exit-code -- docs/openapi.yaml
EXIT=0
```

12 schema-generation warnings (pre-existing `get_seeker_name`/`get_owners` type-hint warnings and the legacy `/payment/transactions` operationId collision) but no diff in `docs/openapi.yaml`.

### 6. Risky-bump probes

**Django 6.1.4** - suite re-run with `-W default` and deprecation output filtered:

```
$ SECRET_KEY=dev-only DEBUG=True .venv/bin/python -W default manage.py test 2>&1 | grep -i deprecat | sort -u
./manage.py:18: RemovedInDjango2028Warning: The EMAIL_BACKEND setting is deprecated. Migrate to MAILERS before Django 2028.
```

Only one warning, and it is the one already documented in the fix log; it is not due until Django 2028 and the migration would be a behavior change outside this bump. Grepped the codebase for APIs removed in Django 6 (`django.utils.timezone.utc`, `index_together`, `NullBooleanField`, `providing_args`, `CheckConstraint(check=`, `DEFAULT_FILE_STORAGE`, `STATICFILES_STORAGE`, `USE_L10N`, `make_random_password`, `django.conf.urls.url`, `ugettext`, `force_text`, `smart_text`): the only hit was `payment/services.py:101,175`, which uses the stdlib `datetime.timezone.utc` (imported as `datetime_timezone` from `datetime`), not the removed Django alias. `main/settings.py` uses the modern `STORAGES` setting and contains none of the removed settings; `manage.py check` is clean.

**fcm-django 3.2.1** - installed API inspected with Django configured:

```
send_message: (self, message: firebase_admin._messaging_encoder.Message,
               app: Optional[ForwardRef('firebase_admin.App')] = None,
               **more_send_message_kwargs) -> firebase_admin.messaging.SendResponse
```

`listing/notifications.py` calls `device.send_message(messaging.Message(...))`, which matches. The `FCM_DJANGO_SETTINGS` keys used in `main/settings.py` (`DEFAULT_FIREBASE_APP`, `ONE_DEVICE_PER_USER`, `DELETE_INACTIVE_DEVICES`) all exist in the 3.2.1 defaults. Targeted test:

```
$ SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py test listing.tests.PushNotificationTest -v 2
Ran 4 tests in 0.813s
OK
```

**django-phonenumber-field 9.0.0** - the only non-migration usage is `user/models.py:4` (`PhoneNumberField(blank=True, null=True)`). No serializer usage. `makemigrations --check` reports no changes. User app suite:

```
$ SECRET_KEY=dev-only DEBUG=True .venv/bin/python manage.py test user
Ran 22 tests in 4.853s
OK
```

**asgiref 3.13.0** - the only pin anywhere in the repo is `requirements.txt:3` (grepped `*.txt`, `*.toml`, `*.yml`, `*.yaml`, `Dockerfile*`, `*.cfg`, `*.in` outside `.venv`/`node_modules`); nothing pins 3.8.1. `uv pip check` reports all packages compatible.

### 7. Migration state unchanged

`git status --short` shows no new/modified/deleted migration files.

### 8. No unrelated changes smuggled in

Backend-side diff is exactly the six Dependabot pins in `requirements.txt` (cffi, typing_extensions, django-phonenumber-field, fcm_django, Django, asgiref) plus version-line edits in `AGENTS.md`/`README.md`. No backend code or settings files changed. `.agent/fixes/fix-python-deps.md` documents the method and decisions.

## Non-blocking notes

- `EMAIL_BACKEND` deprecation (`RemovedInDjango2028Warning`) remains, as documented; not a failure of this workstream.
- Historical version strings remain in migration headers (`# Generated by Django 5.x`) and `CHANGELOG.md`; these are records of past releases and should not be rewritten.
- The one-at-a-time process cannot be reconstructed from a dirty working tree (no commits); the reviewer verified the final state against every gate instead.
- `README.md` still carries the old frontend version line (Node 20 / Next.js 14 / React 18) while `AGENTS.md` says Node 22 / Next.js 16 / React 19. This concerns the concurrent frontend workstream, not the Django/backend claims, and is not flagged here.
