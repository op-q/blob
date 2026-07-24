# Onboarding And Billing

## Authentication

The assistant uses email-only authentication.

Flow:

1. User enters an email address.
2. The server sends a one-time passcode to that email.
3. User enters the passcode.
4. If the email is new, the account is created.
5. If the email already exists, the user is signed in.

There are no passwords.

## Trial

Every new account gets 3 days of full access.

The trial starts only after Supabase verifies the email. Migration 0016 stores
that moment in `public.account_access.trial_started_at` from
`auth.users.email_confirmed_at` and sets `trial_ends_at` exactly 3 days later.
An unverified account has no ticking trial window. The verification trigger
fills the window only when `trial_started_at` is still null, so changing or
re-verifying an email cannot reset the trial. During the trial the user can try
every feature in the current product.

Subscribing early keeps the free days. `/api/billing/subscribe` creates the
Stripe subscription with `trial_end = account_access.trial_ends_at` while that
window is still ahead, so the saved card is charged only when the free period
closes (status `trialing` → `active`, both entitled). An expired or missing
window charges immediately — which is also the paid-recovery path after a
forced sleep.

## Access Enforcement

Blob only runs on the mobile/desktop apps (never the web — the web is the
account/billing surface only), and those apps talk to the Python server. So
access is enforced on the **server**, not the client.

The permission rule itself lives in the **database** as the Postgres function
`public.is_entitled(uid)` (migration 0015) — the single source of truth, not a
copy in application code. The server gates each turn by calling
`select public.is_entitled(:uid)`. A user is entitled when:

- their `account_access.role` is `admin` or `comped` (owner/staff and
  comped testers bypass billing), OR
- `profiles.subscription_status` is `active`/`trialing`, OR
- `now()` is before `account_access.trial_ends_at`.

When none of those hold, every authenticated assistant surface stops doing
work before it reaches the runtime, audio transcription, connector execution,
or stored results:

- **Text, audio, and idle nudges** return Blob's sleeping response without
  running the model, STT, or a tool.
- **Live session creation and connector/task/work endpoints** return the same
  structured response with HTTP 402.
- **Live WebSockets** send the sleeping response with `mic_open=false` and
  close if access is absent at connection time or expires before the next
  client event.
- Responses carry `response_source=server-access-gate`, which lets thin clients
  render the account-access state without inventing entitlement logic.

The gate applies only to the Supabase-authenticated `hosted` deployment
profile. `local` and owner-token `self_hosted` deployments bypass billing by
design. A hosted caller fails closed when `DATABASE_URL` is missing or the
entitlement read fails; hosted access must be positively authorized. The
`account_access` table is writable only by the service role, so a user cannot
extend their own trial or self-promote to a bypass role.

## Subscription

After the 3-day trial expires:

- The subscription price is €15 per month. The number lives in one place in
  code — `apps/web/src/config/billing.ts` — so it never needs to be changed in
  more than one file. That file is display-only: the amount actually charged
  is whatever the Stripe Price behind `STRIPE_PRICE_ID` is set to (see
  `docs/services/stripe.md`), so keep the two in sync by hand.
- Subscription checkout and account billing are handled on the website
  (payments are web-only; Blob never runs an in-app purchase flow).
- Mobile reflects account status as a temporary sleeping/subscription-required
  card and disables the mic and composer. It rechecks access when the app
  returns to the foreground.

## Store Compliance

Website billing must be implemented with current Apple App Store and Google
Play rules in mind.

The default mobile card contains no outside-payment button, link, price, or
checkout instruction. Google Play's Payments policy prohibits in-app buttons,
links, messaging, and other calls to action that lead to another payment method
unless the developer enrolls in an applicable program. Add an external payment
link only after the owner enrolls the app, integrates the required APIs, and
region-gates the flow. Last checked 2026-07-10:
[`Google Play Payments policy`](https://support.google.com/googleplay/android-developer/answer/9858738).
