# Trial + Role Access Gate Plan

Status: done (completed 2026-07-10)
Owner decisions captured this session (2026-07-09):

- **Separate table** for roles/trial (not columns on profiles).
- **Soft block as forced sleep**: when a trial expires with no subscription,
  Blob goes to sleep and cannot work. Trying to wake him gets a sleepy
  wave-away and he goes back to sleep. No cold paywall error.
- **Payments are web-only.** Store builds show access state but do not steer to
  an outside checkout unless the applicable storefront program is in place.
- **Canonical domains (superseded 2026-07-24):** `blob.lifbom.com` is the
  website and account origin; `api.blob.lifbom.com` is the hosted API. This
  replaces the original 2026-07-09 domain decision.

## Problem

The 3-day free period is computed **client-side only** in the web app
(`apps/web/src/lib/subscription.ts`) and is purely cosmetic. The real product
runs on mobile/terminal talking to the Python server, and that server does
**zero** entitlement checking: it verifies the Supabase token to get a
`user_id`, then serves Blob to any authenticated user forever. There is also
no role concept anywhere (`role` in code is only `MessageRole`). So: the free
period is effectively infinite and there is no way to comp a tester or keep
the owner from being locked out of his own product.

## Enforcement point (the key insight)

Blocking must live on the **Python server** message/wake paths, because that is
what mobile and terminal hit. Web is just the account surface. The gate only
bites for authenticated callers (`caller.user_id is not None`); local/dev with
Supabase auth off stays fully open (unchanged behavior). On the hosted/authed
path the server already holds a Supabase Postgres connection
(`PostgresAssistantRepository`, wired when `SUPABASE_URL` +
`SUPABASE_PUBLISHABLE_KEY` + `DATABASE_URL` are all set), so entitlement truth
is read straight from Postgres.

Clients need no new logic: the server returns `face_state = SLEEPING` plus a
short sleepy line, and mobile already renders `face_state` from the response
contract, so sleeping-Blob shows up for free.

## Entitlement rule

```text
entitled = role in {admin, comped}
         OR subscription_status in {active, trialing}
         OR (trial_ends_at is set AND now < trial_ends_at)
```

- `role` and `trial_ends_at` live in the new `account_access` table.
- `subscription_status` stays on `profiles` (migration 0013, written by the
  Stripe webhook).

## Phases

- [x] **P1 Schema — Supabase.** `supabase/migrations/0014_account_access.sql`:
  `account_access(user_id pk → profiles, role text default 'user',
  trial_ends_at timestamptz, created_at, updated_at)`; RLS (user can read own
  row; only the service role writes — same shape as the billing columns);
  extend `handle_new_user()` to also insert an `account_access` row with
  `trial_ends_at = now() + interval '3 days'`; backfill existing profiles with
  `coalesce(created_at, now()) + interval '3 days'`.
- [x] **P2 Schema — SQLite mirror.** Same `account_access` table in
  `server/storage/database.py` (kept conceptually aligned per AGENTS rule).
  The SQLite-side trial-write is intentionally NOT wired: the gate only reads
  Postgres on the hosted/authed path, and the local/offline path is never
  gated, so nothing reads a local trial row. If local auth ever gains a gate,
  add an `AccountAccessRepository` write here then.
- [x] **P3 Entitlement module.** `server/billing/entitlements.py`: pure
  `is_entitled(role, subscription_status, trial_ends_at, now)` + a Postgres
  read (`PostgresAssistantRepository.read_entitlement(user_id)`).
- [x] **P4 Server gate.** In `http.py`, for an authed caller on `/v1/message`
  and `/v1/sessions`, check entitlement; if not entitled return the
  sleeping wave-away `AssistantResponse` instead of running the runtime /
  creating a live session.
- [x] **P5 Personality.** Add the locked-sleep wave-away line to
  `VoiceProfile` (`personality.py`) and document the behavior in
  `docs/personality/blob.md` (paired-file rule). Voice-safe and ≤2 sentences;
  P9 made it payment-neutral for store compliance.
