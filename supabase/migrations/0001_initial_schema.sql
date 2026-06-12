-- Initial Blob assistant schema.
--
-- Supabase Auth owns auth.users. The application stores public profile data in
-- public.profiles and keeps server-owned product state in public tables.

create extension if not exists pgcrypto;

create table if not exists public.profiles (
    id uuid primary key references auth.users (id) on delete cascade,
    display_name text not null,
    email text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.connector_definitions (
    name text primary key,
    display_name text not null,
    description text not null,
    auth_type text not null default 'manual',
    status text not null default 'available',
    icon text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.connector_actions (
    connector_name text not null references public.connector_definitions (name) on delete cascade,
    name text not null,
    description text not null,
    requires_approval boolean not null default false,
    primary key (connector_name, name)
);

create table if not exists public.user_connector_connections (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles (id) on delete cascade,
    connector_name text not null references public.connector_definitions (name) on delete cascade,
    status text not null default 'not_connected',
    external_account_label text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (user_id, connector_name)
);

create table if not exists public.worker_definitions (
    name text primary key,
    connector_name text references public.connector_definitions (name) on delete set null,
    description text not null,
    status text not null default 'draft',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.worker_jobs (
    id uuid primary key default gen_random_uuid(),
    worker_name text not null references public.worker_definitions (name) on delete cascade,
    user_id uuid references public.profiles (id) on delete set null,
    status text not null default 'queued',
    input_json jsonb not null default '{}'::jsonb,
    result_json jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

drop trigger if exists profiles_set_updated_at on public.profiles;
create trigger profiles_set_updated_at
before update on public.profiles
for each row execute function public.set_updated_at();

drop trigger if exists connector_definitions_set_updated_at on public.connector_definitions;
create trigger connector_definitions_set_updated_at
before update on public.connector_definitions
for each row execute function public.set_updated_at();

drop trigger if exists user_connector_connections_set_updated_at on public.user_connector_connections;
create trigger user_connector_connections_set_updated_at
before update on public.user_connector_connections
for each row execute function public.set_updated_at();

drop trigger if exists worker_definitions_set_updated_at on public.worker_definitions;
create trigger worker_definitions_set_updated_at
before update on public.worker_definitions
for each row execute function public.set_updated_at();

drop trigger if exists worker_jobs_set_updated_at on public.worker_jobs;
create trigger worker_jobs_set_updated_at
before update on public.worker_jobs
for each row execute function public.set_updated_at();

alter table public.profiles enable row level security;
alter table public.connector_definitions enable row level security;
alter table public.connector_actions enable row level security;
alter table public.user_connector_connections enable row level security;
alter table public.worker_definitions enable row level security;
alter table public.worker_jobs enable row level security;

create policy "Users can read their profile"
on public.profiles
for select
using (auth.uid() = id);

create policy "Users can update their profile"
on public.profiles
for update
using (auth.uid() = id)
with check (auth.uid() = id);

create policy "Authenticated users can read connector definitions"
on public.connector_definitions
for select
to authenticated
using (true);

create policy "Authenticated users can read connector actions"
on public.connector_actions
for select
to authenticated
using (true);

create policy "Users can read their connector connections"
on public.user_connector_connections
for select
using (auth.uid() = user_id);

create policy "Authenticated users can read worker definitions"
on public.worker_definitions
for select
to authenticated
using (true);

create policy "Users can read their worker jobs"
on public.worker_jobs
for select
using (auth.uid() = user_id);

