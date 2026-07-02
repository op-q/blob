-- RLS write policies for all user-owned tables + auth.users → profiles trigger.
--
-- Migration 0001 enabled RLS and added read-only policies. This migration fills
-- the gaps: write policies for user-owned rows, and a trigger that creates a
-- public.profiles row when a Supabase Auth user signs up.

-- ─── auth.users → profiles trigger ──────────────────────────────────────────

create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
    insert into public.profiles (id, display_name, email)
    values (
        new.id,
        coalesce(
            new.raw_user_meta_data->>'display_name',
            new.raw_user_meta_data->>'full_name',
            split_part(new.email, '@', 1)
        ),
        new.email
    )
    on conflict (id) do nothing;
    return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
    after insert on auth.users
    for each row execute function public.handle_new_user();

-- ─── profiles ────────────────────────────────────────────────────────────────

-- The trigger above runs as security definer and inserts the row, so clients
-- do not need an INSERT policy. Expose one anyway for direct client upserts.
do $$ begin
    if not exists (
        select 1 from pg_policies
        where schemaname = 'public' and tablename = 'profiles'
          and policyname = 'Users can insert their own profile'
    ) then
        create policy "Users can insert their own profile"
        on public.profiles
        for insert
        with check (auth.uid() = id);
    end if;
end $$;

-- ─── user_connector_connections ──────────────────────────────────────────────

do $$ begin
    if not exists (
        select 1 from pg_policies
        where schemaname = 'public' and tablename = 'user_connector_connections'
          and policyname = 'Users can insert their connector connections'
    ) then
        create policy "Users can insert their connector connections"
        on public.user_connector_connections
        for insert
        with check (auth.uid() = user_id);
    end if;
end $$;

do $$ begin
    if not exists (
        select 1 from pg_policies
        where schemaname = 'public' and tablename = 'user_connector_connections'
          and policyname = 'Users can update their connector connections'
    ) then
        create policy "Users can update their connector connections"
        on public.user_connector_connections
        for update
        using (auth.uid() = user_id)
        with check (auth.uid() = user_id);
    end if;
end $$;

do $$ begin
    if not exists (
        select 1 from pg_policies
        where schemaname = 'public' and tablename = 'user_connector_connections'
          and policyname = 'Users can delete their connector connections'
    ) then
        create policy "Users can delete their connector connections"
        on public.user_connector_connections
        for delete
        using (auth.uid() = user_id);
    end if;
end $$;

-- ─── memory_items ────────────────────────────────────────────────────────────

create table if not exists public.memory_items (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles (id) on delete cascade,
    kind text not null,
    content text not null,
    confidence real not null default 1.0,
    source text not null default 'user',
    status text not null default 'active',
    metadata_json jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    last_used_at timestamptz,
    unique (user_id, kind, content)
);

alter table public.memory_items enable row level security;

do $$ begin
    if not exists (
        select 1 from pg_policies
        where schemaname = 'public' and tablename = 'memory_items'
          and policyname = 'Users can read their memory items'
    ) then
        create policy "Users can read their memory items"
        on public.memory_items for select
        using (auth.uid() = user_id);
    end if;
end $$;

do $$ begin
    if not exists (
        select 1 from pg_policies
        where schemaname = 'public' and tablename = 'memory_items'
          and policyname = 'Users can insert their memory items'
    ) then
        create policy "Users can insert their memory items"
        on public.memory_items for insert
        with check (auth.uid() = user_id);
    end if;
end $$;

do $$ begin
    if not exists (
        select 1 from pg_policies
        where schemaname = 'public' and tablename = 'memory_items'
          and policyname = 'Users can update their memory items'
    ) then
        create policy "Users can update their memory items"
        on public.memory_items for update
        using (auth.uid() = user_id)
        with check (auth.uid() = user_id);
    end if;
end $$;

drop trigger if exists memory_items_set_updated_at on public.memory_items;
create trigger memory_items_set_updated_at
    before update on public.memory_items
    for each row execute function public.set_updated_at();