- [x] **P6 Tests.** Entitlement truth table; gate returns SLEEPING for an
  expired unpaid caller and passes through for an entitled one; local/anon
  caller is unaffected.
- [x] **P7 Docs + hygiene.** `onboarding-billing.md`, `stripe.md`,
  `docs/checklist.md`, save-file row, memory + `blob.lifbom.com` domain fix.
- [x] **P8 Rule into the DB (owner decision 2026-07-09).** Moved the
  entitlement rule out of Python and into `public.is_entitled(uid)`
  (migration 0015) as the single source of truth; the server now calls
  `select public.is_entitled(:uid)` instead of re-deriving it. Removed the
  duplicated Python rule (`server/billing/entitlements.py`) and its unit test
  so nothing can drift. Chosen depth: "DB owns the rule, server obeys it."
  NOT chosen (deferred): "DB physically refuses" — having the server connect
  under the user's `authenticated` role so RLS on user-owned tables blocks
  unentitled reads/writes at the data layer. `is_entitled` is already
  `security definer` so it can back those RLS policies when that step happens.
- [x] **P9 Email-verified timing + Android-first enforcement (2026-07-10).**
  Migration 0016 adds `trial_started_at`, realigns existing rows to
  `auth.users.email_confirmed_at`, starts new trials only on first email
  confirmation, and prevents re-verification from resetting the window. The
  server now fails closed for authenticated callers and gates text, audio,
  nudge, live, connector, task, component, and work routes before doing work;
  live WebSockets recheck access and close the mic. Mobile detects the
  server-access response, forces sleep, disables mic/composer, renders a
  temporary subscription-required card, and rechecks on foreground. The card
  intentionally has no external checkout link because Google Play requires
  program enrollment and API integration before outside-payment steering.

## Testability note (P8)

Moving the rule into SQL means its truth table is no longer unit-tested in the
stdlib suite (the old `tests/test_entitlements.py` tested the deleted Python
copy). The gate BEHAVIOR is still covered by
`tests/test_http_entitlement_gate.py` (locked → sleep + runtime skipped;
entitled → passthrough; anonymous local → open; authenticated infra failure →
closed). Migration 0016 also has a static contract test, but the SQL rule itself
still needs a live Postgres integration test.

## Follow-ups

- Per-request Postgres connection for the entitlement read follows the existing
  per-request `SupabaseAuthClient` pattern; fine for pre-launch traffic, note a
  pooling follow-up.
- Trial length (3 days) is duplicated between the web config
  (`config/billing.ts`) and the migration interval; they must be changed
  together. Documented, not yet unified.
- Push migration 0016 to hosted Supabase and prove the verification timestamp,
  three-day boundary, expiry, paid recovery, admin, and comped cases against a
  live account (owner operation).
- Add a Play-compliant outside-payment link only after program enrollment,
  required API integration, and regional handling exist.
- RLS audit 2026-07-10 (all tables verified owner-scoped; two accepted items):
  1. `is_entitled(uuid)` is granted to `authenticated` and takes an arbitrary
     uuid, so any signed-in user can probe another uuid's entitled boolean.
     One-bit leak, no data or writes. Tighten (self-only guard or revoke the
     grant until RLS-backed policies need it) when P8 happens.
  2. The Python server's `DATABASE_URL` role bypasses RLS entirely, so RLS
     protects only the supabase-js client path today; server + `is_entitled`
     are the real data-layer enforcement. This is the deferred P8 decision
     (owner, 2026-07-09), restated here so nobody mistakes RLS for the gate.
- Hosted push done 2026-07-10 (versions 0001–0017 recorded; 0011 duplicate
  renumbered to 0017). Found afterward: the pre-existing owner auth user
  predates the signup trigger and has no `profiles`/`account_access` rows, so
  the fail-closed gate locks it out until rows are inserted (see rehearsal).
