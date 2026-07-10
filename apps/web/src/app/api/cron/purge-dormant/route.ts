export const runtime = "nodejs";

import { NextResponse } from "next/server";

import { teardownStripeBilling } from "../../../../lib/server/billing-teardown";
import { dormancyAction, purgeDateMs, type DormancyRow } from "../../../../lib/server/dormancy";
import { dormancyTemplateAlias, sendPostmarkTemplateEmail } from "../../../../lib/server/postmark";
import { getStripeClient } from "../../../../lib/server/stripe";
import { getSupabaseAdminClient } from "../../../../lib/server/supabase-admin";

// Dormant-account worker behind the /terms retention promise: warn by email
// after ~11 months lapsed, delete after 12 (Stripe first, auth user last —
// same ordering as /api/account/delete). Triggered by pg_cron via
// net.http_post with the CLEANUP_CRON_SECRET bearer; see
// docs/services/postmark.md for setup. Small batches, safe to re-run.

const BATCH_LIMIT = 25;

type CandidateRow = {
  user_id: string;
  role: string | null;
  trial_ends_at: string | null;
  dormancy_warned_at: string | null;
  profiles: {
    subscription_status: string | null;
    current_period_end: string | null;
    stripe_customer_id: string | null;
    subscription_id: string | null;
  } | null;
};

export async function POST(request: Request) {
  const secret = process.env.CLEANUP_CRON_SECRET;

  if (!secret || request.headers.get("authorization") !== `Bearer ${secret}`) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  const admin = getSupabaseAdminClient();
  const now = Date.now();

  // Coarse SQL cut (trial ended before the warning window opened), exact
  // decision in dormancyAction — which also rules out active subscribers,
  // bypass roles, and accounts whose paid period ended more recently.
  const cutoffIso = new Date(now - 335 * 24 * 60 * 60 * 1000).toISOString();

  const { data: candidates, error: candidatesError } = await admin
    .from("account_access")
    .select(
      "user_id, role, trial_ends_at, dormancy_warned_at, profiles(subscription_status, current_period_end, stripe_customer_id, subscription_id)"
    )
    .lte("trial_ends_at", cutoffIso)
    .limit(BATCH_LIMIT);

  if (candidatesError) {
    return NextResponse.json({ error: candidatesError.message }, { status: 500 });
  }

  let warned = 0;
  let purged = 0;
  const errors: string[] = [];

  for (const candidate of (candidates ?? []) as unknown as CandidateRow[]) {
    const dormancy: DormancyRow = {
      role: candidate.role,
      subscriptionStatus: candidate.profiles?.subscription_status ?? null,
      trialEndsAt: candidate.trial_ends_at,
      currentPeriodEnd: candidate.profiles?.current_period_end ?? null,
      dormancyWarnedAt: candidate.dormancy_warned_at
    };

    try {
      const action = dormancyAction(dormancy, now);

      if (action === "warn") {
        await warnUser(admin, candidate.user_id, dormancy, now);
        warned += 1;
      } else if (action === "purge") {
        await purgeUser(admin, candidate);
        purged += 1;
      }
    } catch (error) {
      errors.push(
        `${candidate.user_id}: ${error instanceof Error ? error.message : String(error)}`
      );
    }
  }

  return NextResponse.json({
    ok: errors.length === 0,
    checked: candidates?.length ?? 0,
    warned,
    purged,
    errors
  });
}

async function warnUser(
  admin: ReturnType<typeof getSupabaseAdminClient>,
  userId: string,
  dormancy: DormancyRow,
  now: number
) {
  const { data: userData, error: userError } = await admin.auth.admin.getUserById(userId);

  if (userError || !userData.user?.email) {
    throw new Error(userError?.message ?? "No email on the auth user.");
  }

  const purgeAt = purgeDateMs(dormancy);
  const deleteDate = new Date(Math.max(purgeAt ?? now, now + 30 * 24 * 60 * 60 * 1000))
    .toISOString()
    .slice(0, 10);

  // Send first, mark after: a failed mark means one extra warning later,
  // while the opposite order could purge someone who was never warned.
  await sendPostmarkTemplateEmail({
    to: userData.user.email,
    templateAlias: dormancyTemplateAlias(),
    templateModel: {
      delete_date: deleteDate,
      action_url: "https://blob.ponchii.com"
    }
  });

  const { error: markError } = await admin
    .from("account_access")
    .update({ dormancy_warned_at: new Date(now).toISOString() })
    .eq("user_id", userId);

  if (markError) {
    throw new Error(`Warned but could not record it: ${markError.message}`);
  }
}

async function purgeUser(
  admin: ReturnType<typeof getSupabaseAdminClient>,
  candidate: CandidateRow
) {
  const stripeCustomerId = candidate.profiles?.stripe_customer_id ?? null;
  const subscriptionId = candidate.profiles?.subscription_id ?? null;

  if (stripeCustomerId || subscriptionId) {
    await teardownStripeBilling(getStripeClient(), { stripeCustomerId, subscriptionId });
  }

  const { error: deleteError } = await admin.auth.admin.deleteUser(candidate.user_id);

  if (deleteError) {
    throw new Error(deleteError.message);
  }
}
