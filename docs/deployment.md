# Deployment

This is a Django + Next.js application. The repository ships a
`Dockerfile` (backend, Gunicorn), `frontend/Dockerfile` (Next.js) and a
`docker-compose.yml` for a production-like local stack. There is no
provider-specific deployment (no Nginx config, no platform manifests).

## Production-like stack locally

```bash
cp .env.example .env
# Set at least SECRET_KEY (>= 32 chars, not 'replace-me'), DB_NAME, DB_USER,
# DB_PASSWORD. docker compose forces DEBUG=False, and settings reject the
# example SECRET_KEY in that case.
docker compose up --build
```

Services: `db` (PostgreSQL 16), `cache` (Redis 7), `backend` (Gunicorn on
:8000), `frontend` (Next.js on :3000). Postgres and media data persist in named
volumes. The backend container runs `migrate` before starting Gunicorn.

- Stop: `docker compose down`
- Delete local data: `docker compose down -v` (only when intentional)
- Validate the compose file: `docker compose config`

## Configuration

All settings come from environment variables; `.env.example` documents every
one. Important production values:

| Variable | Production guidance |
| --- | --- |
| `DEBUG` | `False` |
| `SECRET_KEY` | Unique, >= 32 chars. `replace-me` is rejected when `DEBUG=False`. |
| `ALLOWED_HOSTS` | Real hostnames, comma-separated. |
| `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS` | The real UI origin(s), https. |
| `AUTH_COOKIE_SECURE`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` | `True` behind HTTPS. `.env.example` pins them to `False` for plain-HTTP local use. |
| `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS` | Enable behind TLS. |
| `USE_X_FORWARDED_PROTO` | `True` only if a trusted proxy overwrites `X-Forwarded-Proto`. |
| `DB_ENGINE`/`DB_*` | PostgreSQL connection. |
| `CACHE_URL` | `redis://...`; the local-memory fallback is not safe for multi-worker throttling. |
| `USE_S3`/`AWS_*` | Durable media storage; otherwise keep the `/app/media` volume. |
| `PAYMENT_PROVIDER` | Keep `disabled` until payments are approved (see [payments.md](payments.md)). |

### Cookie naming (`__Host-`)

When the cookie settings are `Secure` (the production default behind HTTPS) the
access, session and CSRF cookies are renamed with the `__Host-` prefix, which
binds them to the exact host and requires `Path=/`. The refresh cookie keeps its
plain name because it is path-scoped to the refresh endpoint. Deploying this
renames cookies, so existing sessions are invalidated once - users log in again.

## Release checklist

1. Back up the database (see below).
2. Build images: `docker build -t nyumba-backend .` and
   `docker build -t nyumba-frontend --build-arg NEXT_PUBLIC_API_BASE_URL=https://api.example.com frontend`.
3. Apply migrations: `python manage.py migrate --noinput`.
4. Collect static files: `python manage.py collectstatic --noinput`
   (the image already does this at build time).
5. Run `python manage.py check --deploy` against the real environment and fix
   what it reports.
6. Restart the backend, then the frontend.
7. Verify `GET /health/` returns 200 (503 means the database is unreachable).

## Health, TLS and proxy

- `GET /health/` returns 200 only when the database answers, 503 otherwise.
  Point load balancers and orchestrators at it.
- Terminate TLS at a trusted reverse proxy and forward to Gunicorn. Set
  `USE_X_FORWARDED_PROTO=True` only when that proxy overwrites the header.
- Cookies and CSRF require matching `CORS_ALLOWED_ORIGINS` /
  `CSRF_TRUSTED_ORIGINS` and a correct UI origin.

## Admin exposure

`/admin/` is a high-value target with no built-in lockout. In production:

- **Restrict it by network.** Set `ADMIN_ALLOWED_NETWORKS` to the CIDRs of a
  VPN/bastion (for example `10.0.0.0/8,fd00::/8`). Every `/admin/` request from
  another address gets 403; an invalid entry fails closed and is logged.
  `REMOTE_ADDR` is what is checked, so behind a proxy make sure it carries the
  real client address. The Next.js frontend proxy only forwards allowlisted API
  paths (`/api/v1/`, `/user/`, `/payment/`, `/health/`, `/media/`) and never
  `/admin/`, `/api/schema/` or `/api/docs/`; do not allowlist the frontend proxy
  network for admin access - reach `/admin/` directly from the VPN/bastion or a
  separate admin hostname.
- **And/or rate-limit it at the edge** (Cloudflare/Caddy/nginx) if it must be
  reachable more broadly. Django-level throttling alone is weak against
  distributed attempts.

## Media

Uploaded media goes to `MEDIA_ROOT` (`/app/media` in compose, a named volume)
or to S3 when `USE_S3=True` with `AWS_STORAGE_BUCKET_NAME`,
`AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` set. Filesystem storage only
survives container replacement if the volume is kept.

## Backup and restore

`scripts/backup_postgres.sh [backup_dir]` writes a timestamped custom-format
dump and never deletes old backups. It needs the PostgreSQL client tools and:

```bash
export PGDATABASE=... PGUSER=... PGHOST=... PGPASSWORD=...   # or ~/.pgpass
scripts/backup_postgres.sh backups
```

Restore into an empty database:

```bash
pg_restore --clean --if-exists --dbname="$PGDATABASE" backups/<file>.dump
```

Store backups encrypted off-host, schedule them with the platform's secret
manager, and test a restore before you need it.

## Rollback

1. Keep the previous image tags and deploy them again.
2. Migrations are usually forward-only; if the release added a destructive
   migration, restore the pre-release backup instead of rolling the schema back.
3. Re-check `/health/` and the payment reconciliation state after rollback.

## Troubleshooting

| Symptom | Likely cause / fix |
| --- | --- |
| `ImproperlyConfigured: SECRET_KEY must be set when DEBUG is False` | Set a real `SECRET_KEY`. |
| `SECRET_KEY must be a unique value of at least 32 characters` | The example value is rejected in production. |
| `CACHE_URL must be a redis:// or rediss:// URL` | Fix `CACHE_URL` or leave it empty locally. |
| `DB_NAME must be set when using a non-SQLite database` | Set `DB_NAME` (and `DB_*`) for PostgreSQL. |
| 403 on writes from the UI | CORS/CSRF origin mismatch or missing CSRF token. |
| 401 on API calls | Expired/missing auth cookies; refresh or log in again. |
| Port already in use | Stop the other process or change the published port. |
| Frontend build fails with `NEXT_PUBLIC_API_BASE_URL must be configured` | Pass the build arg / set the variable. |
