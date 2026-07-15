import {
  blocksFromPayload,
  faceVisualsFromPayload,
  toBlobFaceState,
  type BlobBlock,
  type BlobFaceState,
  type BlobFaceVisuals
} from "../../types/blob";

export type BlobSpeechAudio = {
  mimeType: string | null;
  provider: string | null;
  uri: string;
};

export type BlobSpeechAudioStatus = {
  provider: string | null;
  status: string | null;
  summary: string | null;
};

export type BlobTurnResult = {
  accessRequired: boolean;
  blocks: BlobBlock[];
  content: string | null;
  currentProject: string | null;
  error: string | null;
  faceState: BlobFaceState | null;
  faceVisuals: BlobFaceVisuals;
  needsConnect: string | null;
  responseSource: string | null;
  speech: string | null;
  speechAudio: BlobSpeechAudio | null;
  speechAudioStatus: BlobSpeechAudioStatus | null;
  transcript: string | null;
  workRun: BlobWorkRun | null;
};

export const ACCESS_GATE_RESPONSE_SOURCE = "server-access-gate";

export type BlobWorkRun = {
  error: string | null;
  id: string;
  latestEvent: BlobWorkRunEvent | null;
  response: BlobTurnResult | null;
  status: string | null;
};

export type BlobWorkRunEvent = {
  message: string | null;
  type: string | null;
};

// expo-audio records `.m4a` on both iOS and Android with HIGH_QUALITY. Whisper
// keys off the filename extension, so the name matters more than the mime type.
const AUDIO_FILE_NAME = "utterance.m4a";
const AUDIO_FILE_TYPE = "audio/m4a";

// Send a captured utterance to the server, which transcribes it (Whisper),
// runs it through Blob, and returns the spoken reply plus face state.
export async function sendAudioTurn(
  apiUrl: string,
  accessToken: string | null | undefined,
  audioUri: string
): Promise<BlobTurnResult> {
  const form = new FormData();
  form.append("audio", {
    name: AUDIO_FILE_NAME,
    type: AUDIO_FILE_TYPE,
    uri: audioUri
  } as unknown as Blob);

  const headers: Record<string, string> = {};
  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`;
  }

  const response = await fetch(`${apiUrl}/v1/audio/message`, {
    body: form,
    headers,
    method: "POST"
  });

  if (!response.ok) {
    throw new Error(`Blob API returned ${response.status}.`);
  }

  const data = (await response.json()) as Record<string, unknown>;
  return parseTurnResult(apiUrl, data, {
    transcript: stringOrNull(data.transcript)
  });
}

export async function sendTextTurn(
  apiUrl: string,
  accessToken: string | null | undefined,
  text: string
): Promise<BlobTurnResult> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json"
  };
  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`;
  }

  const response = await fetch(`${apiUrl}/v1/message`, {
    body: JSON.stringify({ text }),
    headers,
    method: "POST"
  });

  if (!response.ok) {
    throw new Error(`Blob API returned ${response.status}.`);
  }

  const data = (await response.json()) as Record<string, unknown>;
  return parseTurnResult(apiUrl, data, { transcript: text });
}

export async function sendIdleNudge(
  apiUrl: string,
  accessToken: string | null | undefined
): Promise<BlobTurnResult> {
  const headers: Record<string, string> = {};
  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`;
  }

  const response = await fetch(`${apiUrl}/v1/nudge`, {
    headers,
    method: "POST"
  });

  if (!response.ok) {
    throw new Error(`Blob API returned ${response.status}.`);
  }

  const data = (await response.json()) as Record<string, unknown>;
  return parseTurnResult(apiUrl, data, { transcript: null });
}

export async function fetchWorkRun(
  apiUrl: string,
  accessToken: string | null | undefined,
  runId: string
): Promise<BlobWorkRun> {
  const headers: Record<string, string> = {};
  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`;
  }

  const response = await fetch(`${apiUrl}/v1/work/${encodeURIComponent(runId)}`, {
    headers,
    method: "GET"
  });

  const data = (await response.json().catch(() => ({}))) as Record<string, unknown>;

  if (!response.ok) {
    if (isAccessRequiredPayload(data)) {
      return {
        error: stringOrNull(data.speech),
        id: runId,
        latestEvent: null,
        response: parseTurnResult(apiUrl, data, { transcript: null }),
        status: "failed"
      };
    }
    throw new Error(`Blob API returned ${response.status}.`);
  }

  const workRun = parseWorkRun(apiUrl, data);
  if (!workRun) {
    throw new Error("Blob API returned an empty work run.");
  }
  return workRun;
}

