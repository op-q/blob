/// <reference types="jest" />

import {
  deriveSubscriptionState,
  formatTrialRemaining,
  hasPaidSubscription,
  nextTrialTickMs,
  trialRemainingMs
} from "./subscription";

describe("hasPaidSubscription", () => {
  it("treats active and trialing as paid", () => {
    expect(hasPaidSubscription("active")).toBe(true);
    expect(hasPaidSubscription("trialing")).toBe(true);
  });

  it("treats everything else, including null, as not paid", () => {
    expect(hasPaidSubscription(null)).toBe(false);
    expect(hasPaidSubscription("canceled")).toBe(false);
    expect(hasPaidSubscription("past_due")).toBe(false);
    expect(hasPaidSubscription("")).toBe(false);
  });
});

describe("trialRemainingMs", () => {
  it("returns 0 for a missing trial end", () => {
    expect(trialRemainingMs(null, Date.now())).toBe(0);
    expect(trialRemainingMs(undefined, Date.now())).toBe(0);
  });

  it("returns 0 for an unparseable trial end", () => {
    expect(trialRemainingMs("not-a-date", Date.now())).toBe(0);
  });

  it("counts down to the server-owned trial end", () => {
    const end = Date.parse("2026-01-04T00:00:00.000Z");
    expect(trialRemainingMs("2026-01-04T00:00:00.000Z", end - 1_000)).toBe(1_000);
    expect(trialRemainingMs("2026-01-04T00:00:00.000Z", end)).toBe(0);
  });

  it("goes negative once the trial window has passed", () => {
    const end = Date.parse("2026-01-04T00:00:00.000Z");
    const remaining = trialRemainingMs("2026-01-04T00:00:00.000Z", end + 1000);
    expect(remaining).toBe(-1000);
  });
});

describe("formatTrialRemaining", () => {
  it("shows days once a full day or more remains", () => {
    expect(formatTrialRemaining(2 * 86_400_000 + 60_000)).toBe("2d left");
    expect(formatTrialRemaining(86_400_000)).toBe("1d left");
  });

  it("shows hours once under a day but at least an hour remains", () => {
    expect(formatTrialRemaining(86_400_000 - 1)).toBe("23h left");
    expect(formatTrialRemaining(3_600_000)).toBe("1h left");
  });

  it("shows minutes once under an hour but at least a minute remains", () => {
    expect(formatTrialRemaining(3_600_000 - 1)).toBe("59m left");
    expect(formatTrialRemaining(60_000)).toBe("1m left");
  });

  it("shows <1m under a minute", () => {
    expect(formatTrialRemaining(59_999)).toBe("<1m left");
    expect(formatTrialRemaining(0)).toBe("<1m left");
  });
});

describe("deriveSubscriptionState", () => {
  const now = Date.parse("2026-01-05T00:00:00.000Z");

  it("is active whenever the subscription status says so, regardless of session", () => {
    expect(deriveSubscriptionState("active", null, now)).toEqual({ status: "active" });
    expect(deriveSubscriptionState("trialing", "2020-01-01T00:00:00.000Z", now)).toEqual({
      status: "active"
    });
  });

  it("is trial while the account is inside its trial window and unpaid", () => {
    const trialEnd = new Date(now + 1_000).toISOString();
    const state = deriveSubscriptionState(null, trialEnd, now);
    expect(state.status).toBe("trial");
  });

  it("is inactive once the trial window has passed and there is no paid status", () => {
    const trialEnd = new Date(now - 1_000).toISOString();
    expect(deriveSubscriptionState(null, trialEnd, now)).toEqual({ status: "inactive" });
  });

  it("is inactive with no session and no paid status", () => {
    expect(deriveSubscriptionState(null, null, now)).toEqual({ status: "inactive" });
  });
});

describe("nextTrialTickMs", () => {
  it("ticks slowly once the trial is over", () => {
    expect(nextTrialTickMs(0)).toBe(60_000);
    expect(nextTrialTickMs(-1)).toBe(60_000);
  });

  it("ticks every 30s while more than an hour remains", () => {
    expect(nextTrialTickMs(3_600_001)).toBe(30_000);
  });

  it("ticks every second at or under an hour remaining", () => {
    expect(nextTrialTickMs(3_600_000)).toBe(1_000);
    expect(nextTrialTickMs(1)).toBe(1_000);
  });
});
