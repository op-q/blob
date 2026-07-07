# Stripe

Last checked: 2026-06-18

## Official Docs

- https://docs.stripe.com/billing/subscriptions/designing-integration
- https://docs.stripe.com/customer-management/integrate-customer-portal
- https://docs.stripe.com/payments/checkout

## Env Vars

- `NEXT_PUBLIC_STRIPE_BILLING_PORTAL_URL`: client-safe temporary billing portal
  entry URL for the web account surface.
- Future server-only vars should include `STRIPE_SECRET_KEY`,
  `STRIPE_WEBHOOK_SECRET`, and price/customer mapping configuration only after
  server-side billing is wired.

## Boundaries

- Blob owns account UI state, subscription affordances, and entitlement checks.
- Stripe owns subscription checkout, recurring billing, payment method updates,
  cancellations, invoices, dunning, and the Customer Portal.

## Security Rules

- Never expose `STRIPE_SECRET_KEY` to web or mobile clients.
- Do not create portal sessions in client code.
- Production billing portal access should be customer-specific and created by a
  server route after verifying the signed-in user.
- Billing changes are user-representing actions and must require explicit user
  clicks.
- Future webhook handling must verify signatures, record every Stripe event id
  before side effects, and skip already-processed ids without replaying writes.
- Future entitlement checks must be repaired from Stripe/provider truth plus
  local entitlement rows. Failed, incomplete, expired, or unverified payment
  states must not grant Blob access or account capability.

When server-side billing is wired:

- store Stripe customer/subscription/invoice ids and enough metadata to recover
  if a webhook arrives before Blob's local row exists
- snapshot price, currency, and plan/fee details onto subscription rows so old
  subscribers are not reinterpreted through a newer public price
- preserve billing history; archive/deactivate instead of deleting provider or
  local records unless a cleanup policy says it is safe
- add a support/recovery path that compares Stripe objects, local rows, webhook
  event status, and entitlement state before any manual repair

## Failure Modes

- Missing billing portal URL: the web manage button stays disabled.
- Signed-out user: the web manage button stays disabled.
- Future server route failure: show a small account-surface error and keep the
  subscription card stable.
- Missed or failed webhook: resend/reprocess from the recorded event id after
  fixing the root cause; never force duplicate side effects blindly.

## Validation

- `pnpm --dir apps/web typecheck`
- `pnpm --dir apps/web build`
- Expected safe failure when unconfigured: pricing card renders with disabled
  `manage`.

## Status

- Prototype. Web has a temporary portal-link affordance only.
- Server-side Stripe customer, checkout, webhook, entitlement, and Customer
  Portal session creation are not wired yet.
