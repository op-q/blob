import { useCallback, useEffect, useRef, useState } from "react";
import { AppState } from "react-native";

import {
  ACCESS_GATE_RESPONSE_SOURCE,
  admitMcpConnector,
  connectConnector,
  fetchConnectorInfo,
  fetchWorkRun,
  sendAudioTurn,
  sendIdleNudge,
  sendTextTurn,
  type BlobMcpAdmitFields,
  type BlobSpeechAudioStatus,
  type BlobTurnResult,
  type BlobWorkRun
} from "./blobApi";
import { useBlobLiveSession, type LiveEvent } from "./useBlobLiveSession";
import { useBlobVoice } from "../voice/useBlobVoice";
import {
  faceVisualsFromPayload,
  toBlobFaceState,
  type BlobBlock,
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
  lastTurn: BlobLastTurn | null;
  prompt: BlobPrompt | null;
  pressBlob: () => Promise<void>;
  sendTextMessage: (text: string) => Promise<void>;
  sleepBlob: () => Promise<void>;
  triggerConnect: (
    connector: string,
    key: string,
    projectId?: string | null
  ) => Promise<void>;
  triggerMcpAdmit: (fields: BlobMcpAdmitFields) => Promise<void>;
  wakeBlob: () => Promise<void>;
};

export type BlobLastTurn = {
  blobText: string;
  blocks: BlobBlock[];
  content: string | null;
  responseSource: string | null;
  userText: string | null;
  workMessage: string | null;
  workRunId: string | null;
  workStatus: string | null;
};

const BACKGROUND_SLEEP_MS = 15 * 60 * 1000;
const MIC_ENABLED = process.env.EXPO_PUBLIC_BLOB_MIC !== "off";
const DEFAULT_IDLE_NUDGE_MS = 45 * 1000;
const MAX_IDLE_NUDGES = 2;
const IDLE_NUDGE_MS = configuredIdleNudgeMs();

