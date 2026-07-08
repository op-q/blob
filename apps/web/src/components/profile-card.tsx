"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

import { CardIcon, HistoryIcon, LinkIcon, LogoutIcon } from "./ui/account-icons";
import type { SubscriptionState } from "../lib/subscription";

type ProfileCardProps = {
  canManageBilling?: boolean;
  connectorCount?: number;
  deleteAccountError?: string | null;
  deleteAccountNotice?: string | null;
  email: string | null;
  error?: string | null;
  footerAction?: ReactNode;
  priceLabel?: string;
  subscription: SubscriptionState;
  userId: string;
  onDisconnectAllConnectors: () => void;
  onManageBilling: () => void;
  onRevokeMemory: () => void;
  onSignOut: () => void;
  onSubscribe: () => void;
};

const MAX_AVATAR_BYTES = 2 * 1024 * 1024;
const MESSAGE_TIMEOUT_MS = 5000;

export function ProfileCard({
  canManageBilling = false,
  connectorCount = 0,
  deleteAccountError = null,
  deleteAccountNotice = null,
  email,
  error = null,
  footerAction = null,
  priceLabel = "€20",
  subscription,
  userId,
  onDisconnectAllConnectors,
  onManageBilling,
  onRevokeMemory,
  onSignOut,
  onSubscribe
}: ProfileCardProps) {
  const [avatarDataUrl, setAvatarDataUrl] = useState<string | null>(null);
  const [avatarError, setAvatarError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [isLogoutConfirming, setIsLogoutConfirming] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const storageKey = `blob:web:profile-image:${userId}`;
  const initial = email?.trim().slice(0, 1).toUpperCase() || "B";
  const hasConnectors = connectorCount > 0;
  const status = avatarError ?? error ?? deleteAccountError ?? notice ?? deleteAccountNotice;
  const isError = Boolean(avatarError ?? error ?? deleteAccountError);

  useEffect(() => {
    try {
      setAvatarDataUrl(window.localStorage.getItem(storageKey));
    } catch {
      setAvatarDataUrl(null);
    }
    setAvatarError(null);
    setNotice(null);
  }, [storageKey]);

  useEffect(() => {
    if (!avatarError && !notice) {
      return;
    }

    const timer = window.setTimeout(() => {
      setAvatarError(null);
      setNotice(null);
    }, MESSAGE_TIMEOUT_MS);

    return () => window.clearTimeout(timer);
  }, [avatarError, notice]);

  useEffect(() => {
    if (!isLogoutConfirming) {
      return;
    }

    const timer = window.setTimeout(() => setIsLogoutConfirming(false), MESSAGE_TIMEOUT_MS);

    return () => window.clearTimeout(timer);
  }, [isLogoutConfirming]);

  function handleUpload(fileList: FileList | null) {
    const file = fileList?.[0];

    if (!file) {
      return;
    }

    if (!file.type.startsWith("image/")) {
      setAvatarError("choose an image file");
      setNotice(null);
      return;
    }

    if (file.size > MAX_AVATAR_BYTES) {
      setAvatarError("image must be under 2 MB");
      setNotice(null);
      return;
    }

    const reader = new FileReader();
    reader.onload = () => {
      const nextAvatar = typeof reader.result === "string" ? reader.result : null;

      if (!nextAvatar) {
        setAvatarError("could not read image");
        setNotice(null);
        return;
      }

      try {
        window.localStorage.setItem(storageKey, nextAvatar);
        setAvatarDataUrl(nextAvatar);
        setAvatarError(null);
        setNotice("photo updated");
      } catch {
        setAvatarError("browser storage rejected the image");
        setNotice(null);
      }
    };
    reader.onerror = () => {
      setAvatarError("could not read image");
      setNotice(null);
    };
    reader.readAsDataURL(file);
  }

  function handleLogoutPress() {
    if (!isLogoutConfirming) {
      setIsLogoutConfirming(true);
      return;
    }

    setIsLogoutConfirming(false);
    onSignOut();
  }

  function handleRevokeMemory() {
    onRevokeMemory();
    setAvatarError(null);
    setNotice("memory cleared");
  }

  return (
    <section className="profile-card" aria-label="Profile">
      <div className="profile-card__intro">
        <button
          aria-label="Upload profile image"
          className="profile-card__avatar"
          onClick={() => inputRef.current?.click()}
          type="button"
        >
          {avatarDataUrl ? (
            <img alt="Profile" src={avatarDataUrl} />
          ) : (
            <span aria-hidden="true">{initial}</span>
          )}
        </button>

        <div className="profile-card__identity">
          <p className="section-kicker">account</p>
          <h2>{email ?? "signed in"}</h2>
        </div>
      </div>

      <div className="profile-card__list" aria-label="Account status">
        <div className="profile-row">
          <span className="profile-row__icon" aria-hidden="true">
            <CardIcon />
          </span>
          <div className="profile-row__body">
            <span className="profile-row__label">{priceLabel}</span>
          </div>
          <div className="profile-row__trailing">
            <span className={`profile-row__status profile-row__status--${subscription.status}`}>
              {subscription.status === "active"
                ? "active"
                : subscription.status === "trial"
                  ? subscription.label
                  : "inactive"}
            </span>
            {subscription.status === "active" ? (
              canManageBilling ? (
                <button className="profile-row__link" onClick={onManageBilling} type="button">
                  manage
                </button>
              ) : null
            ) : (
              <button className="profile-row__link profile-row__link--accent" onClick={onSubscribe} type="button">
                subscribe
              </button>
            )}
          </div>
        </div>

        <div className="profile-row">
          <span className="profile-row__icon" aria-hidden="true">
            <LinkIcon />
          </span>
          <div className="profile-row__body">
            <span className="profile-row__label">connectors</span>
          </div>
          <div className="profile-row__trailing">
            {hasConnectors ? <span className="profile-row__meta">{connectorCount}</span> : null}
            <button
              className="profile-row__link profile-row__link--danger"
              disabled={!hasConnectors}
              onClick={onDisconnectAllConnectors}
              type="button"
            >
              revoke
            </button>
          </div>
        </div>

        <div className="profile-row">
          <span className="profile-row__icon" aria-hidden="true">
            <HistoryIcon />
          </span>
          <div className="profile-row__body">
            <span className="profile-row__label">memory &amp; history</span>
          </div>
          <div className="profile-row__trailing">
            <button
              className="profile-row__link profile-row__link--danger"
              onClick={handleRevokeMemory}
              type="button"
            >
              revoke
            </button>
          </div>
        </div>
      </div>

      <div className="profile-card__actions">
        <button className="profile-card__ghost-action" onClick={handleLogoutPress} type="button">
          <LogoutIcon />
          {isLogoutConfirming ? "confirm" : "logout"}
        </button>
        {footerAction}
      </div>

      <div className="form-status-slot profile-card__status">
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

      <input
        accept="image/*"
        className="visually-hidden"
        onChange={(event) => {
          handleUpload(event.target.files);
          event.currentTarget.value = "";
        }}
        ref={inputRef}
        type="file"
      />
    </section>
  );
}
