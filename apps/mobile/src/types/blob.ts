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
