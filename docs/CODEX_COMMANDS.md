# Codex Commands

Short commands for humans and agents working on Blob.

## Server Doctor

```bash
python3 -m server.assistant_api.doctor
```

Checks local SQLite, optional keys, migrations, and Supabase push readiness
without printing secret values.

## Ship Check

```bash
python3 -m unittest discover -s tests
```

Runs the zero-key server suite. FastAPI-specific tests may skip if the current
Python environment has not installed API dependencies.

## Repo Check

```bash
npm run check
```

Runs the root monorepo check: server tests, mobile typecheck, and web
typecheck. Requires Node and frontend dependencies.

## Full Server Check

```bash
.venv/bin/python -m unittest discover -s tests
```

Runs the suite in the project virtualenv where FastAPI/Uvicorn are installed.

## DB Init

```bash
python3 -m server.storage
```

Initializes the local SQLite database.

## DB Push

```bash
cp .env.supabase.example .env.supabase
set -a
. ./.env.supabase
set +a
supabase link --project-ref "$SUPABASE_PROJECT_REF" --password "$SUPABASE_DB_PASSWORD"
supabase db push
```

Create `.env.supabase` in the repository root and keep it uncommitted. Only run
after `python3 -m server.assistant_api.doctor` reports Supabase push readiness.

## API Run

```bash
python3 -m server.assistant_api.http
```

Runs the FastAPI/WebSocket server.

## API Run For Phone

```bash
ASSISTANT_API_HOST=0.0.0.0 python3 -m server.assistant_api.http
```

Runs the API on a network-visible host for a physical phone on the same Wi-Fi.

## Mobile Install

```bash
npm install
```

Installs workspace dependencies from the repo root. This creates the root
`node_modules` folder Metro expects.

## Mobile Typecheck

```bash
npm run mobile:typecheck
```

Runs the mobile TypeScript check.

## Mobile Expo Go

```bash
cd apps/mobile
npm run start
```

Starts Expo for blank-face layout checks. Expo Go does not support the native
Rive renderer.

## Mobile Dev Client

```bash
cd apps/mobile
npx expo start --dev-client
```

Starts the Metro server for an installed development build.

## Android Dev Build

```bash
cd apps/mobile
eas build --platform android --profile development
```

Creates an installable Android development client through EAS. Required for the
native Rive face renderer.

## Mobile Setup Guide

```text
docs/dev/mobile-rive-dev-build.md
```

Full fresh-computer setup, env, Rive, EAS, and troubleshooting notes.

## Web Dev

```bash
pnpm --dir apps/web dev
```

Runs the Next.js web SPA.

## Web Typecheck

```bash
pnpm --dir apps/web typecheck
```

Runs the web TypeScript check.

## Web Build

```bash
pnpm --dir apps/web build
```

Builds the Next.js web SPA.
