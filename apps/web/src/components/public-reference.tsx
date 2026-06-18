"use client";

import { useState } from "react";

type ReferenceKey = "privacy" | "terms" | "help";

const referenceCopy: Record<ReferenceKey, { body: string; title: string }> = {
  help: {
    body: "For account, billing, download, or deletion help, use this web surface. The assistant app can summarize this later, but the web page stays the source of truth.",
    title: "help"
  },
  privacy: {
    body: "Blob should collect only what the product needs to run. Full privacy language is still a launch checklist item and must be finalized before public release.",
    title: "privacy"
  },
  terms: {
    body: "Blob terms are not finalized yet. Keep this visible as a placeholder so the SPA has a stable home for legal text before production.",
    title: "terms"
  }
};

const referenceKeys: ReferenceKey[] = ["privacy", "terms", "help"];

type PublicReferenceProps = {
  isOpen: boolean;
  onOpenChange: (isOpen: boolean) => void;
};

export function PublicReference({ isOpen, onOpenChange }: PublicReferenceProps) {
  const [activeKey, setActiveKey] = useState<ReferenceKey | null>(null);
  const activeReference = activeKey ? referenceCopy[activeKey] : null;

  return (
    <details
      aria-label="Public reference"
      className="public-reference utility-panel"
      onToggle={(event) => onOpenChange(event.currentTarget.open)}
      open={isOpen}
    >
      <summary>
        <span>policies</span>
        <small>privacy / terms / help</small>
      </summary>
      <div className="reference-body">
        <div className="reference-actions">
          {referenceKeys.map((key) => (
            <button
              aria-expanded={activeKey === key}
              className={activeKey === key ? "reference-link reference-link--active" : "reference-link"}
              key={key}
              onClick={() => setActiveKey((current) => (current === key ? null : key))}
              type="button"
            >
              {referenceCopy[key].title}
            </button>
          ))}
        </div>

        {activeReference ? (
          <article className="reference-panel">
            <h2>{activeReference.title}</h2>
            <p>{activeReference.body}</p>
          </article>
        ) : null}
      </div>
    </details>
  );
}
