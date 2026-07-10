# Codex Commands

Short commands for humans and agents working on Blob.

## Session Preflight (run before finishing any work session)

```bash
.venv/bin/python scripts/agent_preflight.py
```

The end-of-session gate for every agent: never-touch guard over the working
diff, branch/worktree hygiene, paired-file duties, the server suite with
skip-trap awareness, and a paste-ready save-row line. Add `--full` for
`npm run check`. See `docs/dev/agent-preflight.md`.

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

Direct database URL path, minimum env:

```bash
set -a
. ./.env.supabase
set +a
npx --yes supabase db push --db-url "$DATABASE_URL" --dry-run
npx --yes supabase db push --db-url "$DATABASE_URL"
```

Linked project path:

```bash
cp .env.supabase.example .env.supabase
set -a
. ./.env.supabase
set +a
npx --yes supabase link --project-ref "$SUPABASE_PROJECT_REF" --password "$SUPABASE_DB_PASSWORD"
npx --yes supabase db push
```

Create `.env.supabase` in the repository root and keep it uncommitted. Only run
after `python3 -m server.assistant_api.doctor` reports Supabase push readiness.
If using `supabase login` instead of `SUPABASE_ACCESS_TOKEN`, the minimum linked
env is `SUPABASE_PROJECT_REF` and `SUPABASE_DB_PASSWORD`.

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

## Desktop Typecheck

```bash
npm run desktop:typecheck
```

Runs the Electron/Vite desktop TypeScript checks.

## Desktop Build

```bash
npm run desktop:build
```

Builds the desktop Electron main/preload files and Vite renderer.

## Desktop Source Install

```bash
scripts/install-desktop.sh --from-source
```

Prototype installer flow from a checked-out repository. The future public shape
is `curl -fsSL https://<blob-site>/install.sh | sh` once signed release
artifacts exist.