-- ─── task_capsules ───────────────────────────────────────────────────────────

create table if not exists public.task_capsules (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles (id) on delete cascade,
    objective text not null,
    scope text not null default '',
    status text not null default 'active',
    next_action text not null default '',
    blocker text not null default '',
    budget text not null default '',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

alter table public.task_capsules enable row level security;

do $$ begin
    if not exists (
        select 1 from pg_policies
        where schemaname = 'public' and tablename = 'task_capsules'
          and policyname = 'Users can read their task capsules'
    ) then
        create policy "Users can read their task capsules"
        on public.task_capsules for select
        using (auth.uid() = user_id);
    end if;
end $$;

do $$ begin
    if not exists (
        select 1 from pg_policies
        where schemaname = 'public' and tablename = 'task_capsules'
          and policyname = 'Users can insert their task capsules'
    ) then
        create policy "Users can insert their task capsules"
        on public.task_capsules for insert
        with check (auth.uid() = user_id);
    end if;
end $$;

do $$ begin
    if not exists (
        select 1 from pg_policies
        where schemaname = 'public' and tablename = 'task_capsules'
          and policyname = 'Users can update their task capsules'
    ) then
        create policy "Users can update their task capsules"
        on public.task_capsules for update
        using (auth.uid() = user_id)
        with check (auth.uid() = user_id);
    end if;
end $$;

drop trigger if exists task_capsules_set_updated_at on public.task_capsules;
create trigger task_capsules_set_updated_at
    before update on public.task_capsules
    for each row execute function public.set_updated_at();

-- ─── task_run_entries ────────────────────────────────────────────────────────

create table if not exists public.task_run_entries (
    id uuid primary key default gen_random_uuid(),
    task_id uuid not null references public.task_capsules (id) on delete cascade,
    summary text not null,
    created_at timestamptz not null default now()
);

alter table public.task_run_entries enable row level security;

do $$ begin
    if not exists (
        select 1 from pg_policies
        where schemaname = 'public' and tablename = 'task_run_entries'
          and policyname = 'Users can read their task run entries'
    ) then
        create policy "Users can read their task run entries"
        on public.task_run_entries for select
        using (
            exists (
                select 1 from public.task_capsules
                where task_capsules.id = task_run_entries.task_id
                  and task_capsules.user_id = auth.uid()
            )
        );
    end if;
end $$;

do $$ begin
    if not exists (
        select 1 from pg_policies
        where schemaname = 'public' and tablename = 'task_run_entries'
          and policyname = 'Users can insert their task run entries'
    ) then
        create policy "Users can insert their task run entries"
        on public.task_run_entries for insert
        with check (
            exists (
                select 1 from public.task_capsules
                where task_capsules.id = task_run_entries.task_id
                  and task_capsules.user_id = auth.uid()
            )
        );
    end if;
end $$;

-- ─── assistant_sessions ──────────────────────────────────────────────────────

create table if not exists public.assistant_sessions (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles (id) on delete cascade,
    client_kind text not null default 'terminal',
    status text not null default 'active',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

alter table public.assistant_sessions enable row level security;

do $$ begin
    if not exists (
        select 1 from pg_policies
        where schemaname = 'public' and tablename = 'assistant_sessions'
          and policyname = 'Users can read their sessions'
    ) then
        create policy "Users can read their sessions"
        on public.assistant_sessions for select
        using (auth.uid() = user_id);
    end if;
end $$;

do $$ begin
    if not exists (
        select 1 from pg_policies
        where schemaname = 'public' and tablename = 'assistant_sessions'
          and policyname = 'Users can insert their sessions'
    ) then
        create policy "Users can insert their sessions"
        on public.assistant_sessions for insert
        with check (auth.uid() = user_id);
    end if;
end $$;

drop trigger if exists assistant_sessions_set_updated_at on public.assistant_sessions;
create trigger assistant_sessions_set_updated_at
    before update on public.assistant_sessions
    for each row execute function public.set_updated_at();
