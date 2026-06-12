# Minimal Database

The database should stay small until the product proves it needs more.

Postgres migrations live in `supabase/migrations/` and are the source of truth
for the production schema. Local persistence can still use SQLite through the
Python standard library while the server is small.

Supabase files:

```text
supabase/
  config.toml
  migrations/
    0001_initial_schema.sql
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

## Tables

### `profiles`

Minimal app profile linked to Supabase Auth's `auth.users`:

- `id`
- `display_name`
- `email`
- timestamps

### `connector_definitions`

Global connector catalog shared by everyone:

- `name`
- `display_name`
- `description`
- `auth_type`
- `status`
- `icon`
- timestamps

### `connector_actions`

Actions available on a connector:

- `connector_name`
- `name`
- `description`
- `requires_approval`

### `user_connector_connections`

Per-profile connection state for global connectors:

- `id`
- `user_id`
- `connector_name`
- `status`
- `external_account_label`
- timestamps

### `worker_definitions`

Reusable server workers tied to connectors or product behavior:

- `name`
- `connector_name`
- `description`
- `status`
- timestamps

### `worker_jobs`

Concrete runs of workers:

- `id`
- `worker_name`
- `user_id`
- `status`
- `input_json`
- `result_json`
- timestamps

## Minimal UI

The UI should not become a large component system. Conversation does most of the
work. The server may ask clients to render tiny primitives:

- text/status blocks
- icon + label rows
- pill buttons

Pill button styles:

- `success`: connect/continue
- `neutral`: cancel/close
- `danger`: destructive actions
