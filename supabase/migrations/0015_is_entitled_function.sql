-- Entitlement rule as a single Postgres source of truth.
--
-- Owner decision 2026-07-09: the role/trial/subscription permission logic
-- should live in the database, not be re-implemented in application code where
-- copies can drift. This function is THE rule. The Python server calls
-- `select public.is_entitled(uid)` to gate the message/wake paths, and the same
-- function can back RLS policies on user-owned tables if/when the server moves
-- to connecting under the user's role (the "database physically refuses" step,
-- deferred).
--
-- Truth table (matches docs/product/onboarding-billing.md):
--   entitled = role in ('admin','comped')            -- owner/staff + comped testers
--           OR subscription_status in ('active','trialing')
--           OR now() < trial_ends_at                 -- still inside the free trial
--
-- A user with no account_access row is NOT entitled (fails closed): EXISTS over
-- an empty match returns false.
--
-- security definer + a locked search_path so the function can always read the
-- access rows regardless of the caller's RLS, and so it is safe to use inside
-- RLS policies later without recursion. It only READS; it grants no writes.

create or replace function public.is_entitled(uid uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
    select exists (
        select 1
        from public.account_access a
        left join public.profiles p on p.id = a.user_id
        where a.user_id = uid
          and (
              a.role in ('admin', 'comped')
              or p.subscription_status in ('active', 'trialing')
              or (a.trial_ends_at is not null and now() < a.trial_ends_at)
          )
    );
$$;

-- Let signed-in clients and RLS policies call it too (future-proofing for the
-- physical-RLS step). The server's own privileged role already has execute.
grant execute on function public.is_entitled(uuid) to authenticated;
