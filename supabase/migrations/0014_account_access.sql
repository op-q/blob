-- Account access: per-user role + trial window that gate Blob on the server.
--
-- Entitlement (checked server-side, see server/billing/entitlements.py):
--   role in ('admin','comped')
--   OR profiles.subscription_status in ('active','trialing')
--   OR now() < trial_ends_at
--
-- Roles/trial live in their own table (owner decision 2026-07-09) rather than
-- as more profiles columns. Like the billing columns in 0013, this table is
-- writable ONLY by the service role: a signed-in user must not be able to
-- extend their own trial or promote themselves to 'admin'/'comped'. So the
-- user gets a read-only policy and there are no client insert/update policies.

create table if not exists public.account_access (
    user_id uuid primary key references public.profiles (id) on delete cascade,
    role text not null default 'user',
    trial_ends_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

drop trigger if exists account_access_set_updated_at on public.account_access;
create trigger account_access_set_updated_at
    before update on public.account_access
    for each row execute function public.set_updated_at();

alter table public.account_access enable row level security;

-- Read-only for the owning user; all writes go through the service role.
create policy "Users can read their account access"
    on public.account_access for select
    using (auth.uid() = user_id);

-- Start every new account's 3-day trial at signup. This extends the existing
-- auth.users -> profiles trigger from 0007 so a fresh account gets both rows
-- in one shot. Runs as security definer, so RLS does not block the insert.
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

    insert into public.account_access (user_id, trial_ends_at)
    values (new.id, now() + interval '3 days')
    on conflict (user_id) do nothing;

    return new;
end;
$$;

-- Backfill existing accounts: give them a trial window measured from when the
-- account was created, so already-old accounts land correctly (expired if the
-- 3 days have passed, still trialing if not).
insert into public.account_access (user_id, trial_ends_at)
select p.id, coalesce(p.created_at, now()) + interval '3 days'
from public.profiles p
on conflict (user_id) do nothing;
