-- Server-owned assistant sessions for terminal, mobile, web, and future clients.

create table if not exists public.assistant_sessions (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles (id) on delete cascade,
    client_kind text not null default 'terminal',
    status text not null default 'active',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

drop trigger if exists assistant_sessions_set_updated_at on public.assistant_sessions;
create trigger assistant_sessions_set_updated_at
before update on public.assistant_sessions
for each row execute function public.set_updated_at();

alter table public.assistant_sessions enable row level security;

create policy "Users can read their assistant sessions"
on public.assistant_sessions
for select
using (auth.uid() = user_id);
