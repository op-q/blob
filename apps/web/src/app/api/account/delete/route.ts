import { createClient, type SupabaseClient } from "@supabase/supabase-js";

import { teardownStripeBilling } from "../../../../lib/server/billing-teardown";
import { getStripeClient } from "../../../../lib/server/stripe";

export const runtime = "nodejs";

const EMAIL_OTP_TYPES = ["email", "signup"] as const;
const OTP_PATTERN = /^\d{6}$/;

let supabaseUserClient: SupabaseClient | null = null;
let supabaseAdminClient: SupabaseClient | null = null;

export async function POST(request: Request) {
  const accessToken = bearerToken(request.headers.get("authorization"));

  if (!accessToken) {
    return jsonError("Sign in again before deleting this account.", 401);
  }

  const body = await request.json().catch(() => null);
  const email = normalizeEmail(recordValue(body, "email"));
  const code = stringValue(recordValue(body, "code"));

  if (!email) {
    return jsonError("Email is required.", 400);
  }

  if (!code || !OTP_PATTERN.test(code)) {
    return jsonError("Enter the 6-digit code.", 400);
  }

  try {
    const userClient = getSupabaseUserClient();
    const { data: currentUserData, error: currentUserError } =
      await userClient.auth.getUser(accessToken);

    if (currentUserError || !currentUserData.user) {
      return jsonError("Sign in again before deleting this account.", 401);
    }

    const currentUser = currentUserData.user;
    const currentEmail = normalizeEmail(currentUser.email);

    if (!currentEmail || currentEmail !== email) {
      return jsonError("That code must be requested for the signed-in email.", 403);
    }

    const adminClient = getSupabaseAdminClient();
    const verifiedToken = await verifyEmailCode(email, code);
    const { data: verifiedUserData, error: verifiedUserError } =
      await userClient.auth.getUser(verifiedToken);

    if (verifiedUserError || !verifiedUserData.user) {
      return jsonError("Could not verify that code right now.", 401);
    }

    if (verifiedUserData.user.id !== currentUser.id) {
      return jsonError("That code does not match the signed-in account.", 403);
    }

    // Stripe must be cleaned up while the account still exists: an active
    // subscription would otherwise keep charging a customer with no account.
    // Deleting now forfeits any remaining paid time — no refund (see /terms).
    const { data: profile, error: profileError } = await adminClient
      .from("profiles")
      .select("stripe_customer_id, subscription_id")
      .eq("id", currentUser.id)
      .maybeSingle();

    if (profileError) {
      return jsonError("Could not check billing for this account. Try again.", 502);
    }

    const stripeCustomerId = (profile?.stripe_customer_id as string | null) ?? null;
    const subscriptionId = (profile?.subscription_id as string | null) ?? null;

    if (stripeCustomerId || subscriptionId) {
      try {
        await teardownStripeBilling(getStripeClient(), { stripeCustomerId, subscriptionId });
      } catch {
        return jsonError("Could not end the subscription. Nothing was deleted — try again.", 502);
      }
    }

    const { error: deleteError } = await adminClient.auth.admin.deleteUser(currentUser.id);

    if (deleteError) {
      return jsonError(deleteError.message, 502);
    }

    return Response.json({ ok: true });
  } catch (error) {
    return jsonError(error instanceof Error ? error.message : "Could not delete this account.", 500);
  }
}

async function verifyEmailCode(email: string, code: string) {
  let lastMessage = "";

  for (const type of EMAIL_OTP_TYPES) {
    try {
      const data = await supabaseAuthRequest("/auth/v1/verify", {
        email,
        token: code,
        type
      });

      if (typeof data.access_token !== "string") {
        throw new Error("Supabase verify response did not include a session.");
      }

      return data.access_token;
    } catch (error) {
      lastMessage = error instanceof Error ? error.message : "Could not verify that code.";
    }
  }

  throw new Error(mapVerifyCodeError(lastMessage));
}

async function supabaseAuthRequest(path: string, payload: Record<string, unknown>) {
  const url = requireSupabaseUrl();
  const key = requireSupabasePublishableKey();
  const response = await fetch(`${url}${path}`, {
    body: JSON.stringify(payload),
    headers: {
      apikey: key,
      Authorization: `Bearer ${key}`,
      "Content-Type": "application/json"
    },
    method: "POST"
  });
  const text = await response.text();
  const data = parseJsonObject(text);

  if (!response.ok) {
    throw new Error(errorMessageFromPayload(data, response.status));
  }

  return data;
}

function getSupabaseUserClient() {
  if (supabaseUserClient) {
    return supabaseUserClient;
  }

  supabaseUserClient = createClient(requireSupabaseUrl(), requireSupabasePublishableKey(), {
    auth: {
      persistSession: false
    }
  });

  return supabaseUserClient;
}

function getSupabaseAdminClient() {
  if (supabaseAdminClient) {
    return supabaseAdminClient;
  }

  const serviceRoleKey = process.env.SUPABASE_SERVICE_ROLE_KEY;

  if (!serviceRoleKey) {
    throw new Error("Account deletion is not configured yet.");
  }

  supabaseAdminClient = createClient(requireSupabaseUrl(), serviceRoleKey, {
    auth: {
      persistSession: false
    }
  });

  return supabaseAdminClient;
}

function bearerToken(value: string | null) {
  if (!value?.startsWith("Bearer ")) {
    return null;
  }

  return value.slice("Bearer ".length).trim() || null;
}

function requireSupabaseUrl() {
  const url = process.env.SUPABASE_URL ?? process.env.NEXT_PUBLIC_SUPABASE_URL;

  if (!url) {
    throw new Error("Set NEXT_PUBLIC_SUPABASE_URL.");
  }

  return url.replace(/\/$/, "");
}

function requireSupabasePublishableKey() {
  const key =
    process.env.SUPABASE_PUBLISHABLE_KEY ??
    process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ??
    process.env.SUPABASE_ANON_KEY ??
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

  if (!key) {
    throw new Error("Set NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY.");
  }

  return key;
}

function normalizeEmail(value: unknown) {
  return stringValue(value)?.toLowerCase() ?? "";
}

function recordValue(value: unknown, key: string) {
  return value && typeof value === "object" ? (value as Record<string, unknown>)[key] : null;
}

function parseJsonObject(text: string) {
  if (!text) {
    return {};
  }

  try {
    const value = JSON.parse(text);
    return value && typeof value === "object" ? (value as Record<string, unknown>) : {};
  } catch {
    return {};
  }
}

function errorMessageFromPayload(payload: Record<string, unknown>, status: number) {
  const message =
    stringValue(payload.msg) ??
    stringValue(payload.message) ??
    stringValue(payload.error_description) ??
    stringValue(payload.error);

  return message ?? `Supabase auth request failed with status ${status}.`;
}

function stringValue(value: unknown) {
  return typeof value === "string" && value.trim() ? value.trim() : null;
}

function jsonError(message: string, status: number) {
  return Response.json({ error: message }, { status });
}

function mapVerifyCodeError(message: string) {
  const normalized = message.toLowerCase();

  if (normalized.includes("expired")) {
    return "That code expired. Request a new one.";
  }

  if (normalized.includes("invalid") || normalized.includes("token")) {
    return "That code did not work. Check the digits and try again.";
  }

  if (normalized.includes("rate limit")) {
    return "Please wait a moment before trying again.";
  }

  return "Could not verify that code right now. Please try again.";
}
