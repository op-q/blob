# Minimal Database

The database should stay small until the product proves it needs more.

Postgres migrations live in `supabase/migrations/` and are the source of truth
for the production schema. Local persistence can still use SQLite through the
Python standard library while the server is small.

Prisma is deliberately deferred. Blob's current server is Python-first, so
Supabase SQL migrations remain the schema authority until a TypeScript runtime
needs Prisma Client or Prisma-managed migrations.

Supabase files:

```text
supabase/
  config.toml
  migrations/
    0001_initial_schema.sql
    0002_assistant_sessions.sql
    0003_memory_items.sql
    0004_connector_catalog_metadata.sql
    0005_task_capsules.sql
    0006_connector_action_policy.sql
  seed.sql
```

Initialize the local database:

```bash
python3 -m server.storage
```

Default path:

```text
data/assistant.sqlite3
```

Override with:

```bash
export ASSISTANT_DB_PATH="/path/to/assistant.sqlite3"
```

Run Supabase migrations with the Supabase CLI:

```bash
supabase db reset
```

Email OTP auth uses Supabase Auth. During local development, use the Supabase
local email preview/inbox to read one-time passcodes. In hosted environments,
configure Supabase email delivery and point `SUPABASE_URL`,
`SUPABASE_PUBLISHABLE_KEY`, and server-only `DATABASE_URL` at the hosted
project. Legacy `SUPABASE_ANON_KEY` also works, but new projects should prefer
publishable keys.

## Tables

This section is hand-maintained from the migration files in
`supabase/migrations/` (the schema source of truth), cross-checked against the
hosted project with `supabase migration list` and `supabase db push --dry-run`
(both reported the hosted database fully in sync as of 2026-06-26). It has not
been generated from a live `information_schema` introspection — that needs a
direct credentialed connection to the hosted database, which is a separate,
explicitly-approved step from reading migration files. Re-check this section
whenever a new migration lands.

### `profiles`

One row per signed-in user, linked to Supabase Auth's `auth.users`:

- `id` uuid, primary key, references `auth.users(id)` on delete cascade
- `display_name` text, required
- `email` text, optional
- `created_at` / `updated_at` timestamptz

RLS: users can `select`/`update` only their own row. No insert/delete policy —
rows are created server-side.

### `connector_definitions`

Global connector catalog shared by everyone — what Blob *could* connect to,
not who has connected it:

