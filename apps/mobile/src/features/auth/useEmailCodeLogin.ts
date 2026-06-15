import { useCallback, useEffect, useState } from "react";

import { hasSupabaseConfig } from "../../lib/supabase";
import {
  createEmptyCodeDigits,
  normalizeEmail,
  sendEmailCode,
  validateCode,
  validateEmail,
  verifyEmailCode
} from "./auth.service";

type AuthStep = "email" | "code";

export type EmailCodeLoginState = {
  authError: string | null;
  authStep: AuthStep;
  codeCooldown: number;
  codeDigits: string[];
  email: string;
  hasSupabaseConfig: boolean;
  isSubmitting: boolean;
  onBack: () => void;
  onChangeCodeDigits: (digits: string[]) => void;
  onChangeEmail: (value: string) => void;
  onResend: () => Promise<void>;
  onSubmit: () => Promise<void>;
};

export function useEmailCodeLogin(sessionEmail?: string | null): EmailCodeLoginState {
  const [email, setEmail] = useState("");
  const [authStep, setAuthStep] = useState<AuthStep>("email");
  const [codeDigits, setCodeDigits] = useState(createEmptyCodeDigits);
  const [codeCooldown, setCodeCooldown] = useState(0);
  const [authError, setAuthError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (!sessionEmail) {
      return;
    }

    setEmail(sessionEmail);
    setAuthError(null);
    setAuthStep("email");
    setCodeDigits(createEmptyCodeDigits());
    setCodeCooldown(0);
  }, [sessionEmail]);

  useEffect(() => {
    if (codeCooldown <= 0) {
      return;
    }

    const timer = setInterval(() => {
      setCodeCooldown((current) => Math.max(0, current - 1));
    }, 1000);

    return () => clearInterval(timer);
  }, [codeCooldown]);

  const startEmailCode = useCallback(async () => {
    const nextEmail = email.trim();
    const emailError = validateEmail(nextEmail);

    if (emailError) {
      setAuthError(emailError);
      return;
    }

    if (!hasSupabaseConfig) {
      setAuthError("Set EXPO_PUBLIC_SUPABASE_URL and EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY.");
      return;
    }

    setAuthError(null);
    setIsSubmitting(true);

    try {
      const { cooldownSeconds } = await sendEmailCode(nextEmail);
      setEmail(normalizeEmail(nextEmail));
      setCodeDigits(createEmptyCodeDigits());
      setCodeCooldown(cooldownSeconds);
      setAuthStep("code");
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : "Could not send a code right now.");
    } finally {
      setIsSubmitting(false);
    }
  }, [email]);

  const verifyCode = useCallback(async () => {
    const nextEmail = email.trim();
    const code = codeDigits.join("");
    const emailError = validateEmail(nextEmail);
    const codeError = validateCode(code);

    if (emailError || codeError) {
      setAuthError(emailError ?? codeError);
      return;
    }

    if (!hasSupabaseConfig) {
      setAuthError("Set EXPO_PUBLIC_SUPABASE_URL and EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY.");
      return;
    }

    setAuthError(null);
    setIsSubmitting(true);

    try {
      await verifyEmailCode(nextEmail, code);
    } catch (error) {
      setCodeDigits(createEmptyCodeDigits());
      setAuthError(error instanceof Error ? error.message : "Could not verify that code right now.");
    } finally {
      setIsSubmitting(false);
    }
  }, [codeDigits, email]);

  const resendCode = useCallback(async () => {
    if (codeCooldown > 0 || isSubmitting) {
      return;
    }

    await startEmailCode();
  }, [codeCooldown, isSubmitting, startEmailCode]);

  const backToEmail = useCallback(() => {
    setAuthError(null);
    setAuthStep("email");
  }, []);

  return {
    authError,
    authStep,
    codeCooldown,
    codeDigits,
    email,
    hasSupabaseConfig,
    isSubmitting,
    onBack: backToEmail,
    onChangeCodeDigits: setCodeDigits,
    onChangeEmail: setEmail,
    onResend: resendCode,
    onSubmit: authStep === "email" ? startEmailCode : verifyCode
  };
}
