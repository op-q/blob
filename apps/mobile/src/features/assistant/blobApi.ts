import { toBlobFaceState, type BlobFaceState } from "../../types/blob";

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
  currentProject: string | null;
  error: string | null;
  faceState: BlobFaceState | null;
  needsConnect: string | null;
  speech: string | null;
  speechAudio: BlobSpeechAudio | null;
  speechAudioStatus: BlobSpeechAudioStatus | null;
  transcript: string | null;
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
  const error = stringOrNull(data.error);
  const speechAudioPayload = objectOrNull(data.speech_audio);
  const speechAudio = parseSpeechAudio(apiUrl, speechAudioPayload);

  return {
    currentProject: stringOrNull(data.current_project),
    error,
    faceState: toBlobFaceState(data.face_state),
    needsConnect: detectNeedsConnect(data, error, speechAudioPayload),
    speech: stringOrNull(data.speech),
    speechAudio,
    speechAudioStatus: parseSpeechAudioStatus(speechAudioPayload),
    transcript: stringOrNull(data.transcript)
  };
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
  const speechAudioPayload = objectOrNull(data.speech_audio);

  return {
    currentProject: stringOrNull(data.current_project),
    error: stringOrNull(data.error),
    faceState: toBlobFaceState(data.face_state),
    needsConnect: detectNeedsConnect(data, stringOrNull(data.error), speechAudioPayload),
    speech: stringOrNull(data.speech),
    speechAudio: parseSpeechAudio(apiUrl, speechAudioPayload),
    speechAudioStatus: parseSpeechAudioStatus(speechAudioPayload),
    transcript: text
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
