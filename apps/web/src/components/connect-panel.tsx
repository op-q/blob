"use client";

import { type FormEvent, useEffect, useState } from "react";

const SERVER_URL_KEY = "blob:server-url";
const DEFAULT_SERVER_URL = "http://localhost:8000";

type ConnectorAuth =
  | {
      kind: "api_key";
      keyLabel: string;
      keyUrl: string;
      placeholder: string;
    }
  | { kind: "oauth"; provider: string }
  | { kind: "mcp" };

type ConnectorConfig = {
  label: string;
  auth: ConnectorAuth;
};

// Client-side mirror of the approved connector catalog. The server is still the
// source of truth and re-checks approval; this only decides what to render.
const CONNECTORS: Record<string, ConnectorConfig> = {
  codex_cloud: {
    label: "Codex Cloud",
    auth: {
      kind: "api_key",
      keyLabel: "OpenAI API key",
      keyUrl: "https://platform.openai.com/api-keys",
      placeholder: "sk-…",
    },
  },
  claude_ai: {
    label: "Claude AI",
    auth: {
      kind: "api_key",
      keyLabel: "Anthropic API key",
      keyUrl: "https://console.anthropic.com/settings/keys",
      placeholder: "sk-ant-…",
    },
  },
  github: {
    label: "GitHub",
    auth: {
      kind: "api_key",
      keyLabel: "GitHub personal access token",
      keyUrl: "https://github.com/settings/tokens",
      placeholder: "ghp_…",
    },
  },
  web_search: {
    label: "Web Search",
    auth: {
      kind: "api_key",
      keyLabel: "Brave Search API key",
      keyUrl: "https://brave.com/search/api/",
      placeholder: "BSA…",
    },
  },
};

type ConnectPanelProps = {
  accessToken?: string | null;
  connector: string;
  onDone: () => void;
};

export function ConnectPanel({ accessToken, connector, onDone }: ConnectPanelProps) {
  const [apiKey, setApiKey] = useState("");
  const [serverUrl, setServerUrl] = useState(DEFAULT_SERVER_URL);
  const [showServerUrl, setShowServerUrl] = useState(false);
  const [status, setStatus] = useState<{ text: string; isError: boolean } | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isDone, setIsDone] = useState(false);

  useEffect(() => {
    try {
      const stored = window.localStorage.getItem(SERVER_URL_KEY);
      if (stored) setServerUrl(stored);
    } catch {
      // localStorage unavailable
    }
  }, []);

  const config = CONNECTORS[connector];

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
      const headers: Record<string, string> = { "Content-Type": "application/json" };
      if (accessToken) headers["Authorization"] = `Bearer ${accessToken}`;

      const response = await fetch(`${url}/v1/connectors/${connector}/connect`, {
        method: "POST",
        headers,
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

  if (!config) {
    return (
      <ConnectShell label="Connector not found" onDone={onDone}>
        <p className="connect-panel__note">
          This connector doesn&apos;t exist or isn&apos;t available.
        </p>
      </ConnectShell>
    );
  }

  const { label, auth } = config;

  if (isDone) {
    return (
      <ConnectShell label={label} onDone={onDone}>
        <div className="connect-panel__success">
          <p>{label} connected.</p>
          <button className="pill pill--primary" onClick={onDone} type="button">
            done
          </button>
        </div>
      </ConnectShell>
    );
  }

  if (auth.kind === "oauth") {
    return (
      <ConnectShell
        label={label}
        note={`Sign in with ${auth.provider} to connect.`}
        onDone={onDone}
      >
        <p className="connect-panel__note">
          {auth.provider} sign-in is coming soon. For now, connect this from the Blob
          assistant.
        </p>
      </ConnectShell>
    );
  }

  if (auth.kind === "mcp") {
    return (
      <ConnectShell label={label} note="Add this tool from the Blob assistant." onDone={onDone}>
        <p className="connect-panel__note">
          MCP tools are added by talking to Blob, not from this page.
        </p>
      </ConnectShell>
    );
  }

  return (
    <ConnectShell
      label={label}
      note="Your key is stored securely by Blob and never shared."
      onDone={onDone}
    >
      <form className="connect-panel__form" noValidate onSubmit={handleSubmit}>
        <label className="field">
          <span className="field__label">{auth.keyLabel}</span>
          <input
            autoComplete="off"
            autoFocus
            onChange={(e) => setApiKey(e.target.value)}
            placeholder={auth.placeholder}
            type="password"
            value={apiKey}
          />
        </label>

        <a
          className="connect-panel__key-link"
          href={auth.keyUrl}
          rel="noreferrer"
          target="_blank"
        >
          Get your {auth.keyLabel} ↗
        </a>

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
    </ConnectShell>
  );
}

type ConnectShellProps = {
  label: string;
  note?: string;
  onDone: () => void;
  children: React.ReactNode;
};

function ConnectShell({ label, note, onDone, children }: ConnectShellProps) {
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
        {note ? <p className="connect-panel__note">{note}</p> : null}
      </div>
      {children}
    </section>
  );
}
