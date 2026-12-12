# Nyumba

Nyumba (repository: `hello`) is a Kenyan real-estate marketplace. Seekers
browse listings, save favorites, send inquiries and make offers. Providers list
and manage properties and answer inquiries/offers. Staff moderate listings and
review provider applications. Accepted offers can be paid through M-Pesa
payment intents.

Django REST Framework serves the API; a Next.js App Router app is the UI.

## Features

- Property listings with images, features, moderation and provider ownership.
- Search and filtering (city/county, price range, type, bedrooms) with ordering.
- Favorites, inquiries and offers (accept / reject / withdraw / expire).
- Seeker, provider and staff roles; provider application review.
- In-app notifications.
- M-Pesa payment intents for accepted offers (collection is disabled by
  default - see [docs/payments.md](docs/payments.md)).
- Django admin, responsive Next.js UI.

Direct messaging and interactive maps are **not implemented** (roadmap only).

## Tech stack

- **Backend:** Python 3.12, Django 6.1, Django REST Framework, SimpleJWT,
  django-filter, django-cors-headers.
- **Frontend:** Node 22, Next.js 16 (App Router), React 19, TypeScript,
  Tailwind CSS.
- **Data:** SQLite locally, PostgreSQL in Docker/production; Redis cache in
  production.
- **Auth:** JWT in HttpOnly cookies with CSRF protection.
- **Deployment:** Docker + Gunicorn (see [docs/deployment.md](docs/deployment.md)).

Canonical versions: Python 3.12 (`.python-version`) and Node 22
(`frontend/.nvmrc`), matching CI and Docker.

## Quickstart

Prerequisites: Python 3.12+, Node 22+, npm.

```bash
git clone https://github.com/bytecodediary/hello.git
cd hello

python3.12 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py createsuperuser   # optional
python manage.py runserver        # API on http://127.0.0.1:8000
```

In a second terminal:

```bash
cd frontend
npm ci
cp .env.example .env.local
npm run dev                      # UI on http://localhost:3000
```

Both servers are needed: the UI on :3000 calls the API on :8000.

## Production-like stack

```bash
cp .env.example .env
# Set SECRET_KEY (>= 32 chars), DB_NAME, DB_USER, DB_PASSWORD first.
docker compose up --build
```

`docker compose` forces `DEBUG=False`, so the example `SECRET_KEY` is
rejected. See [docs/deployment.md](docs/deployment.md) for configuration,
release, backup/restore and troubleshooting.

## Verification

```bash
make check            # Django checks
make migrate-check    # migration drift
make test             # backend suite
make lint             # ruff
make frontend-check   # lint + tsc + build
make verify           # all of the above
```

See [AGENTS.md](AGENTS.md) for the full matrix and the local `.venv` note.

## Documentation

- [docs/development.md](docs/development.md) - setup, commands, tooling, tests
- [docs/architecture.md](docs/architecture.md) - apps, boundaries, request flow
- [docs/api.md](docs/api.md) - endpoints, auth, pagination, throttling
- [docs/payments.md](docs/payments.md) - payment intent lifecycle and invariants
- [docs/deployment.md](docs/deployment.md) - Docker, env, release, backups, troubleshooting

## Contributing

Contributions are welcome - see [CONTRIBUTING.md](CONTRIBUTING.md), the
[Code of Conduct](CODE_OF_CONDUCT.md), and [SECURITY.md](SECURITY.md) for
reporting vulnerabilities privately.

## License

MIT - see [LICENSE](LICENSE).
