export type BillingTeardownStripe = {
  subscriptions: { cancel: (id: string) => Promise<unknown> };
  customers: { del: (id: string) => Promise<unknown> };
};

export type BillingTeardownProfile = {
  stripeCustomerId: string | null;
  subscriptionId: string | null;
};

// Deleting an account forfeits remaining paid time: the subscription is
// canceled now (no refund — see /terms) and the Stripe customer is removed
// before the auth user, so a failed Stripe call leaves the account intact
// for a retry. Objects Stripe no longer knows about count as already done.
export async function teardownStripeBilling(
  stripe: BillingTeardownStripe,
  profile: BillingTeardownProfile
): Promise<void> {
  if (profile.subscriptionId) {
    await ignoreAlreadyGone(() => stripe.subscriptions.cancel(profile.subscriptionId as string));
  }

  if (profile.stripeCustomerId) {
    await ignoreAlreadyGone(() => stripe.customers.del(profile.stripeCustomerId as string));
  }
}

async function ignoreAlreadyGone(action: () => Promise<unknown>) {
  try {
    await action();
  } catch (error) {
    if (!isAlreadyGoneError(error)) {
      throw error;
    }
  }
}

export function isAlreadyGoneError(error: unknown): boolean {
  const record = error && typeof error === "object" ? (error as Record<string, unknown>) : null;

  if (record?.code === "resource_missing") {
    return true;
  }

  const message =
    record && typeof record.message === "string" ? record.message.toLowerCase() : "";

  return (
    message.includes("no such") ||
    message.includes("already been deleted") ||
    message.includes("already canceled") ||
    message.includes("subscription has been canceled")
  );
}
