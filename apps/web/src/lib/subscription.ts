export type SubscriptionState =
  | { status: "active" }
  | { status: "trial"; label: string; remainingMs: number }
  | { status: "inactive" };

const ENTITLED_SUBSCRIPTION_STATUSES = new Set(["active", "trialing"]);

// Truth comes from profiles.subscription_status, written server-side by the
// Stripe webhook (and, on first activation, the /api/billing/subscribe route).
// Clients cannot set this column themselves — see supabase/migrations/0013.
export function hasPaidSubscription(subscriptionStatus: string | null): boolean {
  return Boolean(subscriptionStatus && ENTITLED_SUBSCRIPTION_STATUSES.has(subscriptionStatus));
}

export function trialRemainingMs(trialEndsAt: string | null | undefined, now: number): number {
  if (!trialEndsAt) return 0;

  const end = Date.parse(trialEndsAt);
  if (!Number.isFinite(end)) return 0;

  return end - now;
}

// Subscribing during the trial keeps the free days: /api/billing/subscribe
// creates the Stripe subscription with trial_end = account_access.trial_ends_at
// (as unix seconds), so the saved card is charged only when the free window
// closes. Stripe rejects a trial_end that is not comfortably in the future, so
// below this margin we return null and the subscription charges immediately.
const STRIPE_TRIAL_END_MIN_REMAINING_MS = 5 * 60 * 1000;

export function stripeTrialEndSeconds(
  trialEndsAt: string | null | undefined,
  now: number
): number | null {
  if (trialRemainingMs(trialEndsAt, now) < STRIPE_TRIAL_END_MIN_REMAINING_MS) {
    return null;
  }

  return Math.floor(Date.parse(trialEndsAt as string) / 1000);
}

// "2d left" while a full day or more remains, then "23h left" … "1m left",
// then "<1m left".
export function formatTrialRemaining(remainingMs: number): string {
  if (remainingMs >= 86_400_000) {
    return `${Math.floor(remainingMs / 86_400_000)}d left`;
  }

  if (remainingMs >= 3_600_000) {
    return `${Math.floor(remainingMs / 3_600_000)}h left`;
  }

  if (remainingMs >= 60_000) {
    return `${Math.floor(remainingMs / 60_000)}m left`;
  }

  return "<1m left";
}

export function deriveSubscriptionState(
  subscriptionStatus: string | null,
  trialEndsAt: string | null,
  now: number
): SubscriptionState {
  if (hasPaidSubscription(subscriptionStatus)) {
    return { status: "active" };
  }

  const remainingMs = trialRemainingMs(trialEndsAt, now);
  if (remainingMs > 0) {
    return { status: "trial", label: formatTrialRemaining(remainingMs), remainingMs };
  }

  return { status: "inactive" };
}

// Coarsest refresh cadence that still keeps the countdown looking live: every
// 30s while hours remain, every second inside the final hour.
export function nextTrialTickMs(remainingMs: number): number {
  if (remainingMs <= 0) return 60_000;
  if (remainingMs > 3_600_000) return 30_000;
  return 1_000;
}
