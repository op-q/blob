-- Standing autopilot permission grants.
--
-- Default absent = denied. Grants are scoped to the signed-in owner/user and
-- checked by server code before push, draft PR, or future high-authority steps.

create table if not exists public.autopilot_permission_grants (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles (id) on delete cascade,
    action text not null,
    status text not null default 'active',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (user_id, action)
);

create index if not exists autopilot_permission_user_status_idx
on public.autopilot_permission_grants (user_id, status);

drop trigger if exists autopilot_permission_grants_set_updated_at
on public.autopilot_permission_grants;
create trigger autopilot_permission_grants_set_updated_at
    before update on public.autopilot_permission_grants
    for each row execute function public.set_updated_at();

alter table public.autopilot_permission_grants enable row level security;

create policy "Users can read their autopilot permission grants"
    on public.autopilot_permission_grants for select
    using (auth.uid() = user_id);

create policy "Users can insert their autopilot permission grants"
    on public.autopilot_permission_grants for insert
    with check (auth.uid() = user_id);

create policy "Users can update their autopilot permission grants"
    on public.autopilot_permission_grants for update
    using (auth.uid() = user_id)
    with check (auth.uid() = user_id);
