import { useEffect, useRef, useState } from "react";
import { StyleSheet, View } from "react-native";
import { Fit, RiveView, useRive, useRiveFile } from "@rive-app/react-native";

import type { BlobFaceState } from "../types/blob";

type BlobRiveFaceProps = {
  activity?: number;
  artboardName?: string;
  blinkSignal?: number;
  energy?: number;
  moodIntensity?: number;
  prop?: number;
  quirkSignal?: number;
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

type FaceStateDefaults = {
  blinkOnEnter?: boolean;
  energy: number;
  moodIntensity: number;
  prop: number;
  quirkOnEnter?: boolean;
};

const FACE_STATE_DEFAULTS: Record<BlobFaceState, FaceStateDefaults> = {
  sleeping: { energy: 0.02, moodIntensity: 0.4, prop: 6 },
  waking: { blinkOnEnter: true, energy: 0.2, moodIntensity: 0.65, prop: 0 },
  knocked_out: { energy: 0, moodIntensity: 0.8, prop: 7 },
  idle: { blinkOnEnter: true, energy: 0.35, moodIntensity: 0.35, prop: 0 },
  listening: { energy: 0.55, moodIntensity: 0.55, prop: 0 },
  thinking: {
    blinkOnEnter: true,
    energy: 0.5,
    moodIntensity: 0.7,
    prop: 3,
    quirkOnEnter: true
  },
  speaking: { energy: 0.5, moodIntensity: 0.45, prop: 0 },
  focused: { energy: 0.62, moodIntensity: 0.85, prop: 1 },
  working: { energy: 0.75, moodIntensity: 0.75, prop: 1, quirkOnEnter: true },
  waiting_for_approval: { energy: 0.5, moodIntensity: 0.75, prop: 5 },
  happy: { energy: 0.9, moodIntensity: 0.8, prop: 4, quirkOnEnter: true },
  confused: {
    blinkOnEnter: true,
    energy: 0.42,
    moodIntensity: 0.75,
    prop: 0,
    quirkOnEnter: true
  },
  concerned: { energy: 0.25, moodIntensity: 0.7, prop: 0 },
  done: { energy: 0.55, moodIntensity: 0.6, prop: 4, quirkOnEnter: true },
  error: { energy: 0.05, moodIntensity: 0.9, prop: 7, quirkOnEnter: true }
};

const DEFAULT_PROP_MAX = 7;

export function BlobRiveFace({
  activity = 0,
  artboardName = "Blob",
  blinkSignal,
  energy,
  moodIntensity,
  prop,
  quirkSignal,
  source,
  state,
  stateMachineName = "BlobFace"
}: BlobRiveFaceProps) {
  const [renderFailed, setRenderFailed] = useState(false);
  const previousStateRef = useRef<BlobFaceState | null>(null);
  const previousBlinkSignalRef = useRef<number | undefined>(undefined);
  const previousQuirkSignalRef = useRef<number | undefined>(undefined);
  const { riveFile, isLoading, error } = useRiveFile(source ? { uri: source } : undefined);
  const { riveViewRef, setHybridRef } = useRive();
  const defaults = FACE_STATE_DEFAULTS[state];
  const resolvedEnergy = clamp(energy ?? defaults.energy);
  const resolvedMoodIntensity = clamp(moodIntensity ?? defaults.moodIntensity);
  const resolvedProp = Math.round(clamp(prop ?? defaults.prop, 0, DEFAULT_PROP_MAX));

  useEffect(() => {
    setRenderFailed(false);
    previousStateRef.current = null;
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
    setInputValue(() => riveViewRef.setNumberInputValue("energy", resolvedEnergy));
    setInputValue(() => riveViewRef.setNumberInputValue("prop", resolvedProp));
    setInputValue(() =>
      riveViewRef.setNumberInputValue("mood_intensity", resolvedMoodIntensity)
    );
    setInputValue(() => riveViewRef.playIfNeeded());
  }, [
    activity,
    resolvedEnergy,
    resolvedMoodIntensity,
    resolvedProp,
    riveViewRef,
    state
  ]);

  useEffect(() => {
    if (!riveViewRef) {
      return;
    }

    const previousState = previousStateRef.current;
    previousStateRef.current = state;

    if (previousState === null || previousState === state) {
      return;
    }

    if (defaults.blinkOnEnter) {
      setInputValue(() => riveViewRef.triggerInput("blink"));
    }

    if (defaults.quirkOnEnter) {
      setInputValue(() => riveViewRef.triggerInput("quirk"));
    }
  }, [defaults.blinkOnEnter, defaults.quirkOnEnter, riveViewRef, state]);

  useEffect(() => {
    if (!riveViewRef || blinkSignal === undefined) {
      return;
    }

    if (previousBlinkSignalRef.current === blinkSignal) {
      return;
    }

    previousBlinkSignalRef.current = blinkSignal;
    setInputValue(() => riveViewRef.triggerInput("blink"));
  }, [blinkSignal, riveViewRef]);

  useEffect(() => {
    if (!riveViewRef || quirkSignal === undefined) {
      return;
    }

    if (previousQuirkSignalRef.current === quirkSignal) {
      return;
    }

    previousQuirkSignalRef.current = quirkSignal;
    setInputValue(() => riveViewRef.triggerInput("quirk"));
  }, [quirkSignal, riveViewRef]);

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

function clamp(value: number, min = 0, max = 1) {
  return Math.max(min, Math.min(max, value));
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
