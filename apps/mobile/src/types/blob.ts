export type BlobFaceState =
  | "sleeping"
  | "waking"
  | "knocked_out"
  | "idle"
  | "listening"
  | "thinking"
  | "speaking"
  | "focused"
  | "working"
  | "waiting_for_approval"
  | "happy"
  | "confused"
  | "concerned"
  | "done"
  | "error";

export type BlobFaceVisuals = {
  blinkSignal?: number;
  energy?: number;
  faceIntensity?: number;
  faceVariant?: string;
  prop?: number;
  quirkSignal?: number;
};

export const BLOB_FACE_STATES: readonly BlobFaceState[] = [
  "sleeping",
  "waking",
  "knocked_out",
  "idle",
  "listening",
  "thinking",
  "speaking",
  "focused",
  "working",
  "waiting_for_approval",
  "happy",
  "confused",
  "concerned",
  "done",
  "error"
];

export function toBlobFaceState(value: unknown): BlobFaceState | null {
  return typeof value === "string" &&
    (BLOB_FACE_STATES as readonly string[]).includes(value)
    ? (value as BlobFaceState)
    : null;
}

// Temporary Blob-summoned prompt surface: a connector card when Blob needs a
// connection, or a muted status pill when it can't reach its server.
// `label`, `authType`, and `keyUrl` are server-owned metadata from
// GET /v1/connectors; the card renders a key field only for api_key auth.
export type BlobPrompt =
  | {
      kind: "connect";
      connector: string;
      label: string;
      authType?: string | null;
      keyUrl?: string | null;
    }
  | { kind: "offline"; label: string };

export type ButtonTone = "grey" | "green" | "red";
