import { useCallback, useEffect, useRef, useState } from "react";
import { AppState, Linking } from "react-native";

import { sendAudioTurn, sendTextTurn, type BlobSpeechAudioStatus } from "./blobApi";
import { useBlobLiveSession, type LiveEvent } from "./useBlobLiveSession";
import { useBlobVoice } from "../voice/useBlobVoice";
import {
  toBlobFaceState,
  type BlobFaceState,
  type BlobFaceVisuals,
  type BlobPrompt
} from "../../types/blob";

type UseBlobSessionParams = {
  accessToken?: string | null;
  isSignedIn: boolean;
  sessionEmail?: string | null;
};

export type BlobSessionState = {
  activity: number;
  currentProject: string | null;
  faceState: BlobFaceState;
  faceVisuals: BlobFaceVisuals;
  prompt: BlobPrompt | null;
  pressBlob: () => Promise<void>;
  sendTextMessage: (text: string) => Promise<void>;
  sleepBlob: () => Promise<void>;
  triggerConnect: () => void;
  wakeBlob: () => Promise<void>;
};

const BACKGROUND_SLEEP_MS = 15 * 60 * 1000;
const DEFAULT_WEB_URL = "https://blob.lifbom.com";
const MIC_ENABLED = false;

export function useBlobSession({
  accessToken,
  isSignedIn,
  sessionEmail
}: UseBlobSessionParams): BlobSessionState {
  const [faceState, setFaceState] = useState<BlobFaceState>("sleeping");
  const [currentProject, setCurrentProject] = useState<string | null>(null);
  const [faceVisuals, setFaceVisuals] = useState<BlobFaceVisuals>({});
  const [prompt, setPrompt] = useState<BlobPrompt | null>(null);
  const [pendingSpeech, setPendingSpeech] = useState<string | null>(null);
  const idleTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const backgroundSleepTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const serverSleepingRef = useRef(true);
  const voiceModeRef = useRef("sleeping");
  // Set once the voice hook exists so `onUtterance` can reach the turn handler
  // without a render-order cycle (the handler needs speakAssistant/startListening).
  const runVoiceTurnRef = useRef<(audioUri: string) => void>(() => undefined);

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
      setPrompt(null);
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
    enabled: isSignedIn && MIC_ENABLED,
    onEvent: handleLiveEvent
  });
  const {
    apiUrl,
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
    onSpeaking: handleSpeaking,
    onUtterance: (audioUri) => runVoiceTurnRef.current(audioUri)
  });
  const { activity, knockOut, mode, sleep, speakAssistant, startListening } = voice;

  useEffect(() => {
    voiceModeRef.current = mode;
  }, [mode]);

  const resumeListening = useCallback(() => {
    if (!isSignedIn || !MIC_ENABLED) {
      return;
    }

    startListening().catch(() => undefined);
  }, [isSignedIn, startListening]);

  const settleAfterSpeech = useCallback(() => {
    sendLiveEvent({ type: "assistant.speech.ended" });
    if (MIC_ENABLED) {
      resumeListening();
      return;
    }

    knockOut().catch(() => applyFaceState("knocked_out"));
  }, [applyFaceState, knockOut, resumeListening, sendLiveEvent]);

  const noteSpeechAudioFallback = useCallback((
    hasGeneratedAudio: boolean,
    status: BlobSpeechAudioStatus | null
  ) => {
    if (hasGeneratedAudio) {
      setPrompt((current) =>
        current?.label.startsWith("elevenlabs ") ? null : current
      );
      return;
    }

    const statusLabel = status?.status ? `elevenlabs ${status.status}` : "elevenlabs missing";
    setPrompt({
      kind: "offline",
      label: status?.summary ?? statusLabel
    });
  }, []);

  // One full conversational turn: the captured utterance goes to the server
  // (transcribe -> Blob), Blob speaks the reply, then the mic reopens. This is
  // the loop that makes "you talk, it listens, it talks back" actually work.
  const runVoiceTurn = useCallback(
    async (audioUri: string) => {
      if (!apiUrl) {
        resumeListening();
        return;
      }

      applyFaceState("thinking");

      try {
        const result = await sendAudioTurn(apiUrl, accessToken, audioUri);

        if (result.needsConnect) {
          setPrompt({
            connector: result.needsConnect,
            kind: "connect",
            label: "connect"
          });
        } else if (!result.error) {
          setPrompt((current) => (current?.kind === "connect" ? null : current));
        }

        if (result.faceState) {
          applyFaceState(result.faceState);
        }
        setCurrentProject(result.currentProject);

        if (result.speech) {
          noteSpeechAudioFallback(Boolean(result.speechAudio), result.speechAudioStatus);
          speakAssistant(result.speech, {
            audio: result.speechAudio,
            onEnd: settleAfterSpeech,
            onStart: () => sendLiveEvent({ type: "assistant.speech.started" })
          });
          return;
        }

        resumeListening();
      } catch {
        applyFaceState("error");
        speakAssistant("I glitched for a second there. Say that again?", {
          onEnd: () => resumeListening()
        });
      }
    },
    [
      accessToken,
      apiUrl,
      applyFaceState,
      noteSpeechAudioFallback,
      settleAfterSpeech,
      resumeListening,
      sendLiveEvent,
      speakAssistant
    ]
  );

  const sendTextMessage = useCallback(
    async (text: string) => {
      const message = text.trim();
      if (!isSignedIn || !message) {
        return;
      }

      if (!apiUrl) {
        setPrompt({ kind: "offline", label: "set EXPO_PUBLIC_BLOB_API_URL" });
        return;
      }

      clearIdleTimer();
      await knockOut();
      applyFaceState("thinking");

      try {
        const result = await sendTextTurn(apiUrl, accessToken, message);

        if (result.needsConnect) {
          setPrompt({
            connector: result.needsConnect,
            kind: "connect",
            label: "connect"
          });
        } else if (!result.error) {
          setPrompt((current) => (current?.kind === "connect" ? null : current));
        }

        if (result.faceState) {
          applyFaceState(result.faceState);
        }
        setCurrentProject(result.currentProject);

        if (result.speech) {
          noteSpeechAudioFallback(Boolean(result.speechAudio), result.speechAudioStatus);
          speakAssistant(result.speech, {
            audio: result.speechAudio,
            onEnd: settleAfterSpeech,
            onStart: () => sendLiveEvent({ type: "assistant.speech.started" })
          });
          return;
        }

        resumeListening();
      } catch {
        applyFaceState("error");
        speakAssistant("I glitched on that typed note. Try it again?", {
          onEnd: () => resumeListening()
        });
      }
    },
    [
      accessToken,
      apiUrl,
      applyFaceState,
      clearIdleTimer,
      isSignedIn,
      knockOut,
      noteSpeechAudioFallback,
      resumeListening,
      sendLiveEvent,
      settleAfterSpeech,
      speakAssistant
    ]
  );

  useEffect(() => {
    runVoiceTurnRef.current = runVoiceTurn;
  }, [runVoiceTurn]);

  useEffect(() => {
    setPrompt(null);
    setCurrentProject(null);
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
      setPrompt({ kind: "offline", label: "set EXPO_PUBLIC_BLOB_API_URL" });
      return;
    }

    if (liveConnectionState === "error") {
      setPrompt({ kind: "offline", label: liveError ?? "Blob is offline" });
      return;
    }

    if (liveConnectionState === "connected") {
      setPrompt((current) => (current?.kind === "offline" ? null : current));
    }
  }, [isSignedIn, liveConnectionState, liveError]);

  useEffect(() => {
    if (!pendingSpeech || !isSignedIn) {
      return;
    }

    const speech = pendingSpeech;
    setPendingSpeech(null);
    speakAssistant(speech, {
      onEnd: settleAfterSpeech,
      onStart: () => sendLiveEvent({ type: "assistant.speech.started" })
    });
  }, [isSignedIn, pendingSpeech, sendLiveEvent, settleAfterSpeech, speakAssistant]);

  useEffect(() => {
    return () => {
      clearIdleTimer();
      clearBackgroundSleepTimer();
    };
  }, [clearBackgroundSleepTimer, clearIdleTimer]);

  const wakeBlob = useCallback(async () => {
    if (!MIC_ENABLED) {
      return;
    }

    if (!isSignedIn || (mode !== "sleeping" && mode !== "knocked_out")) {
      return;
    }

    clearIdleTimer();
    clearBackgroundSleepTimer();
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
    if (!MIC_ENABLED) {
      return;
    }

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
    setPrompt(null);
    sendLiveSleep();
    await sleep();
  }, [clearBackgroundSleepTimer, clearIdleTimer, isSignedIn, sendLiveSleep, sleep]);

  const triggerConnect = useCallback(() => {
    if (prompt?.kind !== "connect") {
      return;
    }

    const base = (process.env.EXPO_PUBLIC_BLOB_WEB_URL || DEFAULT_WEB_URL).replace(
      /\/$/,
      ""
    );
    // The key is entered on the web form and posted straight to the user's own
    // server; it never passes through the app or blob.lifbom.com.
    Linking.openURL(
      `${base}/?connect=${encodeURIComponent(prompt.connector)}`
    ).catch(() => undefined);
  }, [prompt]);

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

  return {
    activity,
    currentProject,
    faceState,
    faceVisuals,
    prompt,
    pressBlob,
    sendTextMessage,
    sleepBlob,
    triggerConnect,
    wakeBlob
  };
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

function stringValue(value: unknown) {
  return typeof value === "string" && value.trim() ? value.trim() : null;
}
