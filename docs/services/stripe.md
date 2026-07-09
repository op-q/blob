# Stripe

Last checked: 2026-07-09.

## Official Docs

- https://docs.stripe.com/billing/subscriptions/designing-integration
- https://docs.stripe.com/customer-management/integrate-customer-portal
- https://docs.stripe.com/payments/checkout
- https://docs.stripe.com/payments/save-and-reuse (SetupIntent + PaymentElement,
  the pattern used here)

## Env Vars

Server-only (apps/web, never exposed to the client):

- `STRIPE_SECRET_KEY`: Stripe secret API key.
- `STRIPE_WEBHOOK_SECRET`: signing secret for the `/api/billing/webhook` endpoint.
- `STRIPE_PRICE_ID`: the recurring price used by `/api/billing/subscribe`.

Client-safe:

- `NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY`: loads Stripe.js for the embedded
  PaymentElement card form.

## Boundaries

- Blob owns account UI state, subscription affordances, and entitlement checks.
- Stripe owns subscription checkout, recurring billing, payment method updates,
  cancellations, invoices, dunning, and the Customer Portal.

## Security Rules

- Never expose `STRIPE_SECRET_KEY` to web or mobile clients. All Stripe API
  calls happen in `apps/web/src/app/api/billing/*/route.ts`
  (`export const runtime = "nodejs"`), never in client components.
- Portal and checkout sessions are created server-side after verifying the
  signed-in user's Supabase bearer token (`requireAuthenticatedUser` in
  `apps/web/src/lib/server/supabase-admin.ts`), matching the pattern in
  `apps/web/src/app/api/account/delete/route.ts`.
- `profiles.stripe_customer_id`, `subscription_status`, `subscription_id`, and
  `current_period_end` can only be written by the Supabase service role (the
  webhook and subscribe routes). `supabase/migrations/0013_stripe_billing.sql`
  revokes client `UPDATE` on those columns so a signed-in user cannot grant
  themselves a subscription by calling the Supabase client directly.
- The webhook route (`/api/billing/webhook`) verifies the Stripe signature,
  records every event id in `stripe_webhook_events` before acting on it, and
  returns early on a duplicate id instead of replaying writes.
- Entitlement checks read `profiles.subscription_status` (`active` or
  `trialing` count as paid); nothing else grants account capability. The
  server-side gate that actually blocks a lapsed account lives in
  `server/billing/entitlements.py` and also consults `account_access`
  (role + trial window) — see `docs/product/onboarding-billing.md` and
  `docs/plans/trial-access-gate-plan-2026-07-09.md`.

## Flow (as wired)

1. `POST /api/billing/setup-intent` — get-or-create a Stripe customer for the
   signed-in user (stored on `profiles.stripe_customer_id`), create a
   SetupIntent, return its client secret.
2. Client mounts Stripe.js `Elements` + `PaymentElement` with that secret
   (`apps/web/src/components/purchase-modal.tsx`) and calls
   `stripe.confirmSetup()` to save the card — no charge yet.
3. `POST /api/billing/subscribe` — verify the SetupIntent belongs to this
   user/customer, set it as the default payment method, create the Stripe
   subscription (`STRIPE_PRICE_ID`), write the resulting status onto
   `profiles` immediately (so the UI does not have to wait on the webhook).
4. `POST /api/billing/webhook` — `customer.subscription.{created,updated,deleted}`
   keep `profiles.subscription_status`/`subscription_id`/`current_period_end`
   in sync going forward (renewals, cancellations, payment failures).
5. `POST /api/billing/portal` — look up `profiles.stripe_customer_id` and mint
   a Customer Portal session; the web "manage" link opens it in a new tab.

## Failure Modes

- No `stripe_customer_id` yet: `/api/billing/portal` and `/api/billing/subscribe`
  return an error instead of guessing a customer.
- Signed-out user: all billing routes 401 via `requireAuthenticatedUser`.
- Server route failure: `blob-web-app.tsx` surfaces the error inline on the
  profile card or inside the purchase modal; the subscription card state does
  not change until a route call actually succeeds.
- Missed or failed webhook: the initial `active`/`trialing` status is written
  synchronously by `/api/billing/subscribe`, so first activation does not
  depend on webhook delivery. Later lifecycle changes (cancel, renew, payment
  failure) do depend on the webhook — resend/reprocess from Stripe's dashboard
  after fixing the root cause; `stripe_webhook_events` prevents double-processing
  a replay.

## Validation

- `pnpm --dir apps/web typecheck`
- `pnpm --dir apps/web build`
- Expected safe failure when unconfigured: `getStripeClient()` /
  `requireStripePriceId()` / `requireStripeWebhookSecret()` throw a clear
  "Set STRIPE_..." error instead of silently no-opping; the purchase modal
  shows "Set NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY..." if that key is missing.

## Going Live / Testing (owner steps)

The code is wired; these are the manual Stripe-side steps to make it work. Use
test keys (`sk_test_…` / `pk_test_…`) first.

1. Create a recurring **Price** in the Stripe dashboard (Product catalog → your
   plan). Copy its `price_…` id into `STRIPE_PRICE_ID`. Keep the amount in sync
   with the display price in `apps/web/src/config/billing.ts` (currently €15).
2. Set the four env vars in `apps/web`: `STRIPE_SECRET_KEY`,
   `NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY`, `STRIPE_PRICE_ID`,
   `STRIPE_WEBHOOK_SECRET`.
3. Webhook: Dashboard → Developers → Webhooks → Add endpoint →
   `https://<domain>/api/billing/webhook`, subscribe to
   `customer.subscription.created`, `.updated`, `.deleted`; copy the signing
   secret into `STRIPE_WEBHOOK_SECRET`.
4. Local test without a domain: `stripe listen --forward-to
   localhost:3000/api/billing/webhook` prints a `whsec_…` to use as
   `STRIPE_WEBHOOK_SECRET`. Test card `4242 4242 4242 4242`, any future
   expiry/CVC. Exercise the full loop: add card → subscribe → cancel from the
   Customer Portal → confirm `profiles.subscription_status` updates and the
   server access gate (`public.is_entitled`) flips.

## Status

- Wired, not yet exercised against a live Stripe account. Needs the four env
  vars above and the registered webhook endpoint.
- Web-only: this is not mirrored into the local SQLite terminal path
  (`server/storage/database.py`) or `server/billing/` — the terminal prototype
  has no billing surface yet. Revisit if/when the Python server needs its own
  entitlement check.
- Known gap: the initial `/api/billing/subscribe` call does not yet handle a
  subscription that comes back `incomplete` needing extra 3DS/SCA
  confirmation after creation (the SetupIntent confirmation step covers the
  common case). Revisit before relying on this for real card issuers that
  require it.
