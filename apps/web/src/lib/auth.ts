import { createClient, type Session, type SupabaseClient } from "@supabase/supabase-js";

export const OTP_LENGTH = 6;

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const EMAIL_OTP_TYPES = ["email", "signup"] as const;

let supabaseClient: SupabaseClient | null | undefined;

export const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
export const supabasePublishableKey =
  process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ??
  process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

export const hasSupabaseConfig = Boolean(supabaseUrl && supabasePublishableKey);

export function getSupabaseClient() {
  if (supabaseClient !== undefined) {
    return supabaseClient;
  }

  supabaseClient = hasSupabaseConfig
    ? createClient(supabaseUrl as string, supabasePublishableKey as string, {
        auth: {
          autoRefreshToken: true,
          detectSessionInUrl: false,
          flowType: "implicit",
          persistSession: true
        }
      })
    : null;

  return supabaseClient;
}

export function createEmptyCodeDigits() {
  return Array.from({ length: OTP_LENGTH }, () => "");
}

export function normalizeEmail(value: unknown) {
  return String(value ?? "").trim().toLowerCase();
}

export function validateEmail(value: unknown) {
  const email = normalizeEmail(value);

  if (!email) return "Email is required";
  if (!EMAIL_PATTERN.test(email)) return "Enter a valid email address";

  return null;
}

export function validateCode(value: unknown) {
  const code = String(value ?? "").trim();

  if (!new RegExp(`^\\d{${OTP_LENGTH}}$`).test(code)) {
    return `Enter the ${OTP_LENGTH}-digit code`;
  }

  return null;
}

export async function getCurrentSession(): Promise<Session | null> {
  const client = getSupabaseClient();

  if (!client) {
    return null;
  }

  const { data, error } = await client.auth.getSession();

  if (error) {
    throw new Error(error.message);
  }

  return data.session;
}

type SendEmailCodeOptions = {
  createUser?: boolean;
};

export async function sendEmailCode(email: string, options: SendEmailCodeOptions = {}) {
  const normalizedEmail = normalizeEmail(email);
  const emailError = validateEmail(normalizedEmail);

  if (emailError) {
    throw new Error(emailError);
  }

  try {
    await supabaseAuthRequest("/auth/v1/otp", {
      create_user: options.createUser ?? true,
      email: normalizedEmail
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : "Could not send a code.";
    throw new Error(mapSendCodeError(message));
  }

  return {
    cooldownSeconds: 60
  };
}

export async function deleteAccountWithCode(email: string, code: string, accessToken: string) {
  const normalizedEmail = normalizeEmail(email);
  const emailError = validateEmail(normalizedEmail);
  const codeError = validateCode(code);

  if (emailError) {
    throw new Error(emailError);
  }

  if (codeError) {
    throw new Error(codeError);
  }

  if (!accessToken) {
    throw new Error("Sign in again before deleting this account.");
  }

  const response = await fetch("/api/account/delete", {
    body: JSON.stringify({
      code: String(code).trim(),
      email: normalizedEmail
    }),
    headers: {
      Authorization: `Bearer ${accessToken}`,
      "Content-Type": "application/json"
    },
    method: "POST"
  });
  const text = await response.text();
  const data = parseJsonObject(text);

  if (!response.ok) {
    throw new Error(errorMessageFromPayload(data, response.status));
  }
}

export async function verifyEmailCode(email: string, code: string) {
  const client = requireSupabaseClient();
  const normalizedEmail = normalizeEmail(email);
  const token = String(code).trim();
  const emailError = validateEmail(normalizedEmail);
  const codeError = validateCode(token);

  if (emailError) {
    throw new Error(emailError);
  }

  if (codeError) {
    throw new Error(codeError);
  }

  let lastMessage = "";

  for (const type of EMAIL_OTP_TYPES) {
    try {
      const data = await supabaseAuthRequest("/auth/v1/verify", {
        email: normalizedEmail,
        token,
        type
      });

      if (typeof data.access_token !== "string" || typeof data.refresh_token !== "string") {
        throw new Error("Supabase verify response did not include a session.");
      }

      const { data: sessionData, error } = await client.auth.setSession({
        access_token: data.access_token,
        refresh_token: data.refresh_token
      });

      if (error) {
        throw new Error(error.message);
      }

      return sessionData.session;
    } catch (error) {
      lastMessage = error instanceof Error ? error.message : "Could not verify that code.";
    }
  }

  throw new Error(mapVerifyCodeError(lastMessage));
}

export async function signOut() {
  const client = requireSupabaseClient();
  const { error } = await client.auth.signOut();

  if (error) {
    throw new Error(error.message);
  }
}

async function supabaseAuthRequest(path: string, payload: Record<string, unknown>) {
  const url = requireSupabaseUrl();
  const key = requireSupabaseKey();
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
  return typeof value === "string" && value.trim() ? value : null;
}

function requireSupabaseUrl() {
  if (!supabaseUrl) {
    throw new Error("Set NEXT_PUBLIC_SUPABASE_URL.");
  }

  return supabaseUrl.replace(/\/$/, "");
}

function requireSupabaseKey() {
  if (!supabasePublishableKey) {
    throw new Error("Set NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY.");
  }

  return supabasePublishableKey;
}

function requireSupabaseClient() {
  const client = getSupabaseClient();

  if (!client) {
    throw new Error("Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY.");
  }

  return client;
}

function mapSendCodeError(message: string) {
  const normalized = message.toLowerCase();

  if (normalized.includes("signup") && normalized.includes("not allowed")) {
    return "Email signups are disabled in Supabase Auth.";
  }

  if (normalized.includes("database error saving new user")) {
    return "Supabase could not create the auth user. Check the profile/signup database trigger.";
  }

  if (
    normalized.includes("captcha") ||
    normalized.includes("bot") ||
    normalized.includes("security token")
  ) {
    return "Supabase CAPTCHA is blocking this email code request.";
  }

  if (normalized.includes("security purposes") || normalized.includes("rate limit")) {
    return "Please wait a moment before requesting another code.";
  }

  if (normalized.includes("send") || normalized.includes("email") || normalized.includes("mail")) {
    return "Supabase could not send the code. Check Auth email settings or SMTP.";
  }

  return "Could not send a code right now. Please try again.";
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
