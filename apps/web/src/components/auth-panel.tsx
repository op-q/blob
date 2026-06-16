"use client";

import type { FormEvent } from "react";

type AuthPanelProps = {
  authStep: "email" | "code";
  code: string;
  cooldownSeconds: number;
  email: string;
  error: string | null;
  hasSupabaseConfig: boolean;
  isSubmitting: boolean;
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
  onBack,
  onChangeCode,
  onChangeEmail,
  onResend,
  onSubmit
}: AuthPanelProps) {
  const submitLabel = authStep === "email" ? "continue" : "verify";
  const resendLabel = cooldownSeconds > 0 ? `resend ${cooldownSeconds}` : "resend";

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onSubmit();
  }

  return (
    <form className="auth-panel" onSubmit={handleSubmit}>
      {authStep === "email" ? (
        <label className="field">
          <span className="field__label">email</span>
          <input
            autoComplete="email"
            inputMode="email"
            onChange={(event) => onChangeEmail(event.target.value)}
            placeholder="you@example.com"
            type="email"
            value={email}
          />
        </label>
      ) : (
        <div className="code-panel">
          <p className="code-panel__sent">code sent to {maskEmail(email)}</p>
          <label className="field">
            <span className="field__label">code</span>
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

      {error ? <p className="form-status form-status--error">{error}</p> : null}
      {!hasSupabaseConfig ? (
        <p className="form-status form-status--error">missing Supabase env</p>
      ) : null}

      <button className="pill pill--dark" disabled={isSubmitting} type="submit">
        {isSubmitting ? "wait" : submitLabel}
      </button>

      {authStep === "code" ? (
        <div className="auth-actions">
          <button className="pill pill--light" disabled={isSubmitting} onClick={onBack} type="button">
            back
          </button>
          <button
            className="pill pill--light"
            disabled={isSubmitting || cooldownSeconds > 0}
            onClick={onResend}
            type="button"
          >
            {resendLabel}
          </button>
        </div>
      ) : null}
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
