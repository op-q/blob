import type { Session } from "@supabase/supabase-js";

// New accounts get 24 hours of free access before a subscription is required.
export const TRIAL_DURATION_MS = 24 * 60 * 60 * 1000;

export type SubscriptionState =
  | { status: "active" }
  | { status: "trial"; label: string; remainingMs: number }
  | { status: "inactive" };

// Seam: real paid state will arrive from Stripe — e.g. a webhook writing to a
// billing table or the auth user's metadata. Until that backend exists we read an
// optional metadata flag and otherwise treat the account as unpaid, so "active"
// only ever shows after a genuine purchase.
export function hasPaidSubscription(session: Session | null): boolean {
  const meta = (session?.user?.user_metadata ?? {}) as Record<string, unknown>;
  return meta.subscription_status === "active" || meta.subscription_active === true;
}

export function trialRemainingMs(createdAt: string | null | undefined, now: number): number {
  if (!createdAt) return 0;

  const start = Date.parse(createdAt);
  if (!Number.isFinite(start)) return 0;

  return start + TRIAL_DURATION_MS - now;
}

// "23h left" while hours remain, then "59m left" … "1m left", then "<1m left".
export function formatTrialRemaining(remainingMs: number): string {
  if (remainingMs >= 3_600_000) {
    return `${Math.floor(remainingMs / 3_600_000)}h left`;
  }

  if (remainingMs >= 60_000) {
    return `${Math.floor(remainingMs / 60_000)}m left`;
  }

  return "<1m left";
}

export function deriveSubscriptionState(session: Session | null, now: number): SubscriptionState {
  if (hasPaidSubscription(session)) {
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
