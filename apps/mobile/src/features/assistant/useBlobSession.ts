import { useCallback, useEffect, useRef, useState } from "react";

import { useBlobVoice } from "../voice/useBlobVoice";
import type { AssistantComponent, BlobFaceState } from "../../types/blob";

type UseBlobSessionParams = {
  isSignedIn: boolean;
  sessionEmail?: string | null;
};

export type BlobSessionState = {
  activity: number;
  components: AssistantComponent[];
  faceState: BlobFaceState;
  handleComponentAction: (component: AssistantComponent) => void;
  sleepBlob: () => Promise<void>;
  wakeBlob: () => Promise<void>;
};

export function useBlobSession({
  isSignedIn,
  sessionEmail
}: UseBlobSessionParams): BlobSessionState {
  const [faceState, setFaceState] = useState<BlobFaceState>("sleeping");
  const [components, setComponents] = useState<AssistantComponent[]>([]);
  const idleTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const voice = useBlobVoice({
    enabled: isSignedIn,
    onListening: () => setFaceState("listening"),
    onProcessing: () => setFaceState("thinking"),
    onSleeping: () => setFaceState("sleeping"),
    onSpeaking: () => setFaceState("speaking")
  });

  const clearIdleTimer = useCallback(() => {
    if (!idleTimerRef.current) {
      return;
    }

    clearTimeout(idleTimerRef.current);
    idleTimerRef.current = null;
  }, []);

  useEffect(() => {
    setComponents([]);
    setFaceState("sleeping");
    clearIdleTimer();
  }, [clearIdleTimer, sessionEmail]);

  useEffect(() => {
    return clearIdleTimer;
  }, [clearIdleTimer]);

  const wakeBlob = useCallback(async () => {
    if (!isSignedIn || voice.isAwake) {
      return;
    }

    clearIdleTimer();
    setComponents([]);
    setFaceState("waking");
    await voice.startListening();
  }, [clearIdleTimer, isSignedIn, voice]);

  const sleepBlob = useCallback(async () => {
    if (!isSignedIn) {
      return;
    }

    clearIdleTimer();
    setComponents([]);
    await voice.sleep();
  }, [clearIdleTimer, isSignedIn, voice]);

  const handleComponentAction = useCallback(
    (component: AssistantComponent) => {
      clearIdleTimer();
      setFaceState("happy");
      setComponents([
        {
          id: `${Date.now()}`,
          kind: "text",
          title: "Blob",
          body: `Handled ${component.kind}. Once the server API is connected, this action will round-trip through Blob policy.`
        }
      ]);
      idleTimerRef.current = setTimeout(() => setFaceState("idle"), 900);
    },
    [clearIdleTimer]
  );

  return {
    activity: voice.activity,
    components,
    faceState,
    handleComponentAction,
    sleepBlob,
    wakeBlob
  };
}
