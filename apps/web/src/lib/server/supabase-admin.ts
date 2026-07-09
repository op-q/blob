import { createClient, type SupabaseClient } from "@supabase/supabase-js";

export class AuthError extends Error {}

let adminClient: SupabaseClient | null = null;
let userClient: SupabaseClient | null = null;

export function getSupabaseAdminClient(): SupabaseClient {
  if (adminClient) {
    return adminClient;
  }

  const serviceRoleKey = process.env.SUPABASE_SERVICE_ROLE_KEY;

  if (!serviceRoleKey) {
    throw new Error("Set SUPABASE_SERVICE_ROLE_KEY.");
  }

  adminClient = createClient(requireSupabaseUrl(), serviceRoleKey, {
    auth: { persistSession: false }
  });

  return adminClient;
}

function getSupabaseUserClient(): SupabaseClient {
  if (userClient) {
    return userClient;
  }

  userClient = createClient(requireSupabaseUrl(), requireSupabasePublishableKey(), {
    auth: { persistSession: false }
  });

  return userClient;
}

export type AuthenticatedUser = { id: string; email: string | null };

export async function requireAuthenticatedUser(request: Request): Promise<AuthenticatedUser> {
  const accessToken = bearerToken(request.headers.get("authorization"));

  if (!accessToken) {
    throw new AuthError("Sign in again.");
  }

  const client = getSupabaseUserClient();
  const { data, error } = await client.auth.getUser(accessToken);

  if (error || !data.user) {
    throw new AuthError("Sign in again.");
  }

  return { id: data.user.id, email: data.user.email ?? null };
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
