import { useCallback, useEffect, useRef, useState } from "react";

import { ACCESS_GATE_RESPONSE_SOURCE } from "./blobApi";

export type LiveConnectionState =
  | "disabled"
  | "missing_config"
  | "connecting"
  | "connected"
  | "access_required"
  | "error";

export type LiveEvent = {
  payload?: Record<string, unknown>;
  type: string;
};

type UseBlobLiveSessionParams = {
  accessToken?: string | null;
  enabled: boolean;
  onEvent: (event: LiveEvent) => void;
};

type CreateLiveSessionResponse = {
  events?: unknown;
  session_id?: unknown;
};

const SOCKET_OPEN = 1;
const SOCKET_CLOSING = 2;
type NativeWebSocketConstructor = new (
  url: string,
  protocols: string | string[] | null,
  options: { headers: Record<string, string> } | null
) => WebSocket;

export function useBlobLiveSession({
  accessToken,
  enabled,
  onEvent
}: UseBlobLiveSessionParams) {
  const apiUrl = normalizeApiUrl(process.env.EXPO_PUBLIC_BLOB_API_URL);
  const onEventRef = useRef(onEvent);
  const socketRef = useRef<WebSocket | null>(null);
  const [connectionState, setConnectionState] = useState<LiveConnectionState>(
    enabled ? "connecting" : "disabled"
  );
  const [error, setError] = useState<string | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);

  useEffect(() => {
    onEventRef.current = onEvent;
  }, [onEvent]);

  const closeSocket = useCallback(() => {
    const socket = socketRef.current;
    socketRef.current = null;

    if (socket && socket.readyState < SOCKET_CLOSING) {
      socket.close();
    }
  }, []);

  const sendEvent = useCallback((event: LiveEvent) => {
    const socket = socketRef.current;
    if (!socket || socket.readyState !== SOCKET_OPEN) {
      return false;
    }

    socket.send(JSON.stringify(event));
    return true;
  }, []);

  useEffect(() => {
    closeSocket();
    setSessionId(null);

    if (!enabled) {
      setConnectionState("disabled");
      setError(null);
      return;
    }

    if (!apiUrl) {
      setConnectionState("missing_config");
      setError("Set EXPO_PUBLIC_BLOB_API_URL.");
      return;
    }

    let cancelled = false;
    setConnectionState("connecting");
    setError(null);

    createLiveSession(apiUrl, accessToken)
      .then((session) => {
        if (cancelled) {
          return;
        }

        const nextSessionId = stringValue(session.session_id);
        if (!nextSessionId) {
          throw new Error("Blob API did not return a session id.");
        }

        setSessionId(nextSessionId);
        for (const event of normalizeEvents(session.events)) {
          onEventRef.current(event);
        }

        // React Native supports request headers in its third constructor
        // argument, although the shared DOM TypeScript declaration omits it.
        const NativeWebSocket = WebSocket as unknown as NativeWebSocketConstructor;
        const socket = new NativeWebSocket(
          toWebSocketUrl(apiUrl, nextSessionId),
          null,
          accessToken
            ? { headers: { Authorization: `Bearer ${accessToken}` } }
            : null
        );
        socketRef.current = socket;

        socket.onopen = () => {
          if (cancelled) {
            return;
          }

          setConnectionState("connected");
          setError(null);
        };

        socket.onmessage = (message) => {
          const event = parseLiveEvent(message.data);
          if (event) {
            onEventRef.current(event);
          }
        };

        socket.onerror = () => {
          if (cancelled) {
            return;
          }

          setConnectionState("error");
          setError("Blob live session failed.");
        };

        socket.onclose = () => {
          if (cancelled) {
            return;
          }

          socketRef.current = null;
          setConnectionState("error");
          setError("Blob live session disconnected.");
        };
      })
      .catch((nextError) => {
        if (cancelled) {
          return;
        }

        if (nextError instanceof BlobAccessRequiredError) {
          setConnectionState("access_required");
          setError(nextError.message);
          return;
        }

        setConnectionState("error");
        setError(errorMessage(nextError));
      });

    return () => {
      cancelled = true;
      closeSocket();
    };
  }, [accessToken, apiUrl, closeSocket, enabled]);

  const wake = useCallback(() => sendEvent({ type: "session.wake" }), [sendEvent]);
  const sleep = useCallback(() => sendEvent({ type: "session.sleep" }), [sendEvent]);

  return {
    apiUrl,
    connectionState,
    error,
    hasConfig: Boolean(apiUrl),
    isConnected: connectionState === "connected",
    sendEvent,
    sessionId,
    sleep,
    wake
  };
}

async function createLiveSession(apiUrl: string, accessToken?: string | null) {
  const headers: Record<string, string> = {};

  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`;
  }

  const response = await fetch(`${apiUrl}/v1/sessions`, {
    headers,
    method: "POST"
  });

  const data = (await response.json().catch(() => ({}))) as CreateLiveSessionResponse &
    Record<string, unknown>;

  if (!response.ok) {
    if (stringValue(data.response_source) === ACCESS_GATE_RESPONSE_SOURCE) {
      throw new BlobAccessRequiredError(
        stringValue(data.speech) ?? "An active subscription is required."
      );
    }
    throw new Error(`Blob API returned ${response.status}.`);
  }

  return data;
}

class BlobAccessRequiredError extends Error {}

function normalizeApiUrl(value: string | undefined) {
  const url = value?.trim();
  if (!url) {
    return null;
  }

  return url.replace(/\/$/, "");
}

function toWebSocketUrl(apiUrl: string, sessionId: string) {
  const socketBase = apiUrl.replace(/^http/i, "ws");
  return `${socketBase}/v1/sessions/${sessionId}/stream`;
}

function normalizeEvents(value: unknown) {
  if (!Array.isArray(value)) {
    return [];
  }

  return value.map(normalizeEvent).filter((event): event is LiveEvent => Boolean(event));
}

function parseLiveEvent(value: unknown) {
  if (typeof value !== "string") {
    return null;
  }

  try {
    return normalizeEvent(JSON.parse(value));
  } catch {
    return null;
  }
}

function normalizeEvent(value: unknown): LiveEvent | null {
  if (!value || typeof value !== "object") {
    return null;
  }

  const candidate = value as Record<string, unknown>;
  const type = stringValue(candidate.type);
  if (!type) {
    return null;
  }

  const payload = candidate.payload;
  return {
    payload: payload && typeof payload === "object"
      ? (payload as Record<string, unknown>)
      : undefined,
    type
  };
}

function stringValue(value: unknown) {
  return typeof value === "string" && value.trim() ? value.trim() : null;
}

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "Blob live session failed.";
}
