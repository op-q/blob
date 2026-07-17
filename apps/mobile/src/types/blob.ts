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

// Structured cards from the server's `blocks` response channel. Additive to
// `content`: a client that never calls `blocksFromPayload` still works off
// `content`/`speech` alone.
export type BlobNewsCard = {
  expandedBody: string;
  kind: "news_card";
  publishedAt: string | null;
  source: string;
  summary: string;
  thumbnail: string | null;
  title: string;
  url: string | null;
};

export type BlobMeterBlock = {
  kind: "meter";
  label: string;
  max: number;
  unit: string | null;
  value: number;
};

export type BlobStatBlock = {
  kind: "stat";
  label: string;
  trend: string | null;
  value: string;
};

export type BlobFeedBlock = {
  children: BlobBlock[];
  kind: "feed";
  title: string | null;
};

export type BlobChoiceItem = {
  detail: string | null;
  id: string;
  label: string;
  status: string | null;
};

export type BlobChoiceListBlock = {
  items: BlobChoiceItem[];
  kind: "choice_list";
  title: string | null;
};

export type BlobBlock =
  | BlobNewsCard
  | BlobMeterBlock
  | BlobStatBlock
  | BlobFeedBlock
  | BlobChoiceListBlock;

// One server-payload → block-list mapping, mirroring `faceVisualsFromPayload`
// above: shared by the live WebSocket events and REST turn responses. Unknown
// or malformed entries are dropped rather than surfaced, so one bad card
// never blanks the whole feed.
export function blocksFromPayload(payload: Record<string, unknown>): BlobBlock[] {
  const raw = Array.isArray(payload.blocks) ? payload.blocks : [];
  return raw
    .map(parseBlock)
    .filter((block): block is BlobBlock => block !== null);
}

function parseBlock(value: unknown): BlobBlock | null {
  if (!value || typeof value !== "object") {
    return null;
  }
  const record = value as Record<string, unknown>;

  switch (record.type) {
    case "news_card":
      return {
        expandedBody: blockText(record.expanded_body),
        kind: "news_card",
        publishedAt: optionalBlockText(record.published_at),
        source: blockText(record.source),
        summary: blockText(record.summary),
        thumbnail: optionalBlockText(record.thumbnail),
        title: blockText(record.title),
        url: optionalBlockText(record.url)
      };
    case "meter":
      return {
        kind: "meter",
        label: blockText(record.label),
        max: blockNumber(record.max),
        unit: optionalBlockText(record.unit),
        value: blockNumber(record.value)
      };
    case "stat":
      return {
        kind: "stat",
        label: blockText(record.label),
        trend: optionalBlockText(record.trend),
        value: blockText(record.value)
      };
    case "feed":
      return {
        children: Array.isArray(record.children)
          ? record.children
              .map(parseBlock)
              .filter((block): block is BlobBlock => block !== null)
          : [],
        kind: "feed",
        title: optionalBlockText(record.title)
      };
    case "choice_list":
      return {
        items: Array.isArray(record.items)
          ? record.items
              .map(parseChoiceItem)
              .filter((item): item is BlobChoiceItem => item !== null)
          : [],
        kind: "choice_list",
        title: optionalBlockText(record.title)
      };
    default:
      return null;
  }
}

function parseChoiceItem(value: unknown): BlobChoiceItem | null {
  if (!value || typeof value !== "object") {
    return null;
  }
  const record = value as Record<string, unknown>;
  const id = blockText(record.id);
  const label = blockText(record.label);
  if (!id || !label) {
    return null;
  }
  return {
    detail: optionalBlockText(record.detail),
    id,
    label,
    status: optionalBlockText(record.status)
  };
}

function blockText(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function optionalBlockText(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value : null;
}

function blockNumber(value: unknown): number {
  return typeof value === "number" && Number.isFinite(value) ? value : 0;
}

// Temporary Blob-summoned prompt surface: a connector card when Blob needs a
// connection, an account-access card when Blob is forced asleep, or a muted
// status pill when it can't reach its server.
// `label`, `authType`, and `keyUrl` are server-owned metadata from
// GET /v1/connectors; the card renders a key field only for api_key auth.
export type BlobPrompt =
  | {
      kind: "connect";
      connector: string;
      label: string;
      authType?: string | null;
      projectId?: string | null;
      projectName?: string | null;
      scope?: string | null;
      keyUrl?: string | null;
    }
  | { kind: "subscription"; label: string }
  | { kind: "offline"; label: string };

export type ButtonTone = "grey" | "green" | "red";
