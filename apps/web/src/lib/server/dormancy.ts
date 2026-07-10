// The retention rule promised in /terms: accounts left inactive without a
// subscription for 12 months are deleted, with a warning email first. "Lapsed"
// is measured from whichever entitlement ended last (trial or paid period) —
// after the trial there is no free tier, so a lapsed account is a dormant one.

const DAY_MS = 24 * 60 * 60 * 1000;

export const DORMANCY_PURGE_AFTER_MS = 365 * DAY_MS;
export const DORMANCY_WARN_AFTER_MS = 335 * DAY_MS;
// A warning must have stood at least this long before the purge may run, even
// if the warning went out late.
export const DORMANCY_MIN_NOTICE_MS = 30 * DAY_MS;

const BYPASS_ROLES = new Set(["admin", "comped"]);
const ENTITLED_SUBSCRIPTION_STATUSES = new Set(["active", "trialing"]);

export type DormancyRow = {
  role: string | null;
  subscriptionStatus: string | null;
  trialEndsAt: string | null;
  currentPeriodEnd: string | null;
  dormancyWarnedAt: string | null;
};

export type DormancyAction = "none" | "warn" | "purge";

export function lapsedAtMs(row: DormancyRow): number | null {
  const candidates = [row.trialEndsAt, row.currentPeriodEnd]
    .map((value) => (value ? Date.parse(value) : Number.NaN))
    .filter((value) => Number.isFinite(value));

  return candidates.length > 0 ? Math.max(...candidates) : null;
}

export function purgeDateMs(row: DormancyRow): number | null {
  const lapsedAt = lapsedAtMs(row);
  return lapsedAt === null ? null : lapsedAt + DORMANCY_PURGE_AFTER_MS;
}

export function dormancyAction(row: DormancyRow, now: number): DormancyAction {
  if (row.role && BYPASS_ROLES.has(row.role)) {
    return "none";
  }

  if (row.subscriptionStatus && ENTITLED_SUBSCRIPTION_STATUSES.has(row.subscriptionStatus)) {
    return "none";
  }

  const lapsedAt = lapsedAtMs(row);

  // No lapse reference (e.g. an account that never verified its email and has
  // no trial clock) is out of scope here — that is unverified-user cleanup,
  // not dormancy.
  if (lapsedAt === null || now < lapsedAt) {
    return "none";
  }

  if (now < lapsedAt + DORMANCY_WARN_AFTER_MS) {
    return "none";
  }

  // A warning only counts for the current dormancy spell: if the user came
  // back, resubscribed, and lapsed again, the old warning is stale and a
  // fresh one must go out before any purge.
  const warnedAt = row.dormancyWarnedAt ? Date.parse(row.dormancyWarnedAt) : Number.NaN;
  const warnedThisSpell = Number.isFinite(warnedAt) && warnedAt >= lapsedAt;

  if (!warnedThisSpell) {
    return "warn";
  }

  if (now >= lapsedAt + DORMANCY_PURGE_AFTER_MS && now >= warnedAt + DORMANCY_MIN_NOTICE_MS) {
    return "purge";
  }

  return "none";
}
