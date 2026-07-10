"use client";

import type { FormEvent } from "react";

import { TrashIcon } from "./ui/account-icons";
import { OtpInput } from "./ui/otp-input";

type DeleteAccountTriggerProps = {
  isSubmitting: boolean;
  onRequestCode: () => void;
};

export function DeleteAccountTrigger({ isSubmitting, onRequestCode }: DeleteAccountTriggerProps) {
  return (
    <button
      className="profile-card__ghost-action profile-card__ghost-action--danger"
      disabled={isSubmitting}
      onClick={onRequestCode}
      type="button"
    >
      <TrashIcon />
      delete account
    </button>
  );
}

type DeleteAccountFormProps = {
  code: string;
  cooldownSeconds: number;
  email: string | null;
  error: string | null;
  isSubmitting: boolean;
  notice: string | null;
  onCancel: () => void;
  onChangeCode: (value: string) => void;
  onResend: () => void;
  onSubmit: () => void;
};

export function DeleteAccountForm({
  code,
  cooldownSeconds,
  email,
  error,
  isSubmitting,
  notice,
  onCancel,
  onChangeCode,
  onResend,
  onSubmit
}: DeleteAccountFormProps) {
  const resendLabel = cooldownSeconds > 0 ? `resend ${cooldownSeconds}` : "resend";
  const status = error ?? notice;
  const isError = Boolean(error);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onSubmit();
  }

  return (
    <form className="delete-account-form" noValidate onSubmit={handleSubmit}>
      <div className="delete-account-form__context">
        <p className="auth-context__label">Code sent to</p>
        <p className="auth-context__value">{email ? maskEmail(email) : "your email"}</p>
      </div>

      <p className="delete-account-form__warning">
        Deleting ends any subscription immediately — remaining paid time is not refunded — and
        removes your data.
      </p>

      <OtpInput
        ariaLabel="Delete account code"
        autoFocus
        disabled={isSubmitting}
        onChange={onChangeCode}
        value={code}
      />

      <button
        className="delete-account-form__resend"
        disabled={isSubmitting || cooldownSeconds > 0}
        onClick={onResend}
        type="button"
      >
        {resendLabel}
      </button>

      <div className="delete-account-form__actions">
        <button
          className="delete-account-form__cancel"
          disabled={isSubmitting}
          onClick={onCancel}
          type="button"
        >
          Cancel
        </button>
        <button
          className="delete-account-form__delete"
          disabled={isSubmitting}
          type="submit"
        >
          {isSubmitting ? "Deleting…" : "Delete account"}
        </button>
      </div>

      <div className="form-status-slot delete-account-form__status">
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
