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

// One server-payload → visuals mapping shared by the live WebSocket events and
// REST turn responses, so both paths drive the Rive face identically.
export function faceVisualsFromPayload(
  payload: Record<string, unknown>
): BlobFaceVisuals {
  const energy = numberValue(payload.energy, 0, 1);
  const prop = integerValue(payload.prop, 0, 7);
  const faceIntensity =
    numberValue(payload.face_intensity, 0, 1) ??
    numberValue(payload.faceIntensity, 0, 1) ??
    numberValue(payload.mood_intensity, 0, 1);
  const faceVariant =
    visualStringValue(payload.face_variant) ?? visualStringValue(payload.faceVariant);
  const blinkSignal = triggerSignal(payload.blink);
  const quirkSignal = triggerSignal(payload.quirk);
  const visuals: BlobFaceVisuals = {};

  if (energy !== undefined) {
    visuals.energy = energy;
  }

  if (prop !== undefined) {
    visuals.prop = prop;
  }

  if (faceIntensity !== undefined) {
    visuals.faceIntensity = faceIntensity;
  }

  if (faceVariant) {
    visuals.faceVariant = faceVariant;
  }

  if (blinkSignal !== undefined) {
    visuals.blinkSignal = blinkSignal;
  }

  if (quirkSignal !== undefined) {
    visuals.quirkSignal = quirkSignal;
  }

  return visuals;
}

function numberValue(
  value: unknown,
  min = Number.NEGATIVE_INFINITY,
  max = Number.POSITIVE_INFINITY
) {
  const number =
    typeof value === "number"
      ? value
      : typeof value === "string" && value.trim()
        ? Number(value)
        : Number.NaN;

  if (!Number.isFinite(number)) {
    return undefined;
  }

  return Math.max(min, Math.min(max, number));
}

function integerValue(value: unknown, min: number, max: number) {
  const number = numberValue(value, min, max);
  return number === undefined ? undefined : Math.round(number);
}

function triggerSignal(value: unknown) {
  if (value === true) {
    return Date.now();
  }

  return numberValue(value);
}

function visualStringValue(value: unknown) {
  return typeof value === "string" && value.trim() ? value.trim() : null;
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
