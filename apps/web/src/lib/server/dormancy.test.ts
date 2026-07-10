import {
  DORMANCY_MIN_NOTICE_MS,
  DORMANCY_PURGE_AFTER_MS,
  DORMANCY_WARN_AFTER_MS,
  dormancyAction,
  lapsedAtMs,
  purgeDateMs,
  type DormancyRow
} from "./dormancy";

const NOW = Date.parse("2026-07-10T12:00:00Z");

function row(overrides: Partial<DormancyRow>): DormancyRow {
  return {
    role: "user",
    subscriptionStatus: "inactive",
    trialEndsAt: null,
    currentPeriodEnd: null,
    dormancyWarnedAt: null,
    ...overrides
  };
}

function isoAgo(ms: number): string {
  return new Date(NOW - ms).toISOString();
}

describe("dormancyAction", () => {
  it("never touches entitled accounts", () => {
    const lapsedLongAgo = isoAgo(DORMANCY_PURGE_AFTER_MS * 2);

    expect(
      dormancyAction(row({ trialEndsAt: lapsedLongAgo, subscriptionStatus: "active" }), NOW)
    ).toBe("none");
    expect(dormancyAction(row({ trialEndsAt: lapsedLongAgo, role: "admin" }), NOW)).toBe("none");
    expect(dormancyAction(row({ trialEndsAt: lapsedLongAgo, role: "comped" }), NOW)).toBe("none");
  });

  it("skips accounts with no lapse reference at all", () => {
    expect(dormancyAction(row({}), NOW)).toBe("none");
  });

  it("leaves recently lapsed accounts asleep untouched", () => {
    expect(
      dormancyAction(row({ trialEndsAt: isoAgo(DORMANCY_WARN_AFTER_MS - 1) }), NOW)
    ).toBe("none");
  });

  it("warns once the warning window opens", () => {
    expect(dormancyAction(row({ trialEndsAt: isoAgo(DORMANCY_WARN_AFTER_MS) }), NOW)).toBe("warn");
  });

  it("measures the lapse from the latest entitlement end", () => {
    // Trial ended long ago but a paid period ended recently — not dormant yet.
    expect(
      dormancyAction(
        row({
          trialEndsAt: isoAgo(DORMANCY_PURGE_AFTER_MS * 2),
          currentPeriodEnd: isoAgo(30 * 24 * 60 * 60 * 1000)
        }),
        NOW
      )
    ).toBe("none");
  });

  it("does not purge before the 12-month mark even when warned", () => {
    expect(
      dormancyAction(
        row({
          trialEndsAt: isoAgo(DORMANCY_PURGE_AFTER_MS - 1),
          dormancyWarnedAt: isoAgo(DORMANCY_MIN_NOTICE_MS + 1)
        }),
        NOW
      )
    ).toBe("none");
  });

  it("purges after 12 months when the warning has stood 30 days", () => {
    expect(
      dormancyAction(
        row({
          trialEndsAt: isoAgo(DORMANCY_PURGE_AFTER_MS),
          dormancyWarnedAt: isoAgo(DORMANCY_MIN_NOTICE_MS)
        }),
        NOW
      )
    ).toBe("purge");
  });

  it("holds a late warning for the full 30-day notice before purging", () => {
    expect(
      dormancyAction(
        row({
          trialEndsAt: isoAgo(DORMANCY_PURGE_AFTER_MS + 10 * 24 * 60 * 60 * 1000),
          dormancyWarnedAt: isoAgo(DORMANCY_MIN_NOTICE_MS - 1)
        }),
        NOW
      )
    ).toBe("none");
  });

  it("re-warns instead of purging when the old warning predates this spell", () => {
    // Warned during an earlier dormancy, then the user resubscribed; that paid
    // period is the new lapse point and the stale warning must not count.
    expect(
      dormancyAction(
        row({
          trialEndsAt: isoAgo(DORMANCY_PURGE_AFTER_MS * 3),
          currentPeriodEnd: isoAgo(DORMANCY_PURGE_AFTER_MS),
          dormancyWarnedAt: isoAgo(DORMANCY_PURGE_AFTER_MS * 2)
        }),
        NOW
      )
    ).toBe("warn");
  });
});

describe("lapse helpers", () => {
  it("takes the latest of trial end and paid period end", () => {
    const older = isoAgo(200);
    const newer = isoAgo(100);

    expect(lapsedAtMs(row({ trialEndsAt: older, currentPeriodEnd: newer }))).toBe(NOW - 100);
    expect(lapsedAtMs(row({}))).toBeNull();
  });

  it("derives the purge date from the lapse point", () => {
    const lapsed = isoAgo(0);

    expect(purgeDateMs(row({ trialEndsAt: lapsed }))).toBe(NOW + DORMANCY_PURGE_AFTER_MS);
    expect(purgeDateMs(row({}))).toBeNull();
  });
});
