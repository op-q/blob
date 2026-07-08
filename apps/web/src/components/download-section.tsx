"use client";

import { useState } from "react";
import type { ComponentType } from "react";

import { Modal } from "./ui/modal";
import {
  AndroidIcon,
  AppleIcon,
  LinuxIcon,
  TerminalIcon,
  WindowsIcon
} from "./ui/platform-icons";

const linuxInstallCommand = "curl -fsSL https://blob.lifbom.com/install.sh | sh";
const linuxCliCommand = "pip install blob-assistant";

type DownloadStatus = "live" | "beta" | "soon";

type Download = {
  Icon: ComponentType<{ className?: string }>;
  command?: string;
  detail: string;
  label: string;
  status: DownloadStatus;
  highlight?: boolean;
};

// Phone apps lead — they are the headline experience right now.
const downloads: Download[] = [
  { Icon: AppleIcon, detail: "Full voice companion in your pocket", label: "iPhone", status: "beta", highlight: true },
  { Icon: AndroidIcon, detail: "Full voice companion in your pocket", label: "Android", status: "beta", highlight: true },
  { Icon: LinuxIcon, command: linuxInstallCommand, detail: "Desktop app · voice", label: "Linux", status: "live" },
  { Icon: TerminalIcon, command: linuxCliCommand, detail: "CLI · terminal chat", label: "Linux CLI", status: "live" },
  { Icon: AppleIcon, detail: "Universal .dmg", label: "macOS", status: "soon" },
  { Icon: WindowsIcon, detail: "x64 installer", label: "Windows", status: "soon" }
];

const actionLabels: Record<DownloadStatus, string> = {
  live: "Download",
  beta: "Get early access",
  soon: "Soon"
};

export function DownloadSection() {
  const [isOpen, setIsOpen] = useState(false);

  return (
    <>
      <button className="download-cta" onClick={() => setIsOpen(true)} type="button">
        <span className="download-cta__label">Download</span>
      </button>

      <Modal
        isOpen={isOpen}
        onClose={() => setIsOpen(false)}
        subtitle="Your voice companion, everywhere you are."
        title="Get Blob"
      >
        <div className="platform-list">
          {downloads.map((download) => {
            const Icon = download.Icon;
            return (
              <article
                className={download.highlight ? "platform-row platform-row--hero" : "platform-row"}
                key={`${download.label}-${download.detail}`}
              >
                <span className="platform-row__icon" aria-hidden="true">
                  <Icon />
                </span>
                <span className="platform-row__text">
                  <strong>{download.label}</strong>
                  <small>{download.detail}</small>
                  {download.command ? <code>{download.command}</code> : null}
                </span>
                <button
                  className={
                    download.highlight ? "platform-action platform-action--hero" : "platform-action"
                  }
                  disabled={download.status === "soon"}
                  type="button"
                >
                  {actionLabels[download.status]}
                </button>
              </article>
            );
          })}
        </div>
      </Modal>
    </>
  );
}
