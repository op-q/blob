import { useCallback, useEffect, useRef, useState } from "react";
import {
  RecordingPresets,
  requestRecordingPermissionsAsync,
  setAudioModeAsync,
  useAudioRecorder,
  useAudioRecorderState
} from "expo-audio";
import * as Speech from "expo-speech";

type VoicePermission = "unknown" | "granted" | "denied";
type BlobVoiceMode = "sleeping" | "listening" | "processing" | "speaking";

type UseBlobVoiceParams = {
  enabled: boolean;
  onListening?: () => void;
  onProcessing?: () => void;
  onSleeping?: () => void;
  onSpeaking?: () => void;
};

const SPEECH_THRESHOLD = -48;
const MIN_UTTERANCE_MS = 450;
const SILENCE_AFTER_SPEECH_MS = 850;
const MIN_METERING = -68;
const MAX_METERING = -24;

export function useBlobVoice({
  enabled,
  onListening,
  onProcessing,
  onSleeping,
  onSpeaking
}: UseBlobVoiceParams) {
  const recorder = useAudioRecorder({
    ...RecordingPresets.HIGH_QUALITY,
    isMeteringEnabled: true
  });
  const recorderState = useAudioRecorderState(recorder, 120);
  const [permission, setPermission] = useState<VoicePermission>("unknown");
  const [mode, setMode] = useState<BlobVoiceMode>("sleeping");
  const lastVoiceAtRef = useRef<number | null>(null);
  const startedAtRef = useRef<number | null>(null);
  const isHandlingUtteranceRef = useRef(false);
  const wantsAwakeRef = useRef(false);

  const requestMicrophone = useCallback(async () => {
    const status = await requestRecordingPermissionsAsync();
    const nextPermission = status.granted ? "granted" : "denied";
    setPermission(nextPermission);

    if (status.granted) {
      await setAudioModeAsync({
        allowsRecording: true,
        playsInSilentMode: true
      });
    }

    return status.granted;
  }, []);

  const isRecorderRecording = useCallback(() => {
    try {
      return recorder.getStatus().isRecording;
    } catch {
      return false;
    }
  }, [recorder]);

  useEffect(() => {
    if (!enabled || permission !== "unknown") {
      return;
    }

    requestMicrophone().catch(() => {
      setPermission("denied");
    });
  }, [enabled, permission, requestMicrophone]);

  const speak = useCallback(
    (text: string, afterSpeech?: () => void) => {
      Speech.stop();
      setMode("speaking");
      onSpeaking?.();
      Speech.speak(text, {
        language: "en-US",
        pitch: 0.96,
        rate: 0.92,
        onDone: () => afterSpeech?.(),
        onError: () => afterSpeech?.(),
        onStopped: () => afterSpeech?.()
      });
    },
    [onSpeaking]
  );

  const startListening = useCallback(async () => {
    if (!enabled) {
      return false;
    }

    wantsAwakeRef.current = true;
    const hasPermission = permission === "granted" || (await requestMicrophone());
    if (!hasPermission) {
      wantsAwakeRef.current = false;
      speak("I need the microphone before I can listen.", () => {
        setMode("sleeping");
        onSleeping?.();
      });
      return false;
    }

    Speech.stop();

    if (isRecorderRecording()) {
      setMode("listening");
      onListening?.();
      return true;
    }

    try {
      await recorder.prepareToRecordAsync();
      recorder.record();
    } catch {
      wantsAwakeRef.current = false;
      setMode("sleeping");
      onSleeping?.();
      return false;
    }

    startedAtRef.current = Date.now();
    lastVoiceAtRef.current = null;
    isHandlingUtteranceRef.current = false;
    setMode("listening");
    onListening?.();
    return true;
  }, [
    enabled,
    onListening,
    onSleeping,
    permission,
    recorder,
    isRecorderRecording,
    requestMicrophone,
    speak
  ]);

  const sleep = useCallback(async () => {
    wantsAwakeRef.current = false;
    Speech.stop();
    if (isRecorderRecording()) {
      await recorder.stop().catch(() => undefined);
    }
    setMode("sleeping");
    onSleeping?.();
  }, [isRecorderRecording, onSleeping, recorder]);

  const handleUtterance = useCallback(async () => {
    if (isHandlingUtteranceRef.current || !isRecorderRecording()) {
      return;
    }

    isHandlingUtteranceRef.current = true;
    setMode("processing");
    onProcessing?.();
    await recorder.stop().catch(() => undefined);

    speak("Got it.", () => {
      isHandlingUtteranceRef.current = false;
      if (!enabled || !wantsAwakeRef.current) {
        setMode("sleeping");
        onSleeping?.();
        return;
      }

      startListening().catch(() => {
        setMode("sleeping");
        onSleeping?.();
      });
    });
  }, [enabled, isRecorderRecording, onProcessing, onSleeping, recorder, speak, startListening]);

  useEffect(() => {
    if (mode !== "listening" || !recorderState.isRecording) {
      return;
    }

    const now = Date.now();
    const metering = recorderState.metering;
    const heardVoice = typeof metering === "number" && metering > SPEECH_THRESHOLD;

    if (heardVoice) {
      lastVoiceAtRef.current = now;
      return;
    }

    const startedAt = startedAtRef.current;
    const lastVoiceAt = lastVoiceAtRef.current;

    if (!startedAt || !lastVoiceAt) {
      return;
    }

    if (now - startedAt < MIN_UTTERANCE_MS) {
      return;
    }

    if (now - lastVoiceAt >= SILENCE_AFTER_SPEECH_MS) {
      handleUtterance().catch(() => {
        setMode("listening");
        onListening?.();
      });
    }
  }, [
    handleUtterance,
    mode,
    onListening,
    recorderState.isRecording,
    recorderState.metering
  ]);

  useEffect(() => {
    if (!enabled && mode !== "sleeping") {
      sleep().catch(() => undefined);
    }
  }, [enabled, mode, sleep]);

  useEffect(() => {
    return () => {
      wantsAwakeRef.current = false;
      Speech.stop();
      if (isRecorderRecording()) {
        recorder.stop().catch(() => undefined);
      }
    };
  }, [isRecorderRecording, recorder]);

  const activity = mode === "listening"
    ? meteringToActivity(recorderState.metering)
    : mode === "speaking"
      ? 0.44
      : 0;

  return {
    activity,
    isAwake: mode !== "sleeping",
    isListening: mode === "listening",
    mode,
    permission,
    requestMicrophone,
    sleep,
    startListening
  };
}

function meteringToActivity(metering: number | undefined) {
  if (typeof metering !== "number") {
    return 0;
  }

  const normalized = (metering - MIN_METERING) / (MAX_METERING - MIN_METERING);
  return Math.max(0, Math.min(1, normalized));
}
