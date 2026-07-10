-- Start Blob's three-day free period when Supabase verifies the email.
--
-- Migration 0014 started the clock when auth.users was inserted. Email OTP
-- users can wait before entering the code, so that charged them for time when
-- they could not use Blob. The verified timestamp is now the only trial start.

alter table public.account_access
    add column if not exists trial_started_at timestamptz;

-- Existing rows were all created before trial_started_at existed. Realign
-- their window to Supabase's verification timestamp; unverified accounts have
-- no trial window yet. Roles and paid subscription status remain independent.
update public.account_access a
set
    trial_started_at = u.email_confirmed_at,
    trial_ends_at = case
        when u.email_confirmed_at is null then null
        else u.email_confirmed_at + interval '3 days'
    end
from auth.users u
where a.user_id = u.id
  and a.trial_started_at is null;

-- Keep the account row creation atomic with the profile row. Auto-confirmed
-- users start immediately; normal email OTP users start with a null window.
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

    insert into public.account_access (
        user_id,
        trial_started_at,
        trial_ends_at
    )
    values (
        new.id,
        new.email_confirmed_at,
        case
            when new.email_confirmed_at is null then null
            else new.email_confirmed_at + interval '3 days'
        end
    )
    on conflict (user_id) do nothing;

    return new;
end;
$$;

-- Set the window exactly once when email confirmation happens. The conflict
-- clause only fills a missing start, so changing/re-verifying an email cannot
-- grant another trial.
create or replace function public.handle_user_email_verified()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
    insert into public.account_access as existing_access (
        user_id,
        trial_started_at,
        trial_ends_at
    )
    values (
        new.id,
        new.email_confirmed_at,
        new.email_confirmed_at + interval '3 days'
    )
    on conflict (user_id) do update
    set
        trial_started_at = coalesce(
            existing_access.trial_started_at,
            excluded.trial_started_at
        ),
        trial_ends_at = case
            when existing_access.trial_started_at is null
                then excluded.trial_ends_at
            else existing_access.trial_ends_at
        end;

    return new;
end;
$$;

drop trigger if exists on_auth_user_email_verified on auth.users;
create trigger on_auth_user_email_verified
    after update of email_confirmed_at on auth.users
    for each row
    when (
        old.email_confirmed_at is null
        and new.email_confirmed_at is not null
    )
    execute function public.handle_user_email_verified();