export function useBlobSession({
  accessToken,
  isSignedIn,
  sessionEmail
}: UseBlobSessionParams): BlobSessionState {
  const [faceState, setFaceState] = useState<BlobFaceState>("sleeping");
  const [currentProject, setCurrentProject] = useState<string | null>(null);
  const [faceVisuals, setFaceVisuals] = useState<BlobFaceVisuals>({});
  const [lastTurn, setLastTurn] = useState<BlobLastTurn | null>(null);
  const [prompt, setPrompt] = useState<BlobPrompt | null>(null);
  const [pendingSpeech, setPendingSpeech] = useState<string | null>(null);
  const idleTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const workPollTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const backgroundSleepTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const activeWorkRunIdRef = useRef<string | null>(null);
  const serverSleepingRef = useRef(true);
  const voiceModeRef = useRef("sleeping");
  const idleNudgeCountRef = useRef(0);
  const runIdleNudgeRef = useRef<() => void>(() => undefined);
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

  const clearWorkPollTimer = useCallback(() => {
    if (!workPollTimerRef.current) {
      return;
    }

    clearTimeout(workPollTimerRef.current);
    workPollTimerRef.current = null;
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

    if (payload.response_source === ACCESS_GATE_RESPONSE_SOURCE) {
      serverSleepingRef.current = true;
      setPrompt({
        kind: "subscription",
        label: stringValue(payload.speech) ?? "An active subscription is required."
      });
      applyFaceState("sleeping", faceVisualsFromPayload(payload));
      return;
    }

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
    enabled: isSignedIn && MIC_ENABLED && prompt?.kind !== "subscription",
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
    enabled: isSignedIn && prompt?.kind !== "subscription",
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

  const forceAccessSleep = useCallback(async () => {
    clearIdleTimer();
    clearWorkPollTimer();
    activeWorkRunIdRef.current = null;
    serverSleepingRef.current = true;
    sendLiveSleep();
    await sleep();
    applyFaceState("sleeping");
  }, [
    applyFaceState,
    clearIdleTimer,
    clearWorkPollTimer,
    sendLiveSleep,
    sleep
  ]);

  const scheduleIdleNudge = useCallback(() => {
    clearIdleTimer();
    if (
      !isSignedIn ||
      !apiUrl ||
      activeWorkRunIdRef.current !== null ||
      voiceModeRef.current === "sleeping" ||
      prompt?.kind === "connect" ||
      prompt?.kind === "subscription" ||
      idleNudgeCountRef.current >= MAX_IDLE_NUDGES
    ) {
      return;
    }

    idleTimerRef.current = setTimeout(() => {
      runIdleNudgeRef.current();
    }, IDLE_NUDGE_MS);
  }, [apiUrl, clearIdleTimer, isSignedIn, prompt]);

  const resumeListening = useCallback(() => {
    if (!isSignedIn || !MIC_ENABLED || prompt?.kind === "subscription") {
      return;
    }

    startListening().catch(() => undefined);
  }, [isSignedIn, prompt, startListening]);

  const settleAfterSpeech = useCallback(() => {
    sendLiveEvent({ type: "assistant.speech.ended" });
    if (MIC_ENABLED) {
      resumeListening();
      return;
    }

    knockOut().catch(() => applyFaceState("knocked_out"));
    if (activeWorkRunIdRef.current) {
      return;
    }
    scheduleIdleNudge();
  }, [
    applyFaceState,
    knockOut,
    resumeListening,
    scheduleIdleNudge,
    sendLiveEvent
  ]);

  const noteSpeechAudioFallback = useCallback((
    hasGeneratedAudio: boolean,
    status: BlobSpeechAudioStatus | null
  ) => {
    // needs_config (provider not set up) and disabled (turned off on the
    // server) are intentional device-voice fallbacks, not outages — no pill.
    if (
      hasGeneratedAudio ||
      status?.status === "needs_config" ||
      status?.status === "disabled"
    ) {
      setPrompt((current) =>
        current?.kind === "offline" && current.label.startsWith("voice ")
          ? null
          : current
      );
      return;
    }

    const provider = status?.provider ?? "server";
    const statusLabel = `voice ${status?.status ?? "missing"} (${provider})`;
    setPrompt((current) =>
      current?.kind === "subscription"
        ? current
        : {
            kind: "offline",
            label: status?.summary ?? statusLabel
          }
    );
  }, []);

  const applyResultPrompt = useCallback((result: BlobTurnResult) => {
    if (result.accessRequired) {
      setPrompt({
        kind: "subscription",
        label: result.speech ?? "An active subscription is required."
      });
      return;
    }

    if (result.needsConnect) {
      const connector = result.needsConnect;
      setPrompt({
        authType: connector === "mcp" ? "mcp" : undefined,
        connector,
        kind: "connect",
        label: connector === "mcp" ? "MCP server" : connector.replace(/_/g, " ")
      });
      if (!apiUrl) {
        return;
      }
      // Enrich the card with server-owned label/auth metadata; keep the plain
      // key card if the lookup fails or the prompt moved on meanwhile.
      fetchConnectorInfo(apiUrl, accessToken, connector).then((info) => {
        if (!info) {
          return;
        }
        setPrompt((current) =>
          current?.kind === "connect" && current.connector === connector
            ? {
                authType: info.authType,
                connector,
                keyUrl: info.keyUrl,
                kind: "connect",
                label: info.label ?? current.label,
                projectId: info.connectProjectId,
                projectName: info.connectProjectName,
                scope: info.connectScope
              }
            : current
        );
      });
    } else if (!result.error) {
      setPrompt((current) => (current?.kind === "connect" ? null : current));
    }
  }, [accessToken, apiUrl]);

  const showTurnResult = useCallback((
    result: BlobTurnResult,
    userText: string | null,
    workRun: BlobWorkRun | null = result.workRun
  ) => {
    if (result.faceState) {
      applyFaceState(result.faceState, result.faceVisuals);
    }
    setCurrentProject(result.currentProject);
    setLastTurn({
      blobText: result.speech ?? result.error ?? "",
      blocks: result.blocks,
      content: result.content,
      responseSource: result.responseSource,
      userText,
      workMessage: workRun?.latestEvent?.message ?? null,
      workRunId: workRun?.id ?? null,
      workStatus: workRun?.status ?? null
    });
  }, [applyFaceState]);

  const speakTurnResult = useCallback((
    result: BlobTurnResult,
    onNoSpeech: () => void
  ) => {
    if (!result.speech) {
      onNoSpeech();
      return false;
    }

    noteSpeechAudioFallback(Boolean(result.speechAudio), result.speechAudioStatus);
    speakAssistant(result.speech, {
      audio: result.speechAudio,
      onEnd: settleAfterSpeech,
      onStart: () => sendLiveEvent({ type: "assistant.speech.started" })
    });
    return true;
  }, [
    noteSpeechAudioFallback,
    sendLiveEvent,
    settleAfterSpeech,
    speakAssistant
  ]);

  const startWorkPolling = useCallback((
    workRun: BlobWorkRun | null,
    userText: string | null
  ) => {
    if (!apiUrl || !workRun?.id) {
      return;
    }

    activeWorkRunIdRef.current = workRun.id;
    clearWorkPollTimer();

    const poll = async () => {
      try {
        const nextRun = await fetchWorkRun(apiUrl, accessToken, workRun.id);
        if (activeWorkRunIdRef.current !== workRun.id) {
          return;
        }

        if (nextRun.status === "succeeded" || nextRun.status === "failed") {
          activeWorkRunIdRef.current = null;
          if (nextRun.response) {
            applyResultPrompt(nextRun.response);
            showTurnResult(nextRun.response, userText, nextRun);
            if (nextRun.response.accessRequired) {
              await forceAccessSleep();
              return;
            }
            speakTurnResult(nextRun.response, () => scheduleIdleNudge());
            return;
          }

          setLastTurn((current) =>
            current?.workRunId === workRun.id
              ? {
                  ...current,
                  workMessage: nextRun.latestEvent?.message ?? nextRun.error,
                  workStatus: nextRun.status
                }
              : current
          );
          scheduleIdleNudge();
          return;
        }

        setLastTurn((current) =>
          current?.workRunId === workRun.id
            ? {
                ...current,
                workMessage: nextRun.latestEvent?.message ?? current.workMessage,
                workStatus: nextRun.status
              }
            : current
        );
        workPollTimerRef.current = setTimeout(poll, 1000);
      } catch {
        activeWorkRunIdRef.current = null;
        setLastTurn((current) =>
          current?.workRunId === workRun.id
            ? {
                ...current,
                workMessage: "Background work status disappeared.",
                workStatus: "failed"
              }
            : current
        );
      }
    };

    workPollTimerRef.current = setTimeout(poll, 700);
  }, [
    accessToken,
    apiUrl,
    applyResultPrompt,
    clearWorkPollTimer,
    forceAccessSleep,
    scheduleIdleNudge,
    showTurnResult,
    speakTurnResult
  ]);

  // One full conversational turn: the captured utterance goes to the server
  // (transcribe -> Blob), Blob speaks the reply, then the mic reopens. This is
  // the loop that makes "you talk, it listens, it talks back" actually work.
  const runVoiceTurn = useCallback(
    async (audioUri: string) => {
      if (!apiUrl) {
        resumeListening();
        return;
      }

      idleNudgeCountRef.current = 0;
      clearIdleTimer();
      applyFaceState("thinking");

      try {
        const result = await sendAudioTurn(apiUrl, accessToken, audioUri);

        applyResultPrompt(result);
        showTurnResult(result, result.transcript);
        if (result.accessRequired) {
          await forceAccessSleep();
          return;
        }
        if (result.workRun) {
          startWorkPolling(result.workRun, result.transcript);
        }

        if (speakTurnResult(result, () => resumeListening())) {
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
      applyResultPrompt,
      forceAccessSleep,
      settleAfterSpeech,
      resumeListening,
      showTurnResult,
      speakTurnResult,
      startWorkPolling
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

      idleNudgeCountRef.current = 0;
      clearIdleTimer();
      await knockOut();
      applyFaceState("thinking");

      try {
        const result = await sendTextTurn(apiUrl, accessToken, message);

        applyResultPrompt(result);
        showTurnResult(result, result.transcript);
        if (result.accessRequired) {
          await forceAccessSleep();
          return;
        }
        if (result.workRun) {
          startWorkPolling(result.workRun, result.transcript);
        }

        if (speakTurnResult(result, () => resumeListening())) {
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
      applyResultPrompt,
      clearIdleTimer,
      forceAccessSleep,
      isSignedIn,
      knockOut,
      resumeListening,
      showTurnResult,
      speakTurnResult,
      startWorkPolling
    ]
  );

  useEffect(() => {
    runVoiceTurnRef.current = runVoiceTurn;
  }, [runVoiceTurn]);

  const runIdleNudge = useCallback(async () => {
    if (
      !isSignedIn ||
      !apiUrl ||
      voiceModeRef.current === "sleeping" ||
      prompt?.kind === "connect" ||
      idleNudgeCountRef.current >= MAX_IDLE_NUDGES
    ) {
      return;
    }

    idleNudgeCountRef.current += 1;
    applyFaceState("thinking");

    try {
      const result = await sendIdleNudge(apiUrl, accessToken);

      applyResultPrompt(result);
      showTurnResult(result, null);
      if (result.accessRequired) {
        await forceAccessSleep();
        return;
      }
      speakTurnResult(result, () => undefined);
    } catch {
      applyFaceState("knocked_out");
    }
  }, [
    accessToken,
    apiUrl,
    applyFaceState,
    applyResultPrompt,
    forceAccessSleep,
    isSignedIn,
    prompt,
    showTurnResult,
    speakTurnResult
  ]);

  useEffect(() => {
    runIdleNudgeRef.current = () => {
      runIdleNudge().catch(() => undefined);
    };
  }, [runIdleNudge]);

  useEffect(() => {
    if (!isSignedIn || !apiUrl) {
      return;
    }

    scheduleIdleNudge();
  }, [apiUrl, isSignedIn, scheduleIdleNudge, sessionEmail]);

  useEffect(() => {
    setPrompt(null);
    setCurrentProject(null);
    setLastTurn(null);
    idleNudgeCountRef.current = 0;
    applyFaceState("sleeping");
    serverSleepingRef.current = true;
    setPendingSpeech(null);
    clearIdleTimer();
    clearWorkPollTimer();
    activeWorkRunIdRef.current = null;
    clearBackgroundSleepTimer();
    sleep().catch(() => undefined);
  }, [
    applyFaceState,
    clearBackgroundSleepTimer,
    clearIdleTimer,
    clearWorkPollTimer,
    sessionEmail,
    sleep
  ]);

  useEffect(() => {
    if (!isSignedIn) {
      return;
    }

    if (liveConnectionState === "missing_config") {
      setPrompt({ kind: "offline", label: "set EXPO_PUBLIC_BLOB_API_URL" });
      return;
    }

    if (liveConnectionState === "access_required") {
      const label = liveError ?? "An active subscription is required.";
      setPrompt({ kind: "subscription", label });
      setLastTurn({
        blobText: label,
        blocks: [],
        content: null,
        responseSource: ACCESS_GATE_RESPONSE_SOURCE,
        userText: null,
        workMessage: null,
        workRunId: null,
        workStatus: null
      });
      forceAccessSleep().catch(() => undefined);
      return;
    }

    if (liveConnectionState === "error") {
      setPrompt((current) =>
        current?.kind === "subscription"
          ? current
          : { kind: "offline", label: liveError ?? "Blob is offline" }
      );
      return;
    }

    if (liveConnectionState === "connected") {
      setPrompt((current) => (current?.kind === "offline" ? null : current));
    }
  }, [forceAccessSleep, isSignedIn, liveConnectionState, liveError]);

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
      clearWorkPollTimer();
      clearBackgroundSleepTimer();
    };
  }, [clearBackgroundSleepTimer, clearIdleTimer, clearWorkPollTimer]);

  const wakeBlob = useCallback(async () => {
    if (!MIC_ENABLED) {
      return;
    }

    if (
      !isSignedIn ||
      prompt?.kind === "subscription" ||
      (mode !== "sleeping" && mode !== "knocked_out")
    ) {
      if (prompt?.kind === "subscription") {
        applyFaceState("sleeping");
      }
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
    prompt,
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
    clearWorkPollTimer();
    activeWorkRunIdRef.current = null;
    clearBackgroundSleepTimer();
    setPrompt(null);
    idleNudgeCountRef.current = 0;
    sendLiveSleep();
    await sleep();
  }, [
    clearBackgroundSleepTimer,
    clearIdleTimer,
    clearWorkPollTimer,
    isSignedIn,
    sendLiveSleep,
    sleep
  ]);

  const triggerConnect = useCallback(async (
    connector: string,
    key: string,
    projectId?: string | null
  ) => {
    if (!isSignedIn || !apiUrl) {
      setPrompt({ kind: "offline", label: "set EXPO_PUBLIC_BLOB_API_URL" });
      return;
    }

    clearIdleTimer();
    applyFaceState("thinking");

    const result = await connectConnector(
      apiUrl,
      accessToken,
      connector,
      key,
      projectId
    );
    if (!result.accessRequired) {
      setPrompt(null);
    }
    applyResultPrompt(result);
    showTurnResult(result, null);
    if (result.accessRequired) {
      await forceAccessSleep();
      return;
    }
    speakTurnResult(result, () => resumeListening());
  }, [
    accessToken,
    apiUrl,
    applyFaceState,
    applyResultPrompt,
    clearIdleTimer,
    forceAccessSleep,
    isSignedIn,
    resumeListening,
    showTurnResult,
    speakTurnResult
  ]);

  const triggerMcpAdmit = useCallback(async (fields: BlobMcpAdmitFields) => {
    if (!isSignedIn || !apiUrl) {
      setPrompt({ kind: "offline", label: "set EXPO_PUBLIC_BLOB_API_URL" });
      return;
    }

    clearIdleTimer();
    applyFaceState("thinking");

    const { status, turn } = await admitMcpConnector(apiUrl, accessToken, fields);
    // Keep the card up while the verdict still needs more detail; the turn
    // panel shows the server's honest requirements either way.
    if (status === "greenlit") {
      setPrompt(null);
    }
    showTurnResult(turn, null);
    applyResultPrompt(turn);
    if (turn.accessRequired) {
      await forceAccessSleep();
      return;
    }
    speakTurnResult(turn, () => resumeListening());
  }, [
    accessToken,
    apiUrl,
    applyFaceState,
    applyResultPrompt,
    clearIdleTimer,
    forceAccessSleep,
    isSignedIn,
    resumeListening,
    showTurnResult,
    speakTurnResult
  ]);

  useEffect(() => {
    const subscription = AppState.addEventListener("change", (nextState) => {
      if (!isSignedIn) {
        return;
      }

      if (nextState === "active") {
        clearBackgroundSleepTimer();
        if (prompt?.kind === "subscription") {
          // Re-enable the live-session probe after the user has managed the
          // account elsewhere. If access is still locked, the server returns
          // the same sleeping gate and the card comes straight back.
          setPrompt(null);
        }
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
  }, [clearBackgroundSleepTimer, isSignedIn, knockOutBlob, prompt, sleepBlob]);

  return {
    activity,
    currentProject,
    faceState,
    faceVisuals,
    lastTurn,
    prompt,
    pressBlob,
    sendTextMessage,
    sleepBlob,
    triggerConnect,
    triggerMcpAdmit,
    wakeBlob
  };
}

function stringValue(value: unknown) {
  return typeof value === "string" && value.trim() ? value.trim() : null;
}

function configuredIdleNudgeMs() {
  const configured = Number(process.env.EXPO_PUBLIC_BLOB_IDLE_NUDGE_MS);
  if (Number.isFinite(configured) && configured >= 10_000) {
    return configured;
  }

  return DEFAULT_IDLE_NUDGE_MS;
}
