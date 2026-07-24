-- Project-scoped connector credentials and connection state.
--
-- NULL project_id remains the global scope for every existing connection.
-- Blob's service-role server is the only normal writer; authenticated users
-- retain read-only visibility into their own connection rows.

alter table public.user_connector_connections
    add column if not exists project_id uuid
        references public.projects (id) on delete cascade;

alter table public.user_connector_connections
    drop constraint if exists
        user_connector_connections_user_id_connector_name_key;

create unique index if not exists user_connector_connections_scope_idx
on public.user_connector_connections (
    user_id,
    connector_name,
    (coalesce(project_id::text, ''))
);

create index if not exists user_connector_connections_project_status_idx
on public.user_connector_connections (project_id, status);

drop policy if exists "Users can insert their connector connections"
on public.user_connector_connections;

drop policy if exists "Users can update their connector connections"
on public.user_connector_connections;

drop policy if exists "Users can delete their connector connections"
on public.user_connector_connections;
