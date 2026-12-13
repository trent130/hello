# Verification - edge-fix-listing workstream

**Reviewer:** independent review subagent (did not write the changes)
**Worktree:** `/home/desterio/.local/share/opencode/worktree/f82fd0/edge-fix-listing`
**Branch:** `fix/edge-listing` (head `87b72cc`) based on `ee15b51`
**Date:** 2026-12-14
**Sources read:** `AGENTS.md`, `.agent/fixes/edge-fix-listing.md`,
`.agent/reviews/edge-api-input.md` (EI-02, EI-04, EI-05..EI-12),
`.agent/reviews/EDGE-CASES.md` (WT-LISTING section).

## Verdict: PASS

No blocking finding. One residual (non-blocking) observation is recorded at the
end: a sibling free-text filter (`city`) still reaches the SQLite LIKE limit,
which the fix log explicitly scopes out of EI-04.

## 1. Change scope

`git status` is clean. `git diff ee15b51..fix/edge-listing --stat`:

```
 .agent/fixes/edge-fix-listing.md |  62 ++++++++++++++
 core/tests.py                    |   8 +-
 core/views.py                    |   4 +-
 listing/filters.py               |   3 +-
 listing/serializers.py           |  31 +++++++
 listing/tests.py                 | 174 +++++++++++++++++++++++++++++++++++++++
 listing/views.py                 |  16 ++--
 7 files changed, 286 insertions(+), 12 deletions(-)
```

Every changed file is inside `listing/**` or `core/**` plus the fix log. No
migration, settings, dependency or frontend change. PASS.

## 2. Static checks

Run from the worktree with the shared venv
(`/home/desterio/Documents/projects/hello/.venv/bin/python`):

| Check | Command | Result |
| --- | --- | --- |
| Django checks | `manage.py check` (`SECRET_KEY=dev-only DEBUG=True`) | `System check identified no issues (0 silenced).` |
| Migration drift | `manage.py makemigrations --check --dry-run` | `No changes detected` |
| Lint | `ruff check listing core` | `All checks passed!` |
| OpenAPI schema | `manage.py spectacular --file /tmp/... --validate` then `diff` against `docs/openapi.yaml` | schema identical (only pre-existing drf-spectacular warnings) |

`ruff format --check` on the changed files reports that `core/views.py` and
`listing/filters.py` would be reformatted, but the same two files fail on the
`ee15b51` baseline too (single quotes / 2-space indent are pre-existing). The
fix introduced no new formatting violation.

## 3. Test suites (run by the reviewer)

- `manage.py test listing core` -> **71 tests, OK** (25.8 s)
- `manage.py test` (full suite) -> **131 tests, OK** (47.7 s)

Both match the fix log's evidence and are green.

## 4. Attacks reproduced against the fixed tree

Standalone scripts using `APIClient` on a throwaway DB
(`DB_NAME=/tmp/opencode/review-listing.sqlite3`, `MEDIA_ROOT=/tmp/opencode/review-media`),
with staff / owner-provider / other-provider / seeker fixtures and published +
pending-review listings.

**EI-02 - moderation (`PATCH` and `PUT /api/v1/listings/<slug>/moderate/`, staff)**

| Body | Expected | Actual |
| --- | --- | --- |
| `null` | 400 | 400 `non_field_errors: No data provided` |
| `[]` | 400 | 400 `Expected a dictionary, but got list` |
| `{"moderation_status": ["published"]}` | 400 | 400 invalid choice |
| `{"moderation_status": "bogus"}` | 400 | 400 invalid choice |
| `{"moderation_status": null}` | 400 | 400 `may not be null` |
| `{}` | 400 | 400 `required` |
| `{"moderation_status": "published"}` | 200, DB updated | 200, `moderation_status=published`, `moderated_by=staff` |

Invalid bodies leave the row untouched. PASS.

**EI-04 - search length (`GET /api/v1/listings/`, anonymous)**

| Query | Expected | Actual |
| --- | --- | --- |
| `search=<60,000 chars>` | 400 | 400 (`search` field error) |
| `search=Nairobi` | 200 | 200 |
| `search=<100 chars>` | 200 | 200 |
| `search=<101 chars>` | 400 | 400 |

The same cap applies to `/propertylist/` (60k -> 400) and
`/api/v1/provider/listings/` (60k -> 400, normal term -> 200), because both use
`PropertyFilter`. Normal long-but-legitimate terms (100 chars) still work. PASS.

**EI-06 / EI-07 - numeric bounds (`POST /api/v1/listings/`, provider)**