export type BlobConnectorInfo = {
  authType: string | null;
  connectProjectId: string | null;
  connectProjectName: string | null;
  connectScope: string | null;
  keyUrl: string | null;
  label: string | null;
  name: string;
  status: string | null;
};

// Server-owned card metadata for one connector. Returns null on any failure so
// the connect prompt can fall back to a plain key card instead of blocking.
export async function fetchConnectorInfo(
  apiUrl: string,
  accessToken: string | null | undefined,
  connector: string
): Promise<BlobConnectorInfo | null> {
  const headers: Record<string, string> = {};
  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`;
  }

  try {
    const response = await fetch(`${apiUrl}/v1/connectors`, {
      headers,
      method: "GET"
    });
    if (!response.ok) {
      return null;
    }

    const data = (await response.json()) as Record<string, unknown>;
    const connectScopes = objectOrNull(data.connect_scopes);
    const connectScope = objectOrNull(connectScopes?.[connector]);
    const rows = Array.isArray(data.connectors) ? data.connectors : [];
    for (const row of rows) {
      const record = objectOrNull(row);
      if (!record || stringOrNull(record.name) !== connector) {
        continue;
      }
      return {
        authType: stringOrNull(record.auth_type),
        connectProjectId: stringOrNull(connectScope?.project_id),
        connectProjectName: stringOrNull(connectScope?.project_name),
        connectScope: stringOrNull(connectScope?.scope),
        keyUrl: stringOrNull(record.key_url),
        label: stringOrNull(record.label),
        name: connector,
        status: stringOrNull(record.status)
      };
    }
    if (connector === "mcp" && connectScope) {
      return {
        authType: "mcp",
        connectProjectId: stringOrNull(connectScope.project_id),
        connectProjectName: stringOrNull(connectScope.project_name),
        connectScope: stringOrNull(connectScope.scope),
        keyUrl: null,
        label: "MCP server",
        name: connector,
        status: null
      };
    }
    return null;
  } catch {
    return null;
  }
}

export type BlobMcpAdmitFields = {
  actions: string;
  command: string;
  docsUrl: string;
  name: string;
  projectId?: string | null;
  url: string;
};

export type BlobMcpAdmitResult = {
  status: string | null;
  turn: BlobTurnResult;
};

// Structured MCP admission: records/evaluates a candidate server-side.
// Execution stays behind the connector policy gate and per-call approvals.
export async function admitMcpConnector(
  apiUrl: string,
  accessToken: string | null | undefined,
  fields: BlobMcpAdmitFields
): Promise<BlobMcpAdmitResult> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json"
  };
  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`;
  }

  const response = await fetch(`${apiUrl}/v1/connectors/mcp/admit`, {
    body: JSON.stringify({
      actions: fields.actions.trim(),
      command: fields.command.trim(),
      docs_url: fields.docsUrl.trim(),
      name: fields.name.trim(),
      project_id: fields.projectId ?? undefined,
      url: fields.url.trim()
    }),
    headers,
    method: "POST"
  });
  const data = (await response.json().catch(() => ({}))) as Record<string, unknown>;

  if (!response.ok) {
    if (isAccessRequiredPayload(data)) {
      return {
        status: "access_required",
        turn: parseTurnResult(apiUrl, data, { transcript: null })
      };
    }
    const detail = stringOrNull(data.detail) ?? `Blob API returned ${response.status}.`;
    throw new Error(detail);
  }

  return {
    status: stringOrNull(data.status),
    turn: parseTurnResult(apiUrl, objectOrNull(data.response) ?? data, {
      transcript: null
    })
  };
}

