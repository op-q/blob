export const runtime = "nodejs";

import { NextResponse } from "next/server";
import type Stripe from "stripe";

import { errorResponse, jsonError } from "../../../../lib/server/http";
import { getStripeClient, requireStripePriceId } from "../../../../lib/server/stripe";
import { getSupabaseAdminClient, requireAuthenticatedUser } from "../../../../lib/server/supabase-admin";
import { stripeTrialEndSeconds } from "../../../../lib/subscription";

type Body = { setupIntentId?: string };

const ENTITLED_STATUSES = new Set(["active", "trialing"]);

export async function POST(request: Request) {
  try {
    const user = await requireAuthenticatedUser(request);
    const body = (await request.json().catch(() => ({}))) as Body;
    const setupIntentId =
      typeof body.setupIntentId === "string" ? body.setupIntentId.trim() : "";

    if (!setupIntentId) {
      return jsonError("Missing setupIntentId.", 400);
    }

    const stripe = getStripeClient();
    const admin = getSupabaseAdminClient();

    const { data: profile, error: profileError } = await admin
      .from("profiles")
      .select("stripe_customer_id, subscription_status")
      .eq("id", user.id)
      .maybeSingle();

    if (profileError) {
      return jsonError(profileError.message, 500);
    }

    const customerId = (profile?.stripe_customer_id as string | null) ?? null;

    if (!customerId) {
      return jsonError("Start card setup before subscribing.", 422);
    }

    if (ENTITLED_STATUSES.has((profile?.subscription_status as string | null) ?? "")) {
      return NextResponse.json({ status: profile?.subscription_status });
    }

    const setupIntent = await stripe.setupIntents.retrieve(setupIntentId, {
      expand: ["payment_method"]
    });

    const setupCustomerId =
      typeof setupIntent.customer === "string" ? setupIntent.customer : setupIntent.customer?.id;

    if (setupIntent.metadata?.supabase_user_id !== user.id || setupCustomerId !== customerId) {
      return jsonError("This card setup does not belong to this account.", 403);
    }

    if (setupIntent.status !== "succeeded") {
      return jsonError("Card setup has not finished yet.", 422);
    }

    const paymentMethod = setupIntent.payment_method;
    const paymentMethodId = typeof paymentMethod === "string" ? paymentMethod : paymentMethod?.id;

    if (!paymentMethodId) {
      return jsonError("Stripe did not return a saved card.", 500);
    }

    await stripe.customers.update(customerId, {
      invoice_settings: { default_payment_method: paymentMethodId }
    });

    // Subscribing early keeps the free days: while account_access.trial_ends_at
    // is still ahead, the subscription starts as `trialing` and the card is
    // charged only when the free window closes. Past (or missing) window means
    // no trial_end and Stripe charges immediately.
    const { data: access, error: accessError } = await admin
      .from("account_access")
      .select("trial_ends_at")
      .eq("user_id", user.id)
      .maybeSingle();

    if (accessError) {
      return jsonError(accessError.message, 500);
    }

    const trialEnd = stripeTrialEndSeconds(
      (access?.trial_ends_at as string | null) ?? null,
      Date.now()
    );

    const subscription = await stripe.subscriptions.create({
      customer: customerId,
      items: [{ price: requireStripePriceId() }],
      default_payment_method: paymentMethodId,
      metadata: { supabase_user_id: user.id },
      ...(trialEnd !== null ? { trial_end: trialEnd } : {})
    });

    const { error: updateError } = await admin
      .from("profiles")
      .update({
        subscription_status: subscription.status,
        subscription_id: subscription.id,
        current_period_end: subscriptionPeriodEndIso(subscription)
      })
      .eq("id", user.id);

    if (updateError) {
      return jsonError(updateError.message, 500);
    }

    return NextResponse.json({ status: subscription.status });
  } catch (error) {
    return errorResponse(error);
  }
}

function subscriptionPeriodEndIso(subscription: Stripe.Subscription) {
  const seconds = subscription.items.data[0]?.current_period_end;
  return typeof seconds === "number" ? new Date(seconds * 1000).toISOString() : null;
}
