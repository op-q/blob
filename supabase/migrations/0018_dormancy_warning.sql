-- Dormant-account purge state, backing the retention promise in the web
-- app's /terms page: accounts left inactive without a subscription for 12
-- months are deleted, with a warning email first.
--
-- The rule (evaluated by the web cron route /api/cron/purge-dormant, see
-- apps/web/src/lib/server/dormancy.ts):
--   lapsed_at   = greatest(account_access.trial_ends_at,
--                          profiles.current_period_end)
--   warn        when now() >= lapsed_at + 335 days and not yet warned for
--               this dormancy spell (dormancy_warned_at < lapsed_at counts
--               as a previous spell's warning)
--   purge       when now() >= lapsed_at + 365 days AND the warning was sent
--               at least 30 days ago
-- Entitled accounts (bypass role, active/trialing subscription, live trial)
-- are never touched.
--
-- Like the rest of account_access (0014), this column is written ONLY by the
-- service role; the existing read-only user policy covers it.

alter table public.account_access
    add column if not exists dormancy_warned_at timestamptz;
