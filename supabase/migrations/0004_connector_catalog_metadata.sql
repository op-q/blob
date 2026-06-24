-- Global connector catalog metadata.
--
-- Keep connector shape simple:
-- - connector_definitions and connector_actions are the global catalog.
-- - user_connector_connections is the per-user connected/not-connected state.
-- Dynamic discovery metadata lives on the global catalog rows until a separate
-- table earns its keep.

alter table public.connector_definitions
add column if not exists status_message text not null default '',
add column if not exists source_type text not null default 'built_in',
add column if not exists source_locator text not null default '',
add column if not exists verification_status text not null default 'trusted',
add column if not exists verification_message text not null default '',
add column if not exists metadata jsonb not null default '{}'::jsonb;

alter table public.connector_actions
add column if not exists input_schema jsonb not null default '{}'::jsonb,
add column if not exists risk_level text not null default 'read';
