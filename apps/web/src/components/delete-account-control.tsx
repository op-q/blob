"use client";

import type { FormEvent } from "react";

type DeleteAccountControlProps = {
  code: string;
  cooldownSeconds: number;
  email: string | null;
  error: string | null;
  isCodeSent: boolean;
  isSubmitting: boolean;
  notice: string | null;
  onCancel: () => void;
  onChangeCode: (value: string) => void;
  onRequestCode: () => void;
  onResend: () => void;
  onSubmit: () => void;
};

export function DeleteAccountControl({
  code,
  cooldownSeconds,
  email,
  error,
  isCodeSent,
  isSubmitting,
  notice,
  onCancel,
  onChangeCode,
  onRequestCode,
  onResend,
  onSubmit
}: DeleteAccountControlProps) {
  const resendLabel = cooldownSeconds > 0 ? `resend ${cooldownSeconds}` : "resend";
  const status = error ?? notice;
  const isError = Boolean(error);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onSubmit();
  }

  if (!isCodeSent) {
    return (
      <div className="delete-account-control">
        <button
          className="delete-account-control__trigger"
          disabled={isSubmitting}
          onClick={onRequestCode}
          type="button"
        >
          delete account
        </button>
        {status ? <StatusLine isError={isError} status={status} /> : null}
      </div>
    );
  }

  return (
    <form className="delete-account-control delete-account-control--open" noValidate onSubmit={handleSubmit}>
      <p className="delete-account-control__copy">
        code sent to {email ? maskEmail(email) : "your email"}
      </p>

      <label className="field delete-account-control__field">
        <span className="field__label visually-hidden">delete account code</span>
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

      <div className="delete-account-control__actions">
        <button
          className="delete-account-control__action"
          disabled={isSubmitting}
          onClick={onCancel}
          type="button"
        >
          cancel
        </button>
        <button
          className="delete-account-control__action"
          disabled={isSubmitting || cooldownSeconds > 0}
          onClick={onResend}
          type="button"
        >
          {resendLabel}
        </button>
        <button
          className="delete-account-control__action delete-account-control__action--danger"
          disabled={isSubmitting}
          type="submit"
        >
          {isSubmitting ? "wait" : "delete"}
        </button>
      </div>

      <StatusLine isError={isError} status={status} />
    </form>
  );
}

function StatusLine({ isError, status }: { isError: boolean; status: string | null }) {
  return (
    <div className="form-status-slot delete-account-control__status">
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
