-- Projects, project connectors, and project notes.
--
-- A project is a named workspace. Users add connectors to a project and
-- create notes within it. Notes are high-quality structured documents
-- distilled by the server reasoning layer.

create table if not exists public.projects (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles (id) on delete cascade,
    name text not null,
    description text not null default '',
    status text not null default 'active',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.project_connectors (
    id uuid primary key default gen_random_uuid(),
    project_id uuid not null references public.projects (id) on delete cascade,
    connector_name text not null references public.connector_definitions (name) on delete cascade,
    status text not null default 'connected',
    config_json jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    unique (project_id, connector_name)
);

create table if not exists public.project_notes (
    id uuid primary key default gen_random_uuid(),
    project_id uuid not null references public.projects (id) on delete cascade,
    user_id uuid not null references public.profiles (id) on delete cascade,
    title text not null,
    body text not null default '',
    tags text[] not null default '{}',
    status text not null default 'active',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- ─── updated_at triggers ─────────────────────────────────────────────────────

drop trigger if exists projects_set_updated_at on public.projects;
create trigger projects_set_updated_at
    before update on public.projects
    for each row execute function public.set_updated_at();

drop trigger if exists project_notes_set_updated_at on public.project_notes;
create trigger project_notes_set_updated_at
    before update on public.project_notes
    for each row execute function public.set_updated_at();

-- ─── RLS ─────────────────────────────────────────────────────────────────────

alter table public.projects enable row level security;
alter table public.project_connectors enable row level security;
alter table public.project_notes enable row level security;

-- projects
create policy "Users can read their projects"
    on public.projects for select
    using (auth.uid() = user_id);

create policy "Users can insert their projects"
    on public.projects for insert
    with check (auth.uid() = user_id);

create policy "Users can update their projects"
    on public.projects for update
    using (auth.uid() = user_id)
    with check (auth.uid() = user_id);

create policy "Users can delete their projects"
    on public.projects for delete
    using (auth.uid() = user_id);

-- project_connectors
create policy "Users can read their project connectors"
    on public.project_connectors for select
    using (
        exists (
            select 1 from public.projects
            where projects.id = project_connectors.project_id
              and projects.user_id = auth.uid()
        )
    );

create policy "Users can insert their project connectors"
    on public.project_connectors for insert
    with check (
        exists (
            select 1 from public.projects
            where projects.id = project_connectors.project_id
              and projects.user_id = auth.uid()
        )
    );

create policy "Users can delete their project connectors"
    on public.project_connectors for delete
    using (
        exists (
            select 1 from public.projects
            where projects.id = project_connectors.project_id
              and projects.user_id = auth.uid()
        )
    );

-- project_notes
create policy "Users can read their project notes"
    on public.project_notes for select
    using (auth.uid() = user_id);

create policy "Users can insert their project notes"
    on public.project_notes for insert
    with check (auth.uid() = user_id);

create policy "Users can update their project notes"
    on public.project_notes for update
    using (auth.uid() = user_id)
    with check (auth.uid() = user_id);

create policy "Users can delete their project notes"
    on public.project_notes for delete
    using (auth.uid() = user_id);
