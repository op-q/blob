import { useEffect, useState } from "react";
import { StyleSheet, View } from "react-native";
import { Fit, RiveView, useRive, useRiveFile } from "@rive-app/react-native";

import type { BlobFaceState } from "../types/blob";

type BlobRiveFaceProps = {
  activity?: number;
  artboardName?: string;
  source: string;
  state: BlobFaceState;
  stateMachineName?: string;
};

const FACE_STATE_VALUES: Record<BlobFaceState, number> = {
  sleeping: 0,
  waking: 1,
  knocked_out: 2,
  idle: 3,
  listening: 4,
  thinking: 5,
  speaking: 6,
  focused: 7,
  working: 8,
  waiting_for_approval: 9,
  happy: 10,
  confused: 11,
  concerned: 12,
  done: 13,
  error: 14
};

export function BlobRiveFace({
  activity = 0,
  artboardName = "Blob",
  source,
  state,
  stateMachineName = "BlobFace"
}: BlobRiveFaceProps) {
  const [renderFailed, setRenderFailed] = useState(false);
  const { riveFile, isLoading, error } = useRiveFile(source ? { uri: source } : undefined);
  const { riveViewRef, setHybridRef } = useRive();

  useEffect(() => {
    setRenderFailed(false);
  }, [source]);

  useEffect(() => {
    if (!riveViewRef) {
      return;
    }

    setInputValue(() =>
      riveViewRef.setNumberInputValue("face_state", FACE_STATE_VALUES[state])
    );
    setInputValue(() =>
      riveViewRef.setBooleanInputValue("is_speaking", state === "speaking")
    );
    setInputValue(() => riveViewRef.setNumberInputValue("voice_level", clamp(activity)));
    setInputValue(() => riveViewRef.playIfNeeded());
  }, [activity, riveViewRef, state]);

  if (renderFailed || isLoading || error || !riveFile) {
    return <View style={styles.faceSpace} />;
  }

  return (
    <View style={styles.faceSpace}>
      <RiveView
        artboardName={artboardName}
        autoPlay
        file={riveFile}
        fit={Fit.Contain}
        hybridRef={setHybridRef}
        onError={() => setRenderFailed(true)}
        stateMachineName={stateMachineName}
        style={styles.rive}
      />
    </View>
  );
}

function setInputValue(callback: () => void) {
  try {
    callback();
  } catch {
    // Rive files can be opened before every expected input exists.
  }
}

function clamp(value: number) {
  return Math.max(0, Math.min(1, value));
}

const styles = StyleSheet.create({
  faceSpace: {
    height: 224,
    width: 320
  },
  rive: {
    height: "100%",
    width: "100%"
  }
});
