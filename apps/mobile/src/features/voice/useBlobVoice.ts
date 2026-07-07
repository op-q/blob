import { useCallback, useEffect, useRef, useState } from "react";
import {
  createAudioPlayer,
  RecordingPresets,
  requestRecordingPermissionsAsync,
  setAudioModeAsync,
  type AudioPlayer,
  useAudioRecorder,
  useAudioRecorderState
} from "expo-audio";
import * as Speech from "expo-speech";

import type { BlobSpeechAudio } from "../assistant/blobApi";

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
  // Handed the recorded audio file when an utterance finishes. When present, the
  // caller owns the turn (transcribe -> respond -> speak) and is responsible for
  // resuming listening via `startListening`.
  onUtterance?: (audioUri: string) => void;
};

type SpeakAssistantOptions = {
  allowDeviceFallback?: boolean;
  audio?: BlobSpeechAudio | null;
  onEnd?: () => void;
  onStart?: () => void;
};

const SPEECH_THRESHOLD = -48;
const MIN_UTTERANCE_MS = 450;
const SILENCE_AFTER_SPEECH_MS = 850;
const PROCESSING_PAUSE_MS = 450;
const MIN_METERING = -68;
const MAX_METERING = -24;
const MAX_GENERATED_SPEECH_MS = 180000;

export function useBlobVoice({
  enabled,
  onKnockedOut,
  onListening,
  onProcessing,
  onSleeping,
  onSpeaking,
  onSpeechCaptured,
  onUtterance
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
  const speechPlayerRef = useRef<AudioPlayer | null>(null);
  const speechPlayerSubscriptionRef = useRef<{ remove: () => void } | null>(null);
  const speechPlayerTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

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

  const clearGeneratedSpeech = useCallback(() => {
    if (speechPlayerSubscriptionRef.current) {
      speechPlayerSubscriptionRef.current.remove();
      speechPlayerSubscriptionRef.current = null;
    }

    if (speechPlayerTimerRef.current) {
      clearTimeout(speechPlayerTimerRef.current);
      speechPlayerTimerRef.current = null;
    }

    const player = speechPlayerRef.current;
    speechPlayerRef.current = null;
    if (player) {
      try {
        player.pause();
      } catch {
        // Playback cleanup is best-effort.
      }

      try {
        player.remove();
      } catch {
        // Playback cleanup is best-effort.
      }
    }
  }, []);

  const stopAssistantSpeech = useCallback(() => {
    clearGeneratedSpeech();
    Speech.stop();
  }, [clearGeneratedSpeech]);

  const stopRecorder = useCallback(async () => {
    if (!isRecorderRecording()) {
      return;
    }

    await recorder.stop().catch(() => undefined);
  }, [isRecorderRecording, recorder]);

  const speakWithDeviceVoice = useCallback(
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

      stopAssistantSpeech();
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
    [onSpeaking, stopAssistantSpeech]
  );

  const speakWithGeneratedAudio = useCallback(
    async (
      audio: BlobSpeechAudio,
      fallbackText: string,
      options: SpeakAssistantOptions = {}
    ) => {
      let didFinish = false;
      const finish = () => {
        if (didFinish) {
          return;
        }

        didFinish = true;
        clearGeneratedSpeech();
        options.onEnd?.();
      };

      try {
        stopAssistantSpeech();
        await setAudioModeAsync({
          allowsRecording: false,
          playsInSilentMode: true
        });

        const player = createAudioPlayer(
          { uri: audio.uri },
          { keepAudioSessionActive: true, updateInterval: 120 }
        );
        speechPlayerRef.current = player;
        speechPlayerSubscriptionRef.current = player.addListener(
          "playbackStatusUpdate",
          (status) => {
            if (status.didJustFinish) {
              finish();
            }
          }
        );
        speechPlayerTimerRef.current = setTimeout(finish, MAX_GENERATED_SPEECH_MS);

        player.play();
        setMode("speaking");
        onSpeaking?.();
        options.onStart?.();
      } catch {
        clearGeneratedSpeech();
        if (options.allowDeviceFallback ?? true) {
          speakWithDeviceVoice(fallbackText, options);
          return;
        }

        finish();
      }
    },
    [clearGeneratedSpeech, onSpeaking, speakWithDeviceVoice, stopAssistantSpeech]
  );

  const speakAssistant = useCallback(
    (text: string, options: SpeakAssistantOptions = {}) => {
      const speech = text.trim();
      if (!speech) {
        return;
      }

      if (options.audio) {
        speakWithGeneratedAudio(options.audio, speech, options).catch(() => {
          if (options.allowDeviceFallback ?? true) {
            speakWithDeviceVoice(speech, options);
            return;
          }

          options.onEnd?.();
        });
        return;
      }

      if (options.allowDeviceFallback === false) {
        options.onEnd?.();
        return;
      }

      speakWithDeviceVoice(speech, options);
    },
    [speakWithDeviceVoice, speakWithGeneratedAudio]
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

    try {
      await setAudioModeAsync({
        allowsRecording: true,
        playsInSilentMode: true
      });
    } catch {
      wantsAwakeRef.current = false;
      setMode("sleeping");
      onSleeping?.();
      return false;
    }

    stopAssistantSpeech();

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
    speak,
    stopAssistantSpeech
  ]);

  const sleep = useCallback(async () => {
    wantsAwakeRef.current = false;
    clearProcessingTimer();
    stopAssistantSpeech();
    await stopRecorder();
    setMode("sleeping");
    onSleeping?.();
  }, [clearProcessingTimer, onSleeping, stopAssistantSpeech, stopRecorder]);

  const knockOut = useCallback(async () => {
    wantsAwakeRef.current = false;
    clearProcessingTimer();
    stopAssistantSpeech();
    await stopRecorder();
    setMode("knocked_out");
    onKnockedOut?.();
  }, [clearProcessingTimer, onKnockedOut, stopAssistantSpeech, stopRecorder]);

  const handleUtterance = useCallback(async () => {
    if (isHandlingUtteranceRef.current || !isRecorderRecording()) {
      return;
    }

    isHandlingUtteranceRef.current = true;
    setMode("processing");
    onProcessing?.();
    onSpeechCaptured?.();
    await stopRecorder();

    if (onUtterance) {
      const audioUri = recorder.uri;
      if (audioUri) {
        // The caller drives the rest of the turn and resumes listening (which
        // resets isHandlingUtteranceRef). Do not auto-restart on a timer here.
        onUtterance(audioUri);
        return;
      }
    }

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
    onUtterance,
    recorder,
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
      stopAssistantSpeech();
      stopRecorder().catch(() => undefined);
    };
  }, [clearProcessingTimer, stopAssistantSpeech, stopRecorder]);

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
