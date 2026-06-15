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

Runs the root monorepo check: server tests and mobile typecheck. Requires Node
and mobile dependencies.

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
set -a
. ./.env.supabase
set +a
supabase link --project-ref "$SUPABASE_PROJECT_REF" --password "$SUPABASE_DB_PASSWORD"
supabase db push
```

Only run after `python3 -m server.assistant_api.doctor` reports Supabase push
readiness.

## API Run

```bash
python3 -m server.assistant_api.http
```

Runs the FastAPI/WebSocket server.