| Input | Expected | Actual |
| --- | --- | --- |
| `bedrooms=99999` | 400 | 400 (max 100 message) |
| `bedrooms=-1` | 400 | 400 (min value) |
| `bedrooms=101` | 400 | 400 |
| `bedrooms=100` | 201 | 201 |
| `bedrooms=null` | 400 | 400 |
| `bathrooms="-1.5"` | 400 | 400 |
| `bathrooms=101` | 400 | 400 |
| `bathrooms="100.5"` | 400 | 400 |
| `bathrooms=100` | 201 | 201 |
| `bathrooms=null` | 400 | 400 |

The edges are exact: 100 accepted, 101 rejected. PASS.

**EI-08 - detail visibility (`GET /api/v1/listings/<pending slug>/`)**

| Actor | Expected | Actual |
| --- | --- | --- |
| anonymous | 404 | 404 |
| other approved provider | 404 | 404 |
| owner provider | 200 | 200 |
| staff | 200 | 200 |

The change is scoped to `is_staff`: non-staff providers keep the
published-or-own queryset. PASS.

**EI-09 - health**

| Request | Expected | Actual |
| --- | --- | --- |
| `HEAD /health/` | 200, empty body | 200, `b""` |
| `GET /health/` | 200 | 200 |
| `POST /health/` | 405 | 405 |
| `HEAD /health/` with DB forced to raise `DatabaseError` | 503 | 503 |
| `GET /health/` with DB forced to raise `DatabaseError` | 503 | 503 |

HEAD still executes the database check (mocked failure returns 503); it is not a
body-stripping shortcut. PASS.

**EI-10 - device registration (`POST /create/device/`, provider)**

| `registration_id` | Expected | Actual |
| --- | --- | --- |
| 2000 chars | 400 | 400 |
| 1025 chars | 400 | 400 |
| 1024 chars | 201 | 201 |

PASS (the password half is `user/**` and belongs to the auth workstream).

**EI-11 - provider `status` rule**

| Action | Expected | Actual |
| --- | --- | --- |
| provider PATCH `status=sold` | 400 | 400 `Only staff can mark a listing as sold.` |
| provider POST `status=sold` | 400 | 400 |
| provider PATCH `status=available` / `pending` | 200 | 200 |
| provider `status=null` / `"SOLD"` / `"sold "` | 400 | 400 |
| staff PATCH `status=sold` (canonical and legacy URL) | 200, stored | 200, stored |
| staff POST `status=sold` (provider endpoint) | 201 | 201 |

The rule is enforced on create and update, in every view that uses
`PropertySerializer`, and staff keep full control. It is documented in the fix
log (the workstream's allowed paths exclude `docs/`). PASS.

**EI-05 / EI-12** - EI-05 documented only (no code), with the recommended 308
follow-up; EI-12 deferred with a written reason. No code change expected. PASS.

## 5. Extra probes

- JSON body shapes `null`, `[]`, `5`, `"x"`, `true`, `{}` against device
  create, listing create/patch, moderation, inquiry create and offer create:
  **zero 500s** (all 400, except an empty PATCH `{}` which is a normal 200).
- No other API view uses `SearchFilter` without `PropertyFilter`.
- No other code path writes `Property.status` (only the serializer).

## 6. Test review

`git diff ee15b51..fix/edge-listing -- listing/tests.py core/tests.py`:

- `listing/tests.py` only appends `ListingInputHardeningApiTest` (8 tests) -
  each asserts the fixed behaviour (400s for the hostile inputs, 201/200 for
  valid ones, 404/200 visibility matrix, sold denied to providers and allowed
  to staff).
- `core/tests.py` renames the existing POST-405 test (assertions unchanged) and
  adds the HEAD test (200 + empty body).

No existing assertion was weakened or deleted.

## 7. Residual observations (not blocking)

1. **Sibling free-text filters remain unbounded.** `GET /api/v1/listings/?city=<60,000 chars>`
   still returns 500 (`OperationalError: LIKE or GLOB pattern too complex`) on
   SQLite. This is the same class as EI-04 but not the named attack; the fix
   log explicitly scopes other icontains filters out. A follow-up could bound
   `city`, `county`, `neighborhood` (or catch `DatabaseError`) for portability.
2. **The documented status rule only blocks setting `sold`.** A provider can
   move a staff-marked `sold` listing back to `available`. That matches the
   written rule, but the operator may want `sold` to be sticky.
3. The fix log says `EDGE-CASES.md` was not present in either checkout. It was
   not at `ee15b51` (it landed later as `5a2bb75`), but it now exists at
   `.agent/reviews/EDGE-CASES.md`; the implemented EI-11 rule matches the
   operator proposal recorded there.
