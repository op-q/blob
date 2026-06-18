"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

type ProfileCardProps = {
  connectorCount?: number;
  email: string | null;
  error?: string | null;
  footerAction?: ReactNode;
  userId: string;
  onDisconnectAllConnectors: () => void;
  onSignOut: () => void;
};

const MAX_AVATAR_BYTES = 2 * 1024 * 1024;
const MESSAGE_TIMEOUT_MS = 5000;

export function ProfileCard({
  connectorCount = 0,
  email,
  error = null,
  footerAction = null,
  userId,
  onDisconnectAllConnectors,
  onSignOut
}: ProfileCardProps) {
  const [avatarDataUrl, setAvatarDataUrl] = useState<string | null>(null);
  const [avatarError, setAvatarError] = useState<string | null>(null);
  const [avatarNotice, setAvatarNotice] = useState<string | null>(null);
  const [isLogoutConfirming, setIsLogoutConfirming] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const storageKey = `blob:web:profile-image:${userId}`;
  const initial = email?.trim().slice(0, 1).toUpperCase() || "B";
  const connectorSummary =
    connectorCount === 1 ? "1 connector connected" : `${connectorCount} connectors`;
  const hasConnectors = connectorCount > 0;
  const status = avatarError ?? error ?? avatarNotice;
  const isError = Boolean(avatarError ?? error);

  useEffect(() => {
    try {
      setAvatarDataUrl(window.localStorage.getItem(storageKey));
    } catch {
      setAvatarDataUrl(null);
    }
    setAvatarError(null);
    setAvatarNotice(null);
  }, [storageKey]);

  useEffect(() => {
    if (!avatarError && !avatarNotice) {
      return;
    }

    const timer = window.setTimeout(() => {
      setAvatarError(null);
      setAvatarNotice(null);
    }, MESSAGE_TIMEOUT_MS);

    return () => window.clearTimeout(timer);
  }, [avatarError, avatarNotice]);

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
      setAvatarNotice(null);
      return;
    }

    if (file.size > MAX_AVATAR_BYTES) {
      setAvatarError("image must be under 2 MB");
      setAvatarNotice(null);
      return;
    }

    const reader = new FileReader();
    reader.onload = () => {
      const nextAvatar = typeof reader.result === "string" ? reader.result : null;

      if (!nextAvatar) {
        setAvatarError("could not read image");
        setAvatarNotice(null);
        return;
      }

      try {
        window.localStorage.setItem(storageKey, nextAvatar);
        setAvatarDataUrl(nextAvatar);
        setAvatarError(null);
        setAvatarNotice("photo updated");
      } catch {
        setAvatarError("browser storage rejected the image");
        setAvatarNotice(null);
      }
    };
    reader.onerror = () => {
      setAvatarError("could not read image");
      setAvatarNotice(null);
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

      <div className="profile-card__signals" aria-label="Connector status">
        <div className="profile-signal profile-signal--connector">
          <span>{connectorSummary}</span>
          <button
            disabled={!hasConnectors}
            onClick={onDisconnectAllConnectors}
            type="button"
          >
            disconnect all
          </button>
        </div>
      </div>

      <button className="profile-card__logout" onClick={handleLogoutPress} type="button">
        {isLogoutConfirming ? "confirm" : "logout"}
      </button>

      {footerAction ? <div className="profile-card__footer-action">{footerAction}</div> : null}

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
