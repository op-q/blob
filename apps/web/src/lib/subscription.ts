import type { Session } from "@supabase/supabase-js";

import { TRIAL_DURATION_MS } from "../config/billing";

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

export function trialRemainingMs(createdAt: string | null | undefined, now: number): number {
  if (!createdAt) return 0;

  const start = Date.parse(createdAt);
  if (!Number.isFinite(start)) return 0;

  return start + TRIAL_DURATION_MS - now;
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
  session: Session | null,
  subscriptionStatus: string | null,
  now: number
): SubscriptionState {
  if (hasPaidSubscription(subscriptionStatus)) {
    return { status: "active" };
  }

  const remainingMs = trialRemainingMs(session?.user?.created_at, now);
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