- `name` text, primary key (for example `calendar`, `notes`, or a discovered
  MCP connector's normalized name)
- `display_name`, `description` text, required
- `auth_type` text, default `manual` (`oauth`, `api_key`, `manual`, `env`, ...)
- `status` text, default `available` (`pending` / `accepted` / `rejected` for
  dynamically admitted connectors)
- `status_message` text, default `''`
- `source_type` text, default `built_in` (`built_in`, `mcp`, `openapi`,
  `discovery`)
- `source_locator` text, default `''` — stdio command, HTTP endpoint, or docs
  URL the candidate came from
- `verification_status` text, default `trusted` (`trusted`, `passed`,
  `unverified`, `failed`)
- `verification_message` text, default `''`
- `metadata` jsonb, default `{}`
- `icon` text, optional
- `created_at` / `updated_at` timestamptz

RLS: any authenticated user can `select` all rows (shared catalog). No
client-side write policy — only the server writes here.

### `connector_actions`

One row per `(connector, action)` pair:

- `connector_name` text, references `connector_definitions(name)` on delete
  cascade
- `name` text — action name (for example `create_event`, `search_notes`)
- `description` text, required
- `requires_approval` boolean, default `false`
- `input_schema` jsonb, default `{}` — JSON Schema for the action's
  parameters. The SQLite mirror names this column `input_schema_json` and
  stores it as a JSON string; the column name and type intentionally differ
  between local and hosted today.
- `risk_level` text, default `read` (`read` or `write`)
- `policy_status` text, default `allowed` (`allowed`, `review_required`,
  `blocked`)
- `approval_mode` text, default `''` (`none`, `per_call`, or unset)
- Primary key: `(connector_name, name)`
- No `created_at`/`updated_at` and no update trigger — `ConnectorRepository`
  replaces a connector's actions wholesale (delete then re-insert) rather than
  updating rows in place.

RLS: any authenticated user can `select` all rows. No client-side write
policy.

The first executable local connector is `notes`, with create, search, list,
append, and update actions. It is intentionally manual-auth and low risk.

### `user_connector_connections`

Per-user connection state for a global connector — the only place "is this
connected" lives:

- `id` uuid, primary key
- `user_id` uuid, references `profiles(id)` on delete cascade
- `connector_name` text, references `connector_definitions(name)` on delete
  cascade
- `status` text, default `not_connected` (`connected` / `not_connected`)
- `external_account_label` text, optional
- `created_at` / `updated_at` timestamptz
- Unique on `(user_id, connector_name)`

RLS: users can `select` only their own rows.

### `worker_definitions`

Reusable server workers tied to a connector or product behavior (not yet
wired to anything dynamic):

- `name` text, primary key
- `connector_name` text, references `connector_definitions(name)` on delete
  set null, optional
- `description` text, required
- `status` text, default `draft`
- `created_at` / `updated_at` timestamptz

RLS: any authenticated user can `select` all rows.

### `worker_jobs`

Concrete runs of a worker:

- `id` uuid, primary key
- `worker_name` text, references `worker_definitions(name)` on delete cascade
- `user_id` uuid, references `profiles(id)` on delete set null, optional
- `status` text, default `queued`
- `input_json` jsonb, default `{}`
- `result_json` jsonb, optional
- `created_at` / `updated_at` timestamptz

RLS: users can `select` only their own rows. Rows with no `user_id` are not
selectable by any user-scoped policy.

### `assistant_sessions`

Server-owned session per client connection (terminal, mobile, web, future
voice):

- `id` uuid, primary key
- `user_id` uuid, references `profiles(id)` on delete cascade
- `client_kind` text, default `terminal` (`terminal`, `mobile`, `web`, ...)
- `status` text, default `active`
- `created_at` / `updated_at` timestamptz

RLS: users can `select` only their own rows.

### `memory_items`

Distilled server-owned memory. This is not raw transcript storage:

- `id` uuid, primary key
- `user_id` uuid, references `profiles(id)` on delete cascade
- `kind` text, required (for example `preference`, `note`, `decision`)
- `content` text, required
- `confidence` numeric, default `1.0`
- `source` text, default `user`
- `status` text, default `active`
- `metadata` jsonb, default `{}`
- `created_at` / `updated_at` timestamptz
- `last_used_at` timestamptz, optional
- Unique on `(user_id, kind, content)`
- Index on `(user_id, kind, status)` for retrieval

RLS: users can `select` only their own rows.

Memory correction archives rows by setting `status = 'archived'`; it does not
delete records during the prototype. Runtime notes are stored as `kind = 'note'`
memory items until a separate notes schema earns its place.

### `task_capsules`

Compact state for one current objective per user:

- `id` uuid, primary key
- `user_id` uuid, references `profiles(id)` on delete cascade
- `objective` text, required
- `scope`, `next_action`, `blocker`, `budget` text, default `''`
- `status` text, default `active`
- `created_at` / `updated_at` timestamptz
- Partial unique index on `user_id` where `status in ('active', 'paused',
  'blocked')` — enforces one *current* capsule per user

RLS: users can `select` only their own rows.

Current task statuses are `active`, `paused`, and `blocked`. The prototype
keeps one current capsule per user with a partial unique index. Stopped and done
tasks remain as history but are no longer current.

### `task_run_entries`

Recent run-log entries for a task capsule:

- `id` uuid, primary key
- `task_id` uuid, references `task_capsules(id)` on delete cascade
- `summary` text, required
- `created_at` timestamptz
- Index on `(task_id, created_at)`

RLS: users can `select` a row only if its parent `task_capsules.user_id`
matches them (this table has no `user_id` column of its own).

## Row-Level Security Notes

Every table above has row-level security enabled, but every policy that
exists is `select`-only — there are no `insert`/`update`/`delete` policies
anywhere in the migrations yet. That is intentional, not an oversight: all
writes currently happen server-side through the service-role key, which
bypasses RLS (see `docs/services/supabase.md`). No client can write directly
to Postgres under its own user token today. Add explicit write policies only
when a client genuinely needs to write directly and that path has been
deliberately designed.

## Seed Data

`supabase/seed.sql` inserts the built-in connector catalog rows (`calendar`,
`files`, `github`, `notes`, `web_search`) and their actions. `supabase db push`
does not run `seed.sql` against a hosted project — seed only runs through
`supabase db reset` (local) or a deliberate manual step. Whether the hosted
catalog already has these rows (versus only getting them from runtime
upserts) has not been verified from this environment.

## Minimal UI

The UI should not become a large component system. Conversation does most of the
work. The server may ask clients to render tiny primitives:

- text/status blocks
- icon + label rows
- a Connect pill button for external service connection prompts

Most UI blocks are read-only. If the user wants to edit or act on information,
they talk to Blob. Do not add normal edit/action buttons to cards unless the
product rule changes.

Pill button styles remain available for future primitives, but the current
product posture uses a single Connect action and keeps other button actions out
of the main assistant flow. Client tone names may exist for transport
compatibility, but mobile should visually map them to the tiny palette: outline,
dark filled, or danger.

Connector-specific accents should be server-owned metadata when they are needed.
Do not add connector colors to the base mobile theme. A future connector
definition can expose a restrained accent for a card, chart, or icon while the
core app palette stays small.
