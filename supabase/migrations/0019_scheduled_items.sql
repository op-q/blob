-- Durable Blob-owned reminders, routines, and scheduled tasks.
--
-- The schedule and action stay structured JSON so the v1 recurrence vocabulary
-- can grow without forcing a schema migration. Connector execution remains
-- behind the server-owned executor and approval policy.

create table if not exists public.scheduled_items (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles (id) on delete cascade,
    kind text not null check (kind in ('reminder', 'routine', 'scheduled_task')),
    spec_text text not null,
    schedule jsonb not null,
    timezone text not null,
    next_fire_at timestamptz,
    action jsonb not null,
    status text not null default 'active'
        check (status in ('active', 'paused', 'done', 'cancelled')),
    last_fired_at timestamptz,
    last_result text not null default '',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists scheduled_items_due_idx
on public.scheduled_items (status, next_fire_at);

drop trigger if exists scheduled_items_set_updated_at on public.scheduled_items;
create trigger scheduled_items_set_updated_at
    before update on public.scheduled_items
    for each row execute function public.set_updated_at();

alter table public.scheduled_items enable row level security;

create policy "Users can read their scheduled items"
    on public.scheduled_items for select
    using (auth.uid() = user_id);

create policy "Users can insert their scheduled items"
    on public.scheduled_items for insert
    with check (auth.uid() = user_id);

create policy "Users can update their scheduled items"
    on public.scheduled_items for update
    using (auth.uid() = user_id)
    with check (auth.uid() = user_id);

create policy "Users can delete their scheduled items"
    on public.scheduled_items for delete
    using (auth.uid() = user_id);

-- One durable fire job is also the eventual delivery queue row. The job state
-- is retryable; delivery claim state is separate so a prepared reminder can be
-- handed to exactly one WebSocket or poll response.
create table if not exists public.pending_deliveries (
    id uuid primary key default gen_random_uuid(),
    scheduled_item_id uuid not null
        references public.scheduled_items (id) on delete cascade,
    user_id uuid not null references public.profiles (id) on delete cascade,
    scheduled_for timestamptz not null,
    payload jsonb not null default '{}'::jsonb,
    status text not null default 'pending'
        check (status in ('pending', 'processing', 'waiting', 'done', 'failed')),
    delivery_status text not null default 'pending'
        check (delivery_status in ('pending', 'claimed', 'delivered')),
    attempts integer not null default 0,
    run_after timestamptz not null,
    last_error text not null default '',
    claimed_at timestamptz,
    delivered_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (scheduled_item_id, scheduled_for)
);

create index if not exists pending_deliveries_jobs_idx
on public.pending_deliveries (status, run_after);

create index if not exists pending_deliveries_user_status_idx
on public.pending_deliveries (user_id, delivery_status, created_at);

drop trigger if exists pending_deliveries_set_updated_at
on public.pending_deliveries;
create trigger pending_deliveries_set_updated_at
    before update on public.pending_deliveries
    for each row execute function public.set_updated_at();

alter table public.pending_deliveries enable row level security;

create policy "Users can read their pending deliveries"
    on public.pending_deliveries for select
    using (auth.uid() = user_id);

create policy "Users can insert their pending deliveries"
    on public.pending_deliveries for insert
    with check (auth.uid() = user_id);

create policy "Users can update their pending deliveries"
    on public.pending_deliveries for update
    using (auth.uid() = user_id)
    with check (auth.uid() = user_id);
