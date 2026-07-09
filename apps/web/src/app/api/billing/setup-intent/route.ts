export const runtime = "nodejs";

import { NextResponse } from "next/server";

import { errorResponse, jsonError } from "../../../../lib/server/http";
import { getStripeClient } from "../../../../lib/server/stripe";
import { getSupabaseAdminClient, requireAuthenticatedUser } from "../../../../lib/server/supabase-admin";

export async function POST(request: Request) {
  try {
    const user = await requireAuthenticatedUser(request);
    const stripe = getStripeClient();
    const admin = getSupabaseAdminClient();

    const { data: profile, error: profileError } = await admin
      .from("profiles")
      .select("stripe_customer_id")
      .eq("id", user.id)
      .maybeSingle();

    if (profileError) {
      return jsonError(profileError.message, 500);
    }

    let customerId = (profile?.stripe_customer_id as string | null) ?? null;

    if (!customerId) {
      const customer = await stripe.customers.create({
        email: user.email ?? undefined,
        metadata: { supabase_user_id: user.id }
      });
      customerId = customer.id;

      const { error: updateError } = await admin
        .from("profiles")
        .update({ stripe_customer_id: customerId })
        .eq("id", user.id);

      if (updateError) {
        return jsonError(updateError.message, 500);
      }
    }

    const setupIntent = await stripe.setupIntents.create({
      customer: customerId,
      usage: "off_session",
      payment_method_types: ["card"],
      metadata: { supabase_user_id: user.id }
    });

    if (!setupIntent.client_secret) {
      return jsonError("Stripe did not return a setup client secret.", 500);
    }

    return NextResponse.json({ clientSecret: setupIntent.client_secret });
  } catch (error) {
    return errorResponse(error);
  }
}
