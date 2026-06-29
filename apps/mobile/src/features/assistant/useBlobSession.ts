import { useCallback, useEffect, useRef, useState } from "react";
import { AppState } from "react-native";

import { useBlobLiveSession, type LiveEvent } from "./useBlobLiveSession";
import { useBlobVoice } from "../voice/useBlobVoice";
import type {
  AssistantComponent,
  BlobFaceState,
  BlobFaceVisuals
} from "../../types/blob";

type UseBlobSessionParams = {
  accessToken?: string | null;
  isSignedIn: boolean;
  sessionEmail?: string | null;
};

export type BlobSessionState = {
  activity: number;
  components: AssistantComponent[];
  faceState: BlobFaceState;
  faceVisuals: BlobFaceVisuals;
  handleComponentAction: (component: AssistantComponent) => void;
  pressBlob: () => Promise<void>;
  sleepBlob: () => Promise<void>;
  wakeBlob: () => Promise<void>;
};

const BACKGROUND_SLEEP_MS = 15 * 60 * 1000;

export function useBlobSession({
  accessToken,
  isSignedIn,
  sessionEmail
}: UseBlobSessionParams): BlobSessionState {
  const [faceState, setFaceState] = useState<BlobFaceState>("sleeping");
  const [faceVisuals, setFaceVisuals] = useState<BlobFaceVisuals>({});
  const [components, setComponents] = useState<AssistantComponent[]>([]);
  const [pendingSpeech, setPendingSpeech] = useState<string | null>(null);
  const idleTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const backgroundSleepTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const serverSleepingRef = useRef(true);
  const voiceModeRef = useRef("sleeping");

  const clearIdleTimer = useCallback(() => {
    if (!idleTimerRef.current) {
      return;
    }

    clearTimeout(idleTimerRef.current);
    idleTimerRef.current = null;
  }, []);

  const clearBackgroundSleepTimer = useCallback(() => {
    if (!backgroundSleepTimerRef.current) {
      return;
    }

    clearTimeout(backgroundSleepTimerRef.current);
    backgroundSleepTimerRef.current = null;
  }, []);

  const applyFaceState = useCallback(
    (nextFaceState: BlobFaceState, nextVisuals: BlobFaceVisuals = {}) => {
      setFaceState(nextFaceState);
      setFaceVisuals(nextVisuals);
    },
    []
  );
  const handleKnockedOut = useCallback(
    () => applyFaceState("knocked_out"),
    [applyFaceState]
  );
  const handleListening = useCallback(
    () => applyFaceState("listening"),
    [applyFaceState]
  );
  const handleProcessing = useCallback(
    () => applyFaceState("thinking"),
    [applyFaceState]
  );
  const handleSleeping = useCallback(
    () => applyFaceState("sleeping"),
    [applyFaceState]
  );
  const handleSpeaking = useCallback(
    () => applyFaceState("speaking"),
    [applyFaceState]
  );
  const handleLiveEvent = useCallback((event: LiveEvent) => {
    const payload = event.payload ?? {};

    if (event.type === "session.created") {
      serverSleepingRef.current = payload.awake !== true;
      if (serverSleepingRef.current) {
        applyFaceState("sleeping", faceVisualsFromPayload(payload));
      }
      return;
    }

    if (event.type === "session.status") {
      const nextFaceState = toBlobFaceState(payload.face_state);
      serverSleepingRef.current = payload.awake === false;
      if (nextFaceState) {
        applyFaceState(nextFaceState, faceVisualsFromPayload(payload));
      } else if (serverSleepingRef.current) {
        applyFaceState("sleeping");
      }
      return;
    }

    if (event.type === "session.awake") {
      serverSleepingRef.current = false;
      applyFaceState("waking", faceVisualsFromPayload(payload));
      return;
    }

    if (event.type === "session.sleeping") {
      serverSleepingRef.current = true;
      setComponents([]);
      applyFaceState("sleeping", faceVisualsFromPayload(payload));
      return;
    }

    if (event.type === "listening.started") {
      serverSleepingRef.current = false;
      applyFaceState("listening", faceVisualsFromPayload(payload));
      return;
    }

    if (event.type === "listening.stopped") {
      if (!serverSleepingRef.current) {
        applyFaceState("knocked_out", faceVisualsFromPayload(payload));
      }
      return;
    }

    if (event.type === "face_state.changed") {
      const nextFaceState = toBlobFaceState(payload.face_state);
      if (nextFaceState) {
        serverSleepingRef.current = nextFaceState === "sleeping";
        applyFaceState(nextFaceState, faceVisualsFromPayload(payload));
      }
      return;
    }

    if (event.type === "assistant.response") {
      const nextFaceState = toBlobFaceState(payload.face_state);
      const speech = stringValue(payload.speech);

      if (nextFaceState) {
        applyFaceState(nextFaceState, faceVisualsFromPayload(payload));
      }

      if (payload.mic_open === true && speech) {
        setPendingSpeech(speech);
      }
      return;
    }

    if (event.type === "assistant.speech.started") {
      applyFaceState("speaking", faceVisualsFromPayload(payload));
      return;
    }

    if (event.type === "assistant.speech.ended") {
      if (payload.mic_open === true) {
        applyFaceState("listening", faceVisualsFromPayload(payload));
      }
    }
  }, [applyFaceState]);

  const live = useBlobLiveSession({
    accessToken,
    enabled: isSignedIn,
    onEvent: handleLiveEvent
  });
  const {
    connectionState: liveConnectionState,
    error: liveError,
    sendEvent: sendLiveEvent,
    sleep: sendLiveSleep,
    wake: sendLiveWake
  } = live;

  const voice = useBlobVoice({
    enabled: isSignedIn,
    onKnockedOut: handleKnockedOut,
    onListening: handleListening,
    onProcessing: handleProcessing,
    onSleeping: handleSleeping,
    onSpeaking: handleSpeaking
  });
  const { activity, knockOut, mode, sleep, speakAssistant, startListening } = voice;

  useEffect(() => {
    voiceModeRef.current = mode;
  }, [mode]);

  useEffect(() => {
    setComponents([]);
    applyFaceState("sleeping");
    serverSleepingRef.current = true;
    setPendingSpeech(null);
    clearIdleTimer();
    clearBackgroundSleepTimer();
    sleep().catch(() => undefined);
  }, [applyFaceState, clearBackgroundSleepTimer, clearIdleTimer, sessionEmail, sleep]);

  useEffect(() => {
    if (!isSignedIn) {
      return;
    }

    if (liveConnectionState === "missing_config") {
      setComponents([
        {
          id: "live-status",
          kind: "status",
          label: "Server missing",
          value: "Set EXPO_PUBLIC_BLOB_API_URL.",
          tone: "grey"
        }
      ]);
      return;
    }

    if (liveConnectionState === "error") {
      setComponents([
        {
          id: "live-status",
          kind: "status",
          label: "Server offline",
          value: liveError ?? "Blob live session failed.",
          tone: "red"
        }
      ]);
      return;
    }

    if (liveConnectionState === "connected") {
      setComponents((currentComponents) =>
        currentComponents.filter((component) => component.id !== "live-status")
      );
    }
  }, [isSignedIn, liveConnectionState, liveError]);

  useEffect(() => {
    if (!pendingSpeech || !isSignedIn) {
      return;
    }

    const speech = pendingSpeech;
    setPendingSpeech(null);
    speakAssistant(speech, {
      onEnd: () => sendLiveEvent({ type: "assistant.speech.ended" }),
      onStart: () => sendLiveEvent({ type: "assistant.speech.started" })
    });
  }, [isSignedIn, pendingSpeech, sendLiveEvent, speakAssistant]);

  useEffect(() => {
    return () => {
      clearIdleTimer();
      clearBackgroundSleepTimer();
    };
  }, [clearBackgroundSleepTimer, clearIdleTimer]);

  const wakeBlob = useCallback(async () => {
    if (!isSignedIn || (mode !== "sleeping" && mode !== "knocked_out")) {
      return;
    }

    clearIdleTimer();
    clearBackgroundSleepTimer();
    setComponents([]);
    applyFaceState("waking");
    sendLiveWake();
    await startListening();
  }, [
    applyFaceState,
    clearBackgroundSleepTimer,
    clearIdleTimer,
    isSignedIn,
    mode,
    sendLiveWake,
    startListening
  ]);

  const knockOutBlob = useCallback(async () => {
    if (!isSignedIn || mode === "sleeping" || mode === "knocked_out") {
      return;
    }

    clearIdleTimer();
    await knockOut();
  }, [clearIdleTimer, isSignedIn, knockOut, mode]);

  const pressBlob = useCallback(async () => {
    if (!isSignedIn) {
      return;
    }

    if (mode === "sleeping" || mode === "knocked_out") {
      await wakeBlob();
      return;
    }

    await knockOutBlob();
  }, [isSignedIn, knockOutBlob, mode, wakeBlob]);

  const sleepBlob = useCallback(async () => {
    if (!isSignedIn) {
      return;
    }

    clearIdleTimer();
    clearBackgroundSleepTimer();
    setComponents([]);
    sendLiveSleep();
    await sleep();
  }, [clearBackgroundSleepTimer, clearIdleTimer, isSignedIn, sendLiveSleep, sleep]);

  useEffect(() => {
    const subscription = AppState.addEventListener("change", (nextState) => {
      if (!isSignedIn) {
        return;
      }

      if (nextState === "active") {
        clearBackgroundSleepTimer();
        return;
      }

      if (voiceModeRef.current !== "sleeping") {
        knockOutBlob().catch(() => undefined);
      }

      clearBackgroundSleepTimer();
      backgroundSleepTimerRef.current = setTimeout(() => {
        sleepBlob().catch(() => undefined);
      }, BACKGROUND_SLEEP_MS);
    });

    return () => subscription.remove();
  }, [clearBackgroundSleepTimer, isSignedIn, knockOutBlob, sleepBlob]);

  const handleComponentAction = useCallback(
    (component: AssistantComponent) => {
      clearIdleTimer();
      applyFaceState("waiting_for_approval");
      setComponents([
        {
          id: `${Date.now()}`,
          kind: "status",
          label: "Waiting",
          value: "Tell Blob what to do next.",
          tone: "grey"
        }
      ]);
      idleTimerRef.current = setTimeout(() => applyFaceState("listening"), 900);
    },
    [applyFaceState, clearIdleTimer]
  );

  return {
    activity,
    components,
    faceState,
    faceVisuals,
    handleComponentAction,
    pressBlob,
    sleepBlob,
    wakeBlob
  };
}

const FACE_STATES = new Set<BlobFaceState>([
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
]);

function toBlobFaceState(value: unknown): BlobFaceState | null {
  if (typeof value !== "string") {
    return null;
  }

  return FACE_STATES.has(value as BlobFaceState) ? (value as BlobFaceState) : null;
}

function stringValue(value: unknown) {
  return typeof value === "string" && value.trim() ? value.trim() : null;
}

function faceVisualsFromPayload(payload: Record<string, unknown>): BlobFaceVisuals {
  const energy = numberValue(payload.energy, 0, 1);
  const prop = integerValue(payload.prop, 0, 7);
  const faceIntensity =
    numberValue(payload.face_intensity, 0, 1) ??
    numberValue(payload.faceIntensity, 0, 1) ??
    numberValue(payload.mood_intensity, 0, 1);
  const faceVariant = stringValue(payload.face_variant) ?? stringValue(payload.faceVariant);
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
