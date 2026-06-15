# Supabase Service

Last checked: 2026-06-15

## Official Docs

- Supabase CLI: https://supabase.com/docs/guides/cli
- Supabase Auth: https://supabase.com/docs/guides/auth
- Row Level Security: https://supabase.com/docs/guides/database/postgres/row-level-security

## Env Vars

- `SUPABASE_PROJECT_REF`: hosted project reference for CLI linking.
- `SUPABASE_ACCESS_TOKEN`: server/local developer token for CLI operations.
- `SUPABASE_DB_PASSWORD`: hosted database password for CLI linking.
- `DATABASE_URL`: server-only Postgres connection string.
- `SUPABASE_URL`: Supabase project URL for auth calls.
- `SUPABASE_PUBLISHABLE_KEY`: client-safe publishable key for auth calls.
- `SUPABASE_ANON_KEY`: legacy fallback for older projects.
- `SUPABASE_SERVICE_ROLE_KEY`: server-only future service-role key; not needed
  in the current terminal auth slice.

## Boundaries

- Supabase owns hosted Auth and Postgres.
- Blob owns assistant session policy, memory policy, connector policy, and final
  response shape.
- Clients should not receive `DATABASE_URL`, service-role keys, or migration
  credentials.

## Security Rules

- Hosted DB mutations must go through server repositories or narrow RPC paths.
- RLS should protect user-owned state.
- Service-role operations stay server-only.
- Hosted DB push is a deliberate operation, not part of normal local startup.

## Failure Modes

- Missing auth vars: terminal runs unauthenticated.
- Missing push vars or CLI: `assistant-doctor` reports Supabase push as missing.
- Postgres dependency missing: setup should tell the user to run editable install.

## Validation

```bash
python3 -m server.assistant_api.doctor
python3 -m unittest tests.test_supabase_auth tests.test_postgres_storage
```

## Status

Prototype auth and migration target. Hosted DB migrations have not been pushed
from this environment.
