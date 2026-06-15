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
type BlobVoiceMode = "sleeping" | "knocked_out" | "listening" | "processing" | "speaking";

type UseBlobVoiceParams = {
  enabled: boolean;
  onKnockedOut?: () => void;
  onListening?: () => void;
  onProcessing?: () => void;
  onSleeping?: () => void;
  onSpeaking?: () => void;
  onSpeechCaptured?: () => void;
};

type SpeakAssistantOptions = {
  onEnd?: () => void;
  onStart?: () => void;
};

const SPEECH_THRESHOLD = -48;
const MIN_UTTERANCE_MS = 450;
const SILENCE_AFTER_SPEECH_MS = 850;
const PROCESSING_PAUSE_MS = 450;
const MIN_METERING = -68;
const MAX_METERING = -24;

export function useBlobVoice({
  enabled,
  onKnockedOut,
  onListening,
  onProcessing,
  onSleeping,
  onSpeaking,
  onSpeechCaptured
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
  const processingTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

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

  const clearProcessingTimer = useCallback(() => {
    if (!processingTimerRef.current) {
      return;
    }

    clearTimeout(processingTimerRef.current);
    processingTimerRef.current = null;
  }, []);

  const stopRecorder = useCallback(async () => {
    if (!isRecorderRecording()) {
      return;
    }

    await recorder.stop().catch(() => undefined);
  }, [isRecorderRecording, recorder]);

  useEffect(() => {
    if (!enabled || permission !== "unknown") {
      return;
    }

    requestMicrophone().catch(() => {
      setPermission("denied");
    });
  }, [enabled, permission, requestMicrophone]);

  const speakAssistant = useCallback(
    (text: string, options: SpeakAssistantOptions = {}) => {
      const speech = text.trim();
      if (!speech) {
        return;
      }

      let didFinish = false;
      const finish = () => {
        if (didFinish) {
          return;
        }

        didFinish = true;
        options.onEnd?.();
      };

      Speech.stop();
      setMode("speaking");
      onSpeaking?.();
      options.onStart?.();
      Speech.speak(speech, {
        language: "en-US",
        pitch: 0.96,
        rate: 0.92,
        onDone: finish,
        onError: finish,
        onStopped: finish
      });
    },
    [onSpeaking]
  );

  const speak = useCallback(
    (text: string, afterSpeech?: () => void) => {
      speakAssistant(text, { onEnd: afterSpeech });
    },
    [speakAssistant]
  );

  const startListening = useCallback(async () => {
    if (!enabled) {
      return false;
    }

    clearProcessingTimer();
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
    clearProcessingTimer,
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
    clearProcessingTimer();
    Speech.stop();
    await stopRecorder();
    setMode("sleeping");
    onSleeping?.();
  }, [clearProcessingTimer, onSleeping, stopRecorder]);

  const knockOut = useCallback(async () => {
    wantsAwakeRef.current = false;
    clearProcessingTimer();
    Speech.stop();
    await stopRecorder();
    setMode("knocked_out");
    onKnockedOut?.();
  }, [clearProcessingTimer, onKnockedOut, stopRecorder]);

  const handleUtterance = useCallback(async () => {
    if (isHandlingUtteranceRef.current || !isRecorderRecording()) {
      return;
    }

    isHandlingUtteranceRef.current = true;
    setMode("processing");
    onProcessing?.();
    onSpeechCaptured?.();
    await stopRecorder();

    processingTimerRef.current = setTimeout(() => {
      isHandlingUtteranceRef.current = false;
      if (!enabled || !wantsAwakeRef.current) {
        setMode("knocked_out");
        onKnockedOut?.();
        return;
      }

      startListening().catch(() => {
        wantsAwakeRef.current = false;
        setMode("knocked_out");
        onKnockedOut?.();
      });
    }, PROCESSING_PAUSE_MS);
  }, [
    enabled,
    isRecorderRecording,
    onKnockedOut,
    onProcessing,
    onSpeechCaptured,
    startListening,
    stopRecorder
  ]);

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
      clearProcessingTimer();
      Speech.stop();
      stopRecorder().catch(() => undefined);
    };
  }, [clearProcessingTimer, stopRecorder]);

  const activity = mode === "listening"
    ? meteringToActivity(recorderState.metering)
    : mode === "speaking"
      ? 0.44
      : 0;

  return {
    activity,
    isAwake: mode !== "sleeping" && mode !== "knocked_out",
    isKnockedOut: mode === "knocked_out",
    isListening: mode === "listening",
    knockOut,
    mode,
    permission,
    requestMicrophone,
    sleep,
    speakAssistant,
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
