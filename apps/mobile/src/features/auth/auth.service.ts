import { supabase, supabasePublishableKey, supabaseUrl } from "../../lib/supabase";

export const OTP_LENGTH = 6;

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const EMAIL_OTP_TYPES = ["email", "signup"] as const;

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

export async function sendEmailCode(email: string) {
  const normalizedEmail = normalizeEmail(email);
  const emailError = validateEmail(normalizedEmail);

  if (emailError) {
    throw new Error(emailError);
  }

  try {
    await supabaseAuthRequest("/auth/v1/otp", {
      email: normalizedEmail,
      create_user: true
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : "Could not send a code.";
    throw new Error(mapSendCodeError(message));
  }

  return {
    cooldownSeconds: 60
  };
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

      return sessionData;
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
    throw new Error("Set EXPO_PUBLIC_SUPABASE_URL.");
  }

  return supabaseUrl.replace(/\/$/, "");
}

function requireSupabaseKey() {
  if (!supabasePublishableKey) {
    throw new Error("Set EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY.");
  }

  return supabasePublishableKey;
}

function requireSupabaseClient() {
  if (!supabase) {
    throw new Error("Set EXPO_PUBLIC_SUPABASE_URL and EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY.");
  }

  return supabase;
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

  if (normalized.includes("expired") || normalized.includes("invalid")) {
    return "Invalid or expired code";
  }

  if (normalized.includes("error confirming user")) {
    return "Supabase could not confirm the user. Check auth/profile database triggers.";
  }

  return "Could not verify that code right now. Please try again.";
}
