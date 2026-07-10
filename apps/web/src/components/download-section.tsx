"use client";

import { useState } from "react";
import type { ComponentType } from "react";

import { Modal } from "./ui/modal";
import { AndroidIcon, AppleIcon, LinuxIcon, WindowsIcon } from "./ui/platform-icons";

const curlInstallCommand = "curl -fsSL https://blob.ponchii.com/install.sh | sh";

type PlatformId = "iphone" | "android" | "linux" | "macos" | "windows";
type PlatformStatus = "live" | "beta" | "soon";

type Platform = {
  id: PlatformId;
  Icon: ComponentType<{ className?: string }>;
  label: string;
  status: PlatformStatus;
};

const platforms: Platform[] = [
  { id: "iphone", Icon: AppleIcon, label: "iPhone", status: "beta" },
  { id: "android", Icon: AndroidIcon, label: "Android", status: "beta" },
  { id: "linux", Icon: LinuxIcon, label: "Linux", status: "live" },
  { id: "macos", Icon: AppleIcon, label: "macOS", status: "soon" },
  { id: "windows", Icon: WindowsIcon, label: "Windows", status: "soon" }
];

const commands: Partial<Record<PlatformId, string>> = {
  linux: curlInstallCommand
};

const primaryActionLabels: Partial<Record<PlatformId, string>> = {
  iphone: "Get early access",
  android: "Get early access",
  macos: "Download",
  windows: "Download"
};

const statusBadges: Partial<Record<PlatformStatus, string>> = {
  beta: "Beta",
  soon: "Soon"
};

export function DownloadSection() {
  const [isOpen, setIsOpen] = useState(false);
  const [selected, setSelected] = useState<PlatformId>("linux");
  const [copied, setCopied] = useState(false);

  const active = platforms.find((platform) => platform.id === selected) ?? platforms[0];
  const command = commands[active.id];
  const primaryLabel = primaryActionLabels[active.id];
  const ActiveIcon = active.Icon;

  const select = (id: PlatformId) => {
    setSelected(id);
    setCopied(false);
  };

  const close = () => {
    setIsOpen(false);
    setCopied(false);
  };

  const copyCommand = () => {
    if (!command) {
      return;
    }
    navigator.clipboard.writeText(command).then(() => {
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    });
  };

  return (
    <>
      <button className="download-cta" onClick={() => setIsOpen(true)} type="button">
        <span className="download-cta__label">Download</span>
      </button>

      <Modal isOpen={isOpen} onClose={close} title="Get Blob">
        <div className="download-stage">
          <span className="download-stage__icon" aria-hidden="true">
            <ActiveIcon />
          </span>
          <strong className="download-stage__label">{active.label}</strong>

          <div className="download-stage__slot">
            {command ? (
              <button className="download-stage__command" onClick={copyCommand} type="button">
                <code>{command}</code>
                <span>{copied ? "Copied" : "Copy"}</span>
              </button>
            ) : (
              <button className="download-stage__action" disabled={active.status === "soon"} type="button">
                {active.status === "soon" ? "Coming soon" : primaryLabel}
              </button>
            )}
          </div>
        </div>

        <div className="platform-picker">
          {platforms.map((platform) => {
            const Icon = platform.Icon;
            const badge = statusBadges[platform.status];
            const pillClass = [
              "platform-pill",
              platform.id === selected ? "platform-pill--active" : null,
              platform.status === "soon" ? "platform-pill--soon" : null
            ]
              .filter(Boolean)
              .join(" ");
            return (
              <button
                className={pillClass}
                key={platform.id}
                onClick={() => select(platform.id)}
                type="button"
              >
                {badge ? <span className={`platform-pill__badge platform-pill__badge--${platform.status}`}>{badge}</span> : null}
                <Icon />
                <span>{platform.label}</span>
              </button>
            );
          })}
        </div>
      </Modal>
    </>
  );
}
