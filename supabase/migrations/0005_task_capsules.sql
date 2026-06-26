-- Server-owned task capsules for the first operator/autonomy loop.
--
-- A task capsule is the compact state Blob needs to resume one active
-- objective without replaying a large chat history.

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

create unique index if not exists task_capsules_one_current_per_user_idx
on public.task_capsules (user_id)
where status in ('active', 'paused', 'blocked');

create table if not exists public.task_run_entries (
    id uuid primary key default gen_random_uuid(),
    task_id uuid not null references public.task_capsules (id) on delete cascade,
    summary text not null,
    created_at timestamptz not null default now()
);

create index if not exists task_run_entries_task_created_idx
on public.task_run_entries (task_id, created_at);

drop trigger if exists task_capsules_set_updated_at on public.task_capsules;
create trigger task_capsules_set_updated_at
before update on public.task_capsules
for each row execute function public.set_updated_at();

alter table public.task_capsules enable row level security;
alter table public.task_run_entries enable row level security;

create policy "Users can read their task capsules"
on public.task_capsules
for select
using (auth.uid() = user_id);

create policy "Users can read their task run entries"
on public.task_run_entries
for select
using (
    exists (
        select 1
        from public.task_capsules
        where task_capsules.id = task_run_entries.task_id
          and task_capsules.user_id = auth.uid()
    )
);
