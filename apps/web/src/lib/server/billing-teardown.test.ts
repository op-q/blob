import {
  isAlreadyGoneError,
  teardownStripeBilling,
  type BillingTeardownStripe
} from "./billing-teardown";

function fakeStripe(overrides?: {
  cancel?: (id: string) => Promise<unknown>;
  del?: (id: string) => Promise<unknown>;
}) {
  const calls: string[] = [];

  const stripe: BillingTeardownStripe = {
    subscriptions: {
      cancel: async (id) => {
        calls.push(`cancel:${id}`);
        return overrides?.cancel ? overrides.cancel(id) : undefined;
      }
    },
    customers: {
      del: async (id) => {
        calls.push(`del:${id}`);
        return overrides?.del ? overrides.del(id) : undefined;
      }
    }
  };

  return { stripe, calls };
}

describe("teardownStripeBilling", () => {
  it("cancels the subscription before deleting the customer", async () => {
    const { stripe, calls } = fakeStripe();

    await teardownStripeBilling(stripe, {
      stripeCustomerId: "cus_1",
      subscriptionId: "sub_1"
    });

    expect(calls).toEqual(["cancel:sub_1", "del:cus_1"]);
  });

  it("skips Stripe calls when the profile has no billing ids", async () => {
    const { stripe, calls } = fakeStripe();

    await teardownStripeBilling(stripe, { stripeCustomerId: null, subscriptionId: null });

    expect(calls).toEqual([]);
  });

  it("treats objects Stripe no longer knows about as already cleaned up", async () => {
    const { stripe, calls } = fakeStripe({
      cancel: async () => {
        throw Object.assign(new Error("No such subscription: 'sub_1'"), {
          code: "resource_missing"
        });
      },
      del: async () => {
        throw new Error("No such customer: 'cus_1'");
      }
    });

    await expect(
      teardownStripeBilling(stripe, { stripeCustomerId: "cus_1", subscriptionId: "sub_1" })
    ).resolves.toBeUndefined();

    expect(calls).toEqual(["cancel:sub_1", "del:cus_1"]);
  });

  it("rethrows real Stripe failures so the account is not deleted", async () => {
    const { stripe, calls } = fakeStripe({
      cancel: async () => {
        throw new Error("Invalid API key provided.");
      }
    });

    await expect(
      teardownStripeBilling(stripe, { stripeCustomerId: "cus_1", subscriptionId: "sub_1" })
    ).rejects.toThrow("Invalid API key");

    expect(calls).toEqual(["cancel:sub_1"]);
  });
});

describe("isAlreadyGoneError", () => {
  it("matches resource_missing codes and gone-style messages", () => {
    expect(isAlreadyGoneError({ code: "resource_missing" })).toBe(true);
    expect(isAlreadyGoneError(new Error("No such customer: 'cus_9'"))).toBe(true);
    expect(isAlreadyGoneError(new Error("This subscription has been canceled."))).toBe(true);
  });

  it("does not match unrelated failures", () => {
    expect(isAlreadyGoneError(new Error("Invalid API key provided."))).toBe(false);
    expect(isAlreadyGoneError(null)).toBe(false);
  });
});
