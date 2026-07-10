-- Stripe billing fields on profiles + webhook idempotency table.
--
-- Web-only for now: the local SQLite terminal path has no billing surface,
-- so this is not mirrored into server/storage/database.py.

alter table public.profiles
    add column if not exists stripe_customer_id text unique,
    add column if not exists subscription_status text not null default 'inactive',
    add column if not exists subscription_id text,
    add column if not exists current_period_end timestamptz;

-- Billing fields are written only by the webhook route using the Supabase
-- service role key, which bypasses RLS. Revoke direct client UPDATE on these
-- columns so a signed-in user cannot grant themselves an active subscription
-- through the existing "Users can update their profile" policy.
revoke update (
    stripe_customer_id,
    subscription_status,
    subscription_id,
    current_period_end
) on public.profiles from authenticated;

create table if not exists public.stripe_webhook_events (
    id text primary key,
    event_type text not null,
    processed_at timestamptz not null default now()
);

-- RLS enabled with no policies: only the service role (which bypasses RLS)
-- may read or write processed event ids.
alter table public.stripe_webhook_events enable row level security;
