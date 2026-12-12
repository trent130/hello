# Nyumba frontend

Next.js 16 (App Router) + React 19 + TypeScript + Tailwind CSS. This is the UI
for the Django API in the repository root.

## Requirements

- Node 22 (`.nvmrc`) and npm
- The backend running at `http://127.0.0.1:8000` (see the root README)

## Setup

```bash
npm ci
cp .env.example .env.local
```

`NEXT_PUBLIC_API_BASE_URL` (in `.env.local`) is the API origin. It is required
for `npm run lint` and `npm run build` in production mode - `next.config.mjs`
throws when it is missing, and non-local URLs must be HTTPS.

## Scripts

```bash
npm run dev     # development server on http://localhost:3000
npm run lint    # ESLint (needs NEXT_PUBLIC_API_BASE_URL)
npx tsc --noEmit  # TypeScript check
npm run build   # production build
npm start       # serve the production build
```

## Layout

- `app/` - routes (App Router)
- `app/Components/` - reusable UI
- `app/libs/api.ts` - typed API client (all HTTP goes through it)
- `app/type/` - shared TypeScript types
- `app/Pages/` - legacy tree; do not add new routes there

## Docker

The frontend image is built from this directory:

```bash
docker build --build-arg NEXT_PUBLIC_API_BASE_URL=http://localhost:8000 -t nyumba-frontend .
```

More: [root README](../README.md), [docs/development.md](../docs/development.md),
[docs/api.md](../docs/api.md).
