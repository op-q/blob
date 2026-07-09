export const runtime = "nodejs";

import { NextResponse } from "next/server";
import type Stripe from "stripe";

import { getStripeClient, requireStripeWebhookSecret } from "../../../../lib/server/stripe";
import { getSupabaseAdminClient } from "../../../../lib/server/supabase-admin";

const HANDLED_EVENT_TYPES = new Set([
  "customer.subscription.created",
  "customer.subscription.updated",
  "customer.subscription.deleted"
]);

export async function POST(request: Request) {
  const stripe = getStripeClient();
  const raw = await request.text();
  const signature = request.headers.get("stripe-signature");

  if (!signature) {
    return NextResponse.json({ error: "Missing stripe-signature header." }, { status: 400 });
  }

  let event: Stripe.Event;

  try {
    event = stripe.webhooks.constructEvent(raw, signature, requireStripeWebhookSecret());
  } catch (error) {
    const message = error instanceof Error ? error.message : "Invalid signature.";
    return NextResponse.json({ error: `Webhook error: ${message}` }, { status: 400 });
  }

  const admin = getSupabaseAdminClient();

  const { data: existing } = await admin
    .from("stripe_webhook_events")
    .select("id")
    .eq("id", event.id)
    .maybeSingle();

  if (existing) {
    return NextResponse.json({ received: true, duplicate: true });
  }

  const { error: insertError } = await admin
    .from("stripe_webhook_events")
    .insert({ id: event.id, event_type: event.type });

  if (insertError) {
    return NextResponse.json({ error: insertError.message }, { status: 500 });
  }

  if (HANDLED_EVENT_TYPES.has(event.type)) {
    const subscription = event.data.object as Stripe.Subscription;
    const userId = subscription.metadata?.supabase_user_id;

    if (userId) {
      const { error: updateError } = await admin
        .from("profiles")
        .update({
          subscription_status: subscription.status,
          subscription_id: subscription.id,
          current_period_end: subscriptionPeriodEndIso(subscription)
        })
        .eq("id", userId);

      if (updateError) {
        return NextResponse.json({ error: updateError.message }, { status: 500 });
      }
    }
  }

  return NextResponse.json({ received: true });
}

function subscriptionPeriodEndIso(subscription: Stripe.Subscription) {
  const seconds = subscription.items.data[0]?.current_period_end;
  return typeof seconds === "number" ? new Date(seconds * 1000).toISOString() : null;
}
