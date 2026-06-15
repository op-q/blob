import { useCallback, useEffect, useRef, useState } from "react";
import { AppState } from "react-native";

import { useBlobLiveSession, type LiveEvent } from "./useBlobLiveSession";
import { useBlobVoice } from "../voice/useBlobVoice";
import type { AssistantComponent, BlobFaceState } from "../../types/blob";

type UseBlobSessionParams = {
  accessToken?: string | null;
  isSignedIn: boolean;
  sessionEmail?: string | null;
};

export type BlobSessionState = {
  activity: number;
  components: AssistantComponent[];
  faceState: BlobFaceState;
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

  const handleKnockedOut = useCallback(() => setFaceState("knocked_out"), []);
  const handleListening = useCallback(() => setFaceState("listening"), []);
  const handleProcessing = useCallback(() => setFaceState("thinking"), []);
  const handleSleeping = useCallback(() => setFaceState("sleeping"), []);
  const handleSpeaking = useCallback(() => setFaceState("speaking"), []);
  const handleLiveEvent = useCallback((event: LiveEvent) => {
    const payload = event.payload ?? {};

    if (event.type === "session.created") {
      serverSleepingRef.current = payload.awake !== true;
      if (serverSleepingRef.current) {
        setFaceState("sleeping");
      }
      return;
    }

    if (event.type === "session.status") {
      const nextFaceState = toBlobFaceState(payload.face_state);
      serverSleepingRef.current = payload.awake === false;
      if (nextFaceState) {
        setFaceState(nextFaceState);
      } else if (serverSleepingRef.current) {
        setFaceState("sleeping");
      }
      return;
    }

    if (event.type === "session.awake") {
      serverSleepingRef.current = false;
      setFaceState("waking");
      return;
    }

    if (event.type === "session.sleeping") {
      serverSleepingRef.current = true;
      setComponents([]);
      setFaceState("sleeping");
      return;
    }

    if (event.type === "listening.started") {
      serverSleepingRef.current = false;
      setFaceState("listening");
      return;
    }

    if (event.type === "listening.stopped") {
      if (!serverSleepingRef.current) {
        setFaceState("knocked_out");
      }
      return;
    }

    if (event.type === "face_state.changed") {
      const nextFaceState = toBlobFaceState(payload.face_state);
      if (nextFaceState) {
        serverSleepingRef.current = nextFaceState === "sleeping";
        setFaceState(nextFaceState);
      }
      return;
    }

    if (event.type === "assistant.response") {
      const nextFaceState = toBlobFaceState(payload.face_state);
      const speech = stringValue(payload.speech);

      if (nextFaceState) {
        setFaceState(nextFaceState);
      }

      if (payload.mic_open === true && speech) {
        setPendingSpeech(speech);
      }
      return;
    }

    if (event.type === "assistant.speech.started") {
      setFaceState("speaking");
      return;
    }

    if (event.type === "assistant.speech.ended") {
      if (payload.mic_open === true) {
        setFaceState("listening");
      }
    }
  }, []);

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
    setFaceState("sleeping");
    serverSleepingRef.current = true;
    setPendingSpeech(null);
    clearIdleTimer();
    clearBackgroundSleepTimer();
    sleep().catch(() => undefined);
  }, [clearBackgroundSleepTimer, clearIdleTimer, sessionEmail, sleep]);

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
    setFaceState("waking");
    sendLiveWake();
    await startListening();
  }, [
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
      setFaceState("waiting_for_approval");
      setComponents([
        {
          id: `${Date.now()}`,
          kind: "status",
          label: "Waiting",
          value: "Tell Blob what to do next.",
          tone: "grey"
        }
      ]);
      idleTimerRef.current = setTimeout(() => setFaceState("listening"), 900);
    },
    [clearIdleTimer]
  );

  return {
    activity,
    components,
    faceState,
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