export async function connectConnector(
  apiUrl: string,
  accessToken: string | null | undefined,
  connector: string,
  key: string,
  projectId?: string | null
): Promise<BlobTurnResult> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json"
  };
  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`;
  }

  const response = await fetch(
    `${apiUrl}/v1/connectors/${encodeURIComponent(connector)}/connect`,
    {
      body: JSON.stringify({ key, project_id: projectId ?? undefined }),
      headers,
      method: "POST"
    }
  );
  const data = (await response.json().catch(() => ({}))) as Record<string, unknown>;

  if (!response.ok) {
    if (isAccessRequiredPayload(data)) {
      return parseTurnResult(apiUrl, data, { transcript: null });
    }
    const detail = stringOrNull(data.detail) ?? `Blob API returned ${response.status}.`;
    throw new Error(detail);
  }

  return parseTurnResult(apiUrl, objectOrNull(data.response) ?? data, {
    transcript: null
  });
}

function parseTurnResult(
  apiUrl: string,
  data: Record<string, unknown>,
  options: { transcript: string | null }
): BlobTurnResult {
  const error = stringOrNull(data.error);
  const speechAudioPayload = objectOrNull(data.speech_audio);
  const speechAudio = parseSpeechAudio(apiUrl, speechAudioPayload);
  const responseSource = stringOrNull(data.response_source);

  return {
    accessRequired: responseSource === ACCESS_GATE_RESPONSE_SOURCE,
    blocks: blocksFromPayload(data),
    content: stringOrNull(data.content),
    currentProject: stringOrNull(data.current_project),
    error,
    faceState: toBlobFaceState(data.face_state),
    faceVisuals: faceVisualsFromPayload(data),
    needsConnect: detectNeedsConnect(data, error, speechAudioPayload),
    responseSource,
    speech: stringOrNull(data.speech),
    speechAudio,
    speechAudioStatus: parseSpeechAudioStatus(speechAudioPayload),
    transcript: options.transcript,
    workRun: parseWorkRun(apiUrl, objectOrNull(data.work_run))
  };
}

function isAccessRequiredPayload(data: Record<string, unknown>) {
  return stringOrNull(data.response_source) === ACCESS_GATE_RESPONSE_SOURCE;
}

function parseWorkRun(
  apiUrl: string,
  value: Record<string, unknown> | null
): BlobWorkRun | null {
  if (!value) {
    return null;
  }
  const responsePayload = objectOrNull(value.response);
  return {
    error: stringOrNull(value.error),
    id: stringOrNull(value.id) ?? "",
    latestEvent: parseWorkRunEvent(objectOrNull(value.latest_event)),
    response: responsePayload
      ? parseTurnResult(apiUrl, responsePayload, { transcript: null })
      : null,
    status: stringOrNull(value.status)
  };
}

function parseWorkRunEvent(value: Record<string, unknown> | null): BlobWorkRunEvent | null {
  if (!value) {
    return null;
  }
  return {
    message: stringOrNull(value.message),
    type: stringOrNull(value.type)
  };
}

// The server can't hear anything until an OpenAI key is connected for Whisper.
// When it says so, surface the single connect button instead of a dead end.
function detectNeedsConnect(
  data: Record<string, unknown>,
  error: string | null,
  speechAudio: Record<string, unknown> | null
): string | null {
  const explicitConnector = stringOrNull(data.needs_connect);
  if (explicitConnector) {
    return explicitConnector;
  }

  if (error && /openai key/i.test(error)) {
    return "codex_cloud";
  }

  return stringOrNull(speechAudio?.needs_connect);
}

function parseSpeechAudio(
  apiUrl: string,
  value: Record<string, unknown> | null
): BlobSpeechAudio | null {
  if (!value || stringOrNull(value.status) !== "ready") {
    return null;
  }

  const url = stringOrNull(value.url);
  if (!url) {
    return null;
  }

  return {
    mimeType: stringOrNull(value.mime_type),
    provider: stringOrNull(value.provider),
    uri: absoluteUrl(apiUrl, url)
  };
}

function parseSpeechAudioStatus(
  value: Record<string, unknown> | null
): BlobSpeechAudioStatus | null {
  if (!value) {
    return null;
  }

  return {
    provider: stringOrNull(value.provider),
    status: stringOrNull(value.status),
    summary: stringOrNull(value.summary)
  };
}

function absoluteUrl(apiUrl: string, url: string) {
  if (/^https?:\/\//i.test(url)) {
    return url;
  }

  if (url.startsWith("/")) {
    return `${apiUrl}${url}`;
  }

  return `${apiUrl}/${url}`;
}

function objectOrNull(value: unknown): Record<string, unknown> | null {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

function stringOrNull(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value.trim() : null;
}
