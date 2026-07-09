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

The trial window is stored server-side in `public.account_access.trial_ends_at`,
set to `now() + 3 days` by the Supabase signup trigger (`handle_new_user`).
During the trial the user can try every feature in the current product.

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

When none of those hold, the message and live-session routes stop doing work:

- **Text (`/v1/message`)**: Blob returns the sleeping face and a short, in-
  character line saying the free run is over and pointing to the website —
  never a cold error. He will not work for free.
- **Voice (`/v1/sessions`)**: fails closed (no live session) for now; a nicer
  sleeping handshake for the live path is a tracked follow-up in
  `docs/plans/trial-access-gate-plan-2026-07-09.md`.

The gate only applies to authenticated callers on the hosted path (Supabase +
`DATABASE_URL` configured); local/offline callers have no user and are never
gated. The `account_access` table is writable only by the service role, so a
user cannot extend their own trial or self-promote to a bypass role.

## Subscription

After the 3-day trial expires:

- The server sends the user an email explaining that a subscription is required to continue.
- The subscription price is €15 per month. The number lives in one place in
  code — `apps/web/src/config/billing.ts` — so it never needs to be changed in
  more than one file. That file is display-only: the amount actually charged
  is whatever the Stripe Price behind `STRIPE_PRICE_ID` is set to (see
  `docs/services/stripe.md`), so keep the two in sync by hand.
- Subscription checkout and account billing are handled on the website
  (payments are web-only; Blob never runs an in-app purchase flow).
- Future clients should reflect account status, but should avoid unsupported in-app purchase bypass language or flows.

## Store Compliance

Website billing must be implemented with current Apple App Store and Google Play rules in mind.

If mobile apps are distributed through app stores later, subscription prompts, external links, calls to action, and account-management flows must be reviewed for the current storefront, region, and entitlement requirements before release.
