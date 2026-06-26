"use client";

import { type FormEvent, useEffect, useState } from "react";

const SERVER_URL_KEY = "blob:server-url";
const DEFAULT_SERVER_URL = "http://localhost:8000";

const CONNECTOR_LABELS: Record<string, string> = {
  codex_cloud: "Codex Cloud",
  claude_ai: "Claude AI",
  github: "GitHub",
  web_search: "Web Search",
};

const CONNECTOR_KEY_LABELS: Record<string, string> = {
  codex_cloud: "OpenAI API key",
  claude_ai: "Anthropic API key",
  github: "GitHub personal access token",
  web_search: "Search API key",
};

type ConnectPanelProps = {
  connector: string;
  onDone: () => void;
};

export function ConnectPanel({ connector, onDone }: ConnectPanelProps) {
  const [apiKey, setApiKey] = useState("");
  const [serverUrl, setServerUrl] = useState(DEFAULT_SERVER_URL);
  const [showServerUrl, setShowServerUrl] = useState(false);
  const [status, setStatus] = useState<{ text: string; isError: boolean } | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isDone, setIsDone] = useState(false);

  const label = CONNECTOR_LABELS[connector] ?? connector.replace(/_/g, " ");
  const keyLabel = CONNECTOR_KEY_LABELS[connector] ?? "API key";

  useEffect(() => {
    try {
      const stored = window.localStorage.getItem(SERVER_URL_KEY);
      if (stored) setServerUrl(stored);
    } catch {
      // localStorage unavailable
    }
  }, []);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const key = apiKey.trim();
    if (!key) {
      setStatus({ text: "enter your API key", isError: true });
      return;
    }

    const url = serverUrl.trim().replace(/\/$/, "") || DEFAULT_SERVER_URL;

    try {
      window.localStorage.setItem(SERVER_URL_KEY, url);
    } catch {
      // best-effort
    }

    setIsSubmitting(true);
    setStatus(null);

    try {
      const response = await fetch(`${url}/v1/connectors/${connector}/connect`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key }),
      });

      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        throw new Error(
          (data as Record<string, unknown>)?.detail as string
            ?? `Server responded with ${response.status}`
        );
      }

      setStatus({ text: "connected", isError: false });
      setIsDone(true);
      setApiKey("");
    } catch (error) {
      const message = error instanceof Error ? error.message : "Could not reach Blob server.";
      setStatus({ text: message, isError: true });
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <section className="connect-panel" aria-label={`Connect ${label}`}>
      <div className="connect-panel__header">
        <button
          className="connect-panel__back"
          onClick={onDone}
          type="button"
          aria-label="Back"
        >
          ← back
        </button>
        <h2 className="connect-panel__title">{label}</h2>
        <p className="connect-panel__note">
          Your key goes directly to your local Blob server.
          It never passes through this page.
        </p>
      </div>

      {isDone ? (
        <div className="connect-panel__success">
          <p>{label} connected.</p>
          <button className="pill pill--primary" onClick={onDone} type="button">
            done
          </button>
        </div>
      ) : (
        <form className="connect-panel__form" noValidate onSubmit={handleSubmit}>
          <label className="field">
            <span className="field__label">{keyLabel}</span>
            <input
              autoComplete="off"
              autoFocus
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="sk-…"
              type="password"
              value={apiKey}
            />
          </label>

          <button
            className="connect-panel__server-toggle"
            onClick={() => setShowServerUrl((v) => !v)}
            type="button"
          >
            {showServerUrl ? "hide" : "server URL"}
          </button>

          {showServerUrl && (
            <label className="field">
              <span className="field__label">Blob server URL</span>
              <input
                onChange={(e) => setServerUrl(e.target.value)}
                placeholder={DEFAULT_SERVER_URL}
                type="text"
                value={serverUrl}
              />
            </label>
          )}

          <button
            className="pill pill--primary connect-panel__submit"
            disabled={isSubmitting}
            type="submit"
          >
            {isSubmitting ? "connecting…" : "connect"}
          </button>

          <div className="form-status-slot">
            {status ? (
              <p className={status.isError ? "form-status form-status--error" : "form-status"}>
                {status.text}
              </p>
            ) : (
              <p className="form-status form-status--empty" aria-hidden="true">
                ready
              </p>
            )}
          </div>
        </form>
      )}
    </section>
  );
}
