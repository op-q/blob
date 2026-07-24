-- Durable Blob-owned task queue and project-targeted schedules.
--
-- Blob is the only normal writer. Authenticated users may read their queue;
-- service-role server code owns inserts and status changes.

alter table public.scheduled_items
    add column if not exists project_id uuid
        references public.projects (id) on delete set null;

create index if not exists scheduled_items_project_status_idx
on public.scheduled_items (project_id, status, next_fire_at);

create table if not exists public.queued_tasks (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles (id) on delete cascade,
    project_id uuid references public.projects (id) on delete set null,
    title text not null,
    detail text not null default '',
    status text not null default 'queued'
        check (status in ('queued', 'scheduled', 'done', 'cancelled')),
    scheduled_item_id uuid unique
        references public.scheduled_items (id) on delete set null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists queued_tasks_user_status_created_idx
on public.queued_tasks (user_id, status, created_at);

create index if not exists queued_tasks_project_status_created_idx
on public.queued_tasks (project_id, status, created_at);

drop trigger if exists queued_tasks_set_updated_at on public.queued_tasks;
create trigger queued_tasks_set_updated_at
    before update on public.queued_tasks
    for each row execute function public.set_updated_at();

alter table public.queued_tasks enable row level security;

create policy "Users can read their queued tasks"
    on public.queued_tasks for select
    using (auth.uid() = user_id);
