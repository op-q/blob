export const FACE_STATES = [
  "sleeping",
  "waking",
  "idle",
  "listening",
  "thinking",
  "speaking",
  "happy",
  "confused",
  "concerned",
  "focused",
  "waiting_for_approval",
  "working",
  "error",
  "done"
] as const;

export type FaceState = (typeof FACE_STATES)[number];

export type FaceStateEvent = {
  faceState: FaceState;
  caption?: string;
};
