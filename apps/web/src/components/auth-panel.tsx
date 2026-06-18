"use client";

import type { FormEvent } from "react";
import { AnimatePresence, motion } from "framer-motion";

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
  const submitLabel = authStep === "email" ? "continue" : "verify";
  const resendLabel = cooldownSeconds > 0 ? `resend ${cooldownSeconds}` : "resend";
  const configError = !hasSupabaseConfig ? "missing Supabase env" : null;
  const status = error ?? configError ?? prompt;
  const isError = Boolean(error ?? configError);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onSubmit();
  }

  return (
    <form className="auth-panel" noValidate onSubmit={handleSubmit}>
      <AnimatePresence initial={false} mode="wait">
        <motion.div
          animate={{ opacity: 1, y: 0 }}
          className="auth-panel__body"
          exit={{ opacity: 0, y: -8 }}
          initial={{ opacity: 0, y: 10 }}
          key={authStep}
          transition={{ duration: 0.22, ease: "easeOut" }}
        >
          <div className="auth-heading">
            <h2>{authStep === "email" ? "enter email" : "check email"}</h2>
          </div>

          {authStep === "email" ? (
            <label className="field">
              <span className="field__label visually-hidden">email</span>
              <input
                autoComplete="email"
                inputMode="email"
                onChange={(event) => onChangeEmail(event.target.value)}
                placeholder="you@example.com"
                type="text"
                value={email}
              />
            </label>
          ) : (
            <div className="code-panel">
              <p className="code-panel__sent">code sent to {maskEmail(email)}</p>
              <label className="field">
                <span className="field__label visually-hidden">code</span>
                <input
                  autoComplete="one-time-code"
                  inputMode="numeric"
                  maxLength={6}
                  onChange={(event) => onChangeCode(event.target.value.replace(/\D/g, ""))}
                  placeholder="000000"
                  type="text"
                  value={code}
                />
              </label>
            </div>
          )}

          <button className="auth-submit" disabled={isSubmitting} type="submit">
            {isSubmitting ? "wait" : submitLabel}
          </button>

          {authStep === "code" ? (
            <div className="auth-actions">
              <button
                className="auth-secondary"
                disabled={isSubmitting}
                onClick={onBack}
                type="button"
              >
                back
              </button>
              <button
                className="auth-secondary"
                disabled={isSubmitting || cooldownSeconds > 0}
                onClick={onResend}
                type="button"
              >
                {resendLabel}
              </button>
            </div>
          ) : null}
        </motion.div>
      </AnimatePresence>

      <div className="form-status-slot">
        {status ? (
          <p className={isError ? "form-status form-status--error" : "form-status"}>
            {status}
          </p>
        ) : (
          <p className="form-status form-status--empty" aria-hidden="true">
            ready
          </p>
        )}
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
