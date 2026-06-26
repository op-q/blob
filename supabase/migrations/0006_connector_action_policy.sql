-- Per-action connector policy metadata.
--
-- Dynamic MCP discovery can list many tools, but listing a tool is not the
-- same as allowing execution. Keep the allowlist and approval mode on the
-- action catalog row until a separate policy table earns its keep.

alter table public.connector_actions
add column if not exists policy_status text not null default 'allowed',
add column if not exists approval_mode text not null default '';
