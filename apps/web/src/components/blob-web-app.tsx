"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import type { Session } from "@supabase/supabase-js";

import { AccountChip } from "./account-chip";
import { AuthPanel } from "./auth-panel";
import { BlobFace } from "./blob-face";
import { InvoiceList } from "./invoice-list";
import { LogoMark } from "./logo-mark";
import { PricingCard } from "./pricing-card";
import { PublicReference } from "./public-reference";
import {
  createEmptyCodeDigits,
  getCurrentSession,
  getSupabaseClient,
  hasSupabaseConfig,
  normalizeEmail,
  sendEmailCode,
  signOut,
  validateCode,
  validateEmail,
  verifyEmailCode
} from "../lib/auth";

type AuthStep = "email" | "code";

const invoices = [] as const;

export function BlobWebApp() {
  const [authError, setAuthError] = useState<string | null>(null);
  const [authStep, setAuthStep] = useState<AuthStep>("email");
  const [codeDigits, setCodeDigits] = useState(createEmptyCodeDigits);
  const [codeCooldown, setCodeCooldown] = useState(0);
  const [email, setEmail] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [session, setSession] = useState<Session | null>(null);

  const code = useMemo(() => codeDigits.join(""), [codeDigits]);
  const isSignedIn = Boolean(session);
  const sessionEmail = session?.user.email ?? null;

  useEffect(() => {
    let mounted = true;

    getCurrentSession()
      .then((currentSession) => {
        if (mounted) setSession(currentSession);
      })
      .catch((error) => {
        if (mounted) {
          setAuthError(error instanceof Error ? error.message : "Could not read session.");
        }
      });

    const client = getSupabaseClient();
    const listener = client?.auth.onAuthStateChange((_event, nextSession) => {
      setSession(nextSession);
    });

    return () => {
      mounted = false;
      listener?.data.subscription.unsubscribe();
    };
  }, []);

  useEffect(() => {
    if (codeCooldown <= 0) {
      return;
    }

    const timer = window.setInterval(() => {
      setCodeCooldown((current) => Math.max(0, current - 1));
    }, 1000);

    return () => window.clearInterval(timer);
  }, [codeCooldown]);

  const startEmailCode = useCallback(async () => {
    const nextEmail = email.trim();
    const emailError = validateEmail(nextEmail);

    if (emailError) {
      setAuthError(emailError);
      return;
    }

    if (!hasSupabaseConfig) {
      setAuthError("Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY.");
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
    const emailError = validateEmail(nextEmail);
    const codeError = validateCode(code);

    if (emailError || codeError) {
      setAuthError(emailError ?? codeError);
      return;
    }

    if (!hasSupabaseConfig) {
      setAuthError("Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY.");
      return;
    }

    setAuthError(null);
    setIsSubmitting(true);

    try {
      const nextSession = await verifyEmailCode(nextEmail, code);
      setSession(nextSession);
      setAuthStep("email");
      setCodeDigits(createEmptyCodeDigits());
      setCodeCooldown(0);
    } catch (error) {
      setCodeDigits(createEmptyCodeDigits());
      setAuthError(error instanceof Error ? error.message : "Could not verify that code right now.");
    } finally {
      setIsSubmitting(false);
    }
  }, [code, email]);

  const resendCode = useCallback(() => {
    if (codeCooldown > 0 || isSubmitting) {
      return;
    }

    void startEmailCode();
  }, [codeCooldown, isSubmitting, startEmailCode]);

  const handleSignOut = useCallback(async () => {
    setAuthError(null);

    try {
      await signOut();
      setSession(null);
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : "Could not sign out.");
    }
  }, []);

  return (
    <main className="web-shell">
      <LogoMark />

      <section className="face-section" aria-label="Blob">
        <BlobFace />
      </section>

      <section className="content-section" aria-label="Account">
        <div className="stack">
          {isSignedIn ? (
            <AccountChip email={sessionEmail} onSignOut={handleSignOut} />
          ) : null}

          {!isSignedIn ? (
            <AuthPanel
              authStep={authStep}
              code={code}
              cooldownSeconds={codeCooldown}
              email={email}
              error={authError}
              hasSupabaseConfig={hasSupabaseConfig}
              isSubmitting={isSubmitting}
              onBack={() => {
                setAuthError(null);
                setAuthStep("email");
              }}
              onChangeCode={(value) => setCodeDigits(value.slice(0, 6).split(""))}
              onChangeEmail={setEmail}
              onResend={resendCode}
              onSubmit={authStep === "email" ? startEmailCode : verifyCode}
            />
          ) : authError ? (
            <p className="form-status form-status--error">{authError}</p>
          ) : null}

          <PricingCard isActive={isSignedIn} />
          <InvoiceList invoices={[...invoices]} isSignedIn={isSignedIn} />
          <PublicReference />
        </div>
      </section>
    </main>
  );
}
