# Supabase Service

Last checked: 2026-06-18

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
- `SUPABASE_SERVICE_ROLE_KEY`: server-only service-role key for narrow admin
  actions, currently the web account deletion route.

Minimum migration push options:

- Direct DB URL: `DATABASE_URL` only, then
  `npx --yes supabase db push --db-url "$DATABASE_URL"`.
- Linked CLI after `supabase login`: `SUPABASE_PROJECT_REF` and
  `SUPABASE_DB_PASSWORD`.
- Non-interactive linked CLI: `SUPABASE_PROJECT_REF`,
  `SUPABASE_DB_PASSWORD`, and `SUPABASE_ACCESS_TOKEN`.

## Boundaries

- Supabase owns hosted Auth and Postgres.
- Blob owns assistant session policy, memory policy, connector policy, and final
  response shape.
- Clients should not receive `DATABASE_URL`, service-role keys, or migration
  credentials.

## Security Rules

- Hosted DB mutations must go through server repositories or narrow RPC paths.
- RLS should protect user-owned state.
- RLS is defense in depth, not the only isolation. Server routes and
  repositories must still scope reads/writes by the verified user and re-check
  membership, connector state, and entitlement where relevant.
- Privileged RPCs should validate JSON/patch shapes, trim/normalize inputs,
  expose only narrow behavior, and grant execute only to the roles that need
  them.
- Service-role operations stay server-only.
- Web account deletion must verify the signed-in bearer token and a fresh email
  OTP before using the service-role client.
- Hosted DB push is a deliberate operation, not part of normal local startup.
- Scheduled Edge Functions or cron-triggered jobs must use bearer-secret
  checks, idempotent run rows, and retryable job state before touching user
  data or provider records.

## Failure Modes

- Missing auth vars: terminal runs unauthenticated.
- Missing push vars or CLI: `assistant-doctor` reports Supabase push as missing.
- Postgres dependency missing: setup should tell the user to run editable install.
- Cron/worker secret missing or mismatched: the job must return unauthorized
  and leave rows untouched.
- Partial cleanup failure: keep the job row with `last_error`, attempts, and
  `run_after` so the next run can retry or report truthfully.

## Validation

```bash
python3 -m server.assistant_api.doctor
python3 -m unittest tests.test_supabase_auth tests.test_postgres_storage
```

## Status

Prototype auth and migration target. Hosted DB migrations have not been pushed
from this environment.
