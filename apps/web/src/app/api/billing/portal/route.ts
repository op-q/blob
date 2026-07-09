export const runtime = "nodejs";

import { NextRequest, NextResponse } from "next/server";

import { errorResponse, jsonError } from "../../../../lib/server/http";
import { getStripeClient } from "../../../../lib/server/stripe";
import { getSupabaseAdminClient, requireAuthenticatedUser } from "../../../../lib/server/supabase-admin";

type Body = { returnPath?: string };

function returnUrl(request: NextRequest, returnPath?: string) {
  const safePath =
    typeof returnPath === "string" && returnPath.startsWith("/") && !returnPath.startsWith("//")
      ? returnPath
      : "/";

  return new URL(safePath, request.nextUrl.origin).toString();
}

export async function POST(request: NextRequest) {
  try {
    const user = await requireAuthenticatedUser(request);
    const body = (await request.json().catch(() => ({}))) as Body;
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

    const customerId = (profile?.stripe_customer_id as string | null) ?? null;

    if (!customerId) {
      return jsonError("No billing account yet — subscribe first.", 404);
    }

    const session = await stripe.billingPortal.sessions.create({
      customer: customerId,
      return_url: returnUrl(request, body.returnPath)
    });

    return NextResponse.json({ url: session.url });
  } catch (error) {
    return errorResponse(error);
  }
}
