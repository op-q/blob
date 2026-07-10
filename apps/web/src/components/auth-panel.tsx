"use client";

import type { FormEvent } from "react";
import { AnimatePresence, motion } from "framer-motion";

import { privacyUrl, termsUrl } from "../lib/links";
import { OtpInput } from "./ui/otp-input";

const layoutSpring = { type: "spring", stiffness: 450, damping: 30 } as const;

const popItem = {
  initial: { scale: 0.85, opacity: 0 },
  animate: { scale: 1, opacity: 1 },
  exit: { scale: 0.95, opacity: 0, transition: { duration: 0.12 } },
  transition: { type: "spring", stiffness: 320, damping: 22 }
} as const;

type AuthPanelProps = {
  authStep: "email" | "code";
  code: string;
  cooldownSeconds: number;
  email: string;
  error: string | null;
  hasSupabaseConfig: boolean;
  isSubmitting: boolean;
  prompt: string | null;
  onBack: () => void;
  onChangeCode: (value: string) => void;
  onChangeEmail: (value: string) => void;
  onResend: () => void;
  onSubmit: () => void;
};

export function AuthPanel({
  authStep,
  code,
  cooldownSeconds,
  email,
  error,
  hasSupabaseConfig,
  isSubmitting,
  prompt,
  onBack,
  onChangeCode,
  onChangeEmail,
  onResend,
  onSubmit
}: AuthPanelProps) {
  const submitLabel = authStep === "email" ? "Continue" : "Verify";
  const resendLabel = cooldownSeconds > 0 ? `Resend ${cooldownSeconds}` : "Resend";
  const configError = !hasSupabaseConfig ? "missing Supabase env" : null;
  const status = error ?? configError ?? prompt;
  const isError = Boolean(error ?? configError);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onSubmit();
  }

  return (
    <form className="auth-panel" noValidate onSubmit={handleSubmit}>
      <motion.div className="auth-card" layout transition={layoutSpring}>
        {authStep === "email" ? (
          <div className="auth-heading">
            <h1>The Sleepy Collector</h1>
          </div>
        ) : (
          <div className="auth-context">
            <p className="auth-context__label">Code sent to</p>
            <p className="auth-context__value">{maskEmail(email)}</p>
          </div>
        )}

        <motion.div className="auth-fields" layout transition={layoutSpring}>
          <AnimatePresence initial={false} mode="popLayout">
            {authStep === "email" ? (
              <motion.div key="email-field" {...popItem} layout transition={layoutSpring}>
                <label className="field">
                  <span className="field__label visually-hidden">email</span>
                  <input
                    autoComplete="email"
                    autoCapitalize="none"
                    autoCorrect="off"
                    inputMode="email"
                    onChange={(event) => onChangeEmail(event.target.value)}
                    placeholder="Email"
                    type="text"
                    value={email}
                  />
                </label>
              </motion.div>
            ) : (
              <motion.div key="code-field" {...popItem} layout transition={layoutSpring}>
                <OtpInput
                  ariaLabel="Verification code"
                  autoFocus
                  disabled={isSubmitting}
                  onChange={onChangeCode}
                  value={code}
                />
              </motion.div>
            )}
          </AnimatePresence>
        </motion.div>

        <motion.div className="auth-buttons" layout transition={layoutSpring}>
          <button className="auth-submit" disabled={isSubmitting} type="submit">
            {isSubmitting ? <span className="auth-spinner" aria-label="loading" /> : submitLabel}
          </button>

          {authStep === "email" ? (
            <p className="auth-consent">
              By continuing, you agree to our{" "} <br/>
              <a href={termsUrl} rel="noreferrer" target="_blank">
                Terms
              </a>{" "}
              &amp;{" "}
              <a href={privacyUrl} rel="noreferrer" target="_blank">
                Privacy
              </a>
            </p>
          ) : (
            <div className="auth-actions">
              <button className="auth-ghost" disabled={isSubmitting} onClick={onBack} type="button">
                <svg fill="none" height="15" viewBox="0 0 24 24" width="15" aria-hidden="true">
                  <path d="M15 5l-7 7 7 7" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" />
                </svg>
                Back
              </button>
              <button
                className="auth-ghost"
                disabled={isSubmitting || cooldownSeconds > 0}
                onClick={onResend}
                type="button"
              >
                <svg fill="none" height="15" viewBox="0 0 24 24" width="15" aria-hidden="true">
                  <path d="M20 11a8 8 0 1 0-.6 3M20 5v6h-6" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" />
                </svg>
                {resendLabel}
              </button>
            </div>
          )}
        </motion.div>
      </motion.div>

      <div className="form-status-slot">
        <AnimatePresence initial={false} mode="wait">
          {status ? (
            <motion.p
              animate={{ opacity: 1, y: 0 }}
              className={isError ? "form-status form-status--error" : "form-status"}
              exit={{ opacity: 0, y: -3 }}
              initial={{ opacity: 0, y: -3 }}
              key={status}
              transition={{ duration: 0.14, ease: "easeOut" }}
            >
              {status}
            </motion.p>
          ) : null}
        </AnimatePresence>
      </div>
    </form>
  );
}

function maskEmail(value: string) {
  const [local = "", domain = ""] = value.trim().toLowerCase().split("@");

  if (!local || !domain) return value;

  const visibleLocal = local.length <= 2 ? local.slice(0, 1) : local.slice(0, 2);
  const hiddenLocal = "*".repeat(Math.max(2, local.length - visibleLocal.length));
  const [domainName = "", ...tail] = domain.split(".");
  const hiddenDomain =
    domainName.length > 1
      ? `${domainName.slice(0, 1)}${"*".repeat(Math.min(5, domainName.length - 1))}`
      : domainName;

  return `${visibleLocal}${hiddenLocal}@${hiddenDomain}${tail.length ? `.${tail.join(".")}` : ""}`;
}
