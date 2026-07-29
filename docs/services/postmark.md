# Postmark

Last checked: 2026-07-10

Transactional email for the web account surface. First (and so far only) use:
the dormant-account warning email required by the retention policy stated on
`/terms` — warn ~11 months after entitlement lapses, delete at 12 months. The
worker is the web cron route `apps/web/src/app/api/cron/purge-dormant/route.ts`
(decision rule in `apps/web/src/lib/server/dormancy.ts`, Stripe cleanup shared
with account deletion via `billing-teardown.ts`). Supabase auth OTP emails are
rendered and sent by Supabase Auth, not the Postmark API — they only ride the
same Postmark server over SMTP once the owner points Supabase's custom SMTP at
it (their templates live in the Supabase dashboard; sources in
`docs/dev/email-templates/`).

## Official Docs

- https://postmarkapp.com/developer/api/templates-api
- https://postmarkapp.com/developer/api/email-api#email-with-template
- https://postmarkapp.com/support/article/1117-how-do-i-use-a-template

## Env Vars

Use a dedicated Postmark server token for Blob so another application cannot
expand its credential blast radius. The sender must use a Postmark-verified
`lifbom.com` domain or sender signature.

Server-only (apps/web, never exposed to the client):

- `POSTMARK_SERVER_TOKEN`: Blob's server API token.
- `POSTMARK_FROM_EMAIL`: sender signature; defaults to `hello@lifbom.com`.
  Cloudflare email forwarding handles inbound mail only; Postmark must
  separately verify the sender or domain before it can send from this address.
- `POSTMARK_DORMANCY_TEMPLATE_ALIAS`: template alias, defaults to
  `account-dormancy-warning`.
- `CLEANUP_CRON_SECRET`: bearer secret protecting `/api/cron/purge-dormant`
  (generate with `openssl rand -hex 32`).

## Boundaries

- Blob owns: who gets warned/purged and when (the dormancy rule), the template
  model values, marking `account_access.dormancy_warned_at`, and the purge
  itself (Stripe teardown, then auth user deletion).
- Postmark owns: template rendering, delivery, bounces, and suppression lists.

## Security Rules

- All Postmark calls are server-side from the cron route; the token never
  reaches a client.
- The cron route requires the `CLEANUP_CRON_SECRET` bearer and does nothing
  without it.
- The warning is sent BEFORE `dormancy_warned_at` is written — a failed mark
  means at most a duplicate warning, never an unwarned purge. A purge requires
  a warning recorded during the current dormancy spell that is at least 30
  days old.
- No approval flow: this is operator infrastructure, not a Blob connector
  action. It must stay out of `ConnectorExecutor` and the catalog.

## Failure Modes

- Missing `POSTMARK_*`/`CLEANUP_CRON_SECRET`: the route 401s or reports the
  user-level error in its `errors` array; nothing is purged for that user.
- Postmark 4xx/5xx: the send throws, the user is skipped this run, retried on
  the next cron tick.
- Stripe/network failure during purge: same — skipped, retried, auth user only
  deleted after Stripe cleanup succeeded.

## Templates

Template sources live in `docs/dev/email-templates/` (one folder per
template with `body.html` + `body.txt`; subjects, variables, and the
Postmark-vs-Supabase destination split in that folder's README). Postmark-API
template so far: `account-dormancy-warning` with model variables
`delete_date` (YYYY-MM-DD) and `action_url`. The auth OTP templates
(`auth-signup-confirm/`, `auth-signin-otp/`) are pasted into the Supabase
dashboard instead, not Postmark.

## Scheduling (owner runs in the Supabase SQL editor)

```sql
create extension if not exists pg_cron;
create extension if not exists pg_net;

select cron.schedule(
  'purge-dormant-accounts-daily',
  '0 4 * * *',
  $$
  select net.http_post(
    url := 'https://blob.lifbom.com/api/cron/purge-dormant',
    headers := jsonb_build_object(
      'Content-Type', 'application/json',
      'Authorization', 'Bearer YOUR_CLEANUP_CRON_SECRET'
    ),
    body := '{}'::jsonb
  );
  $$
);
```

## Validation

- Unit rule coverage: `pnpm --dir apps/web test` (dormancy.test.ts).
- Manual run:
  `curl -X POST https://blob.lifbom.com/api/cron/purge-dormant -H 'Authorization: Bearer YOUR_CLEANUP_CRON_SECRET'`
  → `{"ok":true,"checked":N,"warned":N,"purged":N,"errors":[]}`.
- Rehearsal: set a test user's `account_access.trial_ends_at` back 336 days,
  run the curl, confirm the email arrives and `dormancy_warned_at` is set;
  then set `trial_ends_at` back 366 days and `dormancy_warned_at` back 31
  days, run again, confirm the auth user is gone and Stripe is clean.

## Status

- 2026-07-10: route, rule, migration 0018 (`dormancy_warned_at`), and this doc
  landed. It is NOT live until the owner: creates a dedicated Blob Postmark
  server and `account-dormancy-warning` template, sets its
  `POSTMARK_SERVER_TOKEN` + `CLEANUP_CRON_SECRET` where the web app is hosted,
  pushes migration 0018, and schedules the pg_cron job. Optional: Postmark is
  not needed for the zero-key local path.
