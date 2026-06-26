"use client";

import { useEffect, useMemo, useState } from "react";

const linuxInstallCommand = "curl -fsSL https://blob.lifbom.com/install.sh | sh";
const linuxCliCommand = "pip install blob-assistant";

const downloads = [
  {
    command: linuxInstallCommand,
    format: "Desktop app (voice)",
    label: "Linux",
    platform: "linux",
    available: true
  },
  {
    command: linuxCliCommand,
    format: "CLI (terminal chat)",
    label: "Linux CLI",
    platform: "linux",
    available: true
  },
  {
    format: "Universal .dmg",
    label: "macOS",
    platform: "macos",
    available: false
  },
  {
    format: "x64 installer",
    label: "Windows",
    platform: "windows",
    available: false
  },
  {
    format: "private test",
    label: "Android",
    platform: "android",
    available: false
  },
  {
    format: "TestFlight",
    label: "iOS",
    platform: "ios",
    available: false
  }
] as const;

type DownloadPlatform = (typeof downloads)[number]["platform"];

type DownloadPanelProps = {
  isOpen: boolean;
  onOpenChange: (isOpen: boolean) => void;
};

export function DownloadPanel({ isOpen, onOpenChange }: DownloadPanelProps) {
  const [detectedPlatform, setDetectedPlatform] = useState<DownloadPlatform | null>(null);
  const orderedDownloads = useMemo(() => {
    if (!detectedPlatform) {
      return downloads;
    }

    return [
      ...downloads.filter((download) => download.platform === detectedPlatform),
      ...downloads.filter((download) => download.platform !== detectedPlatform)
    ];
  }, [detectedPlatform]);

  useEffect(() => {
    setDetectedPlatform(detectDownloadPlatform());
  }, []);

  return (
    <details
      className="download-panel utility-panel"
      onToggle={(event) => onOpenChange(event.currentTarget.open)}
      open={isOpen}
    >
      <summary>
        <span>download</span>
        <small>apps</small>
      </summary>

      <div className="download-body">
        {orderedDownloads.map((download) => (
          <article className="utility-row download-row" key={`${download.label}-${download.format}`}>
            <span>
              <strong>{download.label}</strong>
              <small>{download.format}</small>
              {"command" in download ? <code>{download.command}</code> : null}
            </span>
            {download.available ? (
              <button className="download-action download-action--small" type="button">
                download
              </button>
            ) : (
              <button className="download-action download-action--small" disabled type="button">
                soon
              </button>
            )}
          </article>
        ))}
      </div>
    </details>
  );
}

function detectDownloadPlatform(): DownloadPlatform | null {
  const userAgent = navigator.userAgent.toLowerCase();
  const platform = navigator.platform.toLowerCase();
  const maxTouchPoints = navigator.maxTouchPoints ?? 0;

  if (userAgent.includes("android")) {
    return "android";
  }

  if (userAgent.includes("iphone") || userAgent.includes("ipad") || userAgent.includes("ipod")) {
    return "ios";
  }

  if (platform.includes("mac") && maxTouchPoints > 1) {
    return "ios";
  }

  if (platform.includes("mac") || userAgent.includes("mac os")) {
    return "macos";
  }

  if (platform.includes("win") || userAgent.includes("windows")) {
    return "windows";
  }

  if (platform.includes("linux") || userAgent.includes("linux") || userAgent.includes("x11")) {
    return "linux";
  }

  return null;
}
