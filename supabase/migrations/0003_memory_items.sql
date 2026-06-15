-- Server-owned distilled memory.
--
-- Transcripts are not memory. This table stores compact facts, preferences,
-- routines, connector state, and decisions that the server may retrieve into a
-- small prompt brief.

create table if not exists public.memory_items (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles (id) on delete cascade,
    kind text not null,
    content text not null,
    confidence numeric not null default 1.0,
    source text not null default 'user',
    status text not null default 'active',
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    last_used_at timestamptz,
    unique (user_id, kind, content)
);

create index if not exists memory_items_user_kind_status_idx
on public.memory_items (user_id, kind, status);

drop trigger if exists memory_items_set_updated_at on public.memory_items;
create trigger memory_items_set_updated_at
before update on public.memory_items
for each row execute function public.set_updated_at();

alter table public.memory_items enable row level security;

create policy "Users can read their memory items"
on public.memory_items
for select
using (auth.uid() = user_id);
