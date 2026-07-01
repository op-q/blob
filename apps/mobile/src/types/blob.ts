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

// The only thing that ever appears on screen besides Blob's face: a single
// button when Blob needs a connection, or a muted status pill when it can't
// reach its server.
export type BlobPrompt =
  | { kind: "connect"; connector: string; label: string }
  | { kind: "offline"; label: string };

export type ButtonTone = "grey" | "green" | "red";

export type AssistantComponent =
  | TextComponent
  | StatusComponent
  | ActionPromptComponent;

export type TextComponent = {
  id: string;
  kind: "text";
  title?: string;
  body: string;
};

export type StatusComponent = {
  id: string;
  kind: "status";
  label: string;
  value?: string;
  tone?: ButtonTone;
};

export type ActionPromptComponent = {
  id: string;
  kind: "action_prompt";
  title: string;
  body: string;
  primaryLabel: string;
  primaryTone?: ButtonTone;
};
