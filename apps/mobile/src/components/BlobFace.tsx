import { useEffect, useRef } from "react";
import { Animated, Easing, StyleSheet, View } from "react-native";
import Svg, { Ellipse, Path } from "react-native-svg";

import { colors } from "../theme/theme";
import type { BlobFaceState } from "../types/blob";

type BlobFaceProps = {
  activity?: number;
  state: BlobFaceState;
};

type FaceParams = {
  bodyScaleX: number;
  bodyScaleY: number;
  bodyTilt: number;
  eyeHeight: number;
  eyeWidth: number;
  eyeY: number;
  leftEyeX: number;
  mouthCurve: number;
  mouthOpen: number;
  mouthWidth: number;
  opacity: number;
};

const FACE_PARAMS: Record<BlobFaceState, FaceParams> = {
  sleeping: face({
    eyeHeight: 2,
    eyeWidth: 28,
    eyeY: 91,
    mouthCurve: 2,
    mouthWidth: 28,
    opacity: 0.72
  }),
  waking: face({
    bodyScaleY: 1.02,
    eyeHeight: 13,
    eyeY: 88,
    mouthCurve: 7,
    mouthOpen: 2
  }),
  idle: face({}),
  listening: face({
    bodyScaleY: 1.025,
    eyeHeight: 21,
    eyeWidth: 23,
    eyeY: 85,
    mouthCurve: 2,
    mouthWidth: 30
  }),
  thinking: face({
    bodyTilt: -1.5,
    eyeHeight: 10,
    eyeWidth: 24,
    eyeY: 88,
    leftEyeX: 83,
    mouthCurve: -1,
    mouthWidth: 24
  }),
  speaking: face({
    bodyScaleY: 1.02,
    eyeHeight: 17,
    mouthCurve: 7,
    mouthOpen: 12,
    mouthWidth: 38
  }),
  focused: face({
    eyeHeight: 10,
    eyeWidth: 27,
    mouthCurve: 0,
    mouthWidth: 28
  }),
  working: face({
    eyeHeight: 9,
    eyeWidth: 25,
    mouthCurve: 0,
    mouthOpen: 1,
    mouthWidth: 24
  }),
  waiting_for_approval: face({
    eyeHeight: 20,
    eyeWidth: 21,
    eyeY: 85,
    mouthCurve: 1,
    mouthWidth: 30
  }),
  happy: face({
    bodyScaleY: 1.035,
    eyeHeight: 3,
    eyeWidth: 30,
    mouthCurve: 16,
    mouthWidth: 48
  }),
  confused: face({
    bodyTilt: -2,
    eyeHeight: 15,
    eyeWidth: 23,
    mouthCurve: -4,
    mouthWidth: 28
  }),
  concerned: face({
    bodyScaleY: 0.985,
    eyeHeight: 13,
    eyeWidth: 24,
    eyeY: 90,
    mouthCurve: -9,
    mouthWidth: 34
  }),
  done: face({
    bodyScaleY: 1.03,
    eyeHeight: 14,
    mouthCurve: 14,
    mouthWidth: 44
  }),
  error: face({
    bodyScaleY: 0.985,
    eyeHeight: 8,
    eyeWidth: 26,
    mouthCurve: -13,
    mouthOpen: 1,
    mouthWidth: 36
  })
};

export function BlobFace({ activity = 0, state }: BlobFaceProps) {
  const breath = useRef(new Animated.Value(0)).current;
  const params = FACE_PARAMS[state];
  const liveActivity = Math.max(0, Math.min(1, activity));
  const reactiveEyeHeight = params.eyeHeight + (state === "listening" ? liveActivity * 8 : 0);
  const reactiveMouthCurve = params.mouthCurve + (state === "listening" ? liveActivity * 9 : 0);
  const reactiveMouthOpen = params.mouthOpen + (state === "listening" ? liveActivity * 8 : 0);

  useEffect(() => {
    const duration = state === "working" ? 950 : 2200;
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(breath, {
          duration,
          easing: Easing.inOut(Easing.sin),
          toValue: 1,
          useNativeDriver: true
        }),
        Animated.timing(breath, {
          duration,
          easing: Easing.inOut(Easing.sin),
          toValue: 0,
          useNativeDriver: true
        })
      ])
    );
    loop.start();
    return () => loop.stop();
  }, [breath, state]);

  const translateY = breath.interpolate({
    inputRange: [0, 1],
    outputRange: [0, state === "happy" ? -5 : -2]
  });

  return (
    <View style={styles.wrap}>
      <Animated.View
        style={[
          styles.shadow,
          {
            opacity: params.opacity,
            transform: [
              { translateY },
              { rotate: `${params.bodyTilt}deg` },
              { scaleX: params.bodyScaleX },
              { scaleY: params.bodyScaleY }
            ]
          }
        ]}
      >
        <Svg height={224} viewBox="0 0 240 168" width={320}>
          <Ellipse
            cx={params.leftEyeX}
            cy={params.eyeY}
            fill={colors.textPrimary}
            rx={params.eyeWidth / 2}
            ry={reactiveEyeHeight / 2}
          />
          <Ellipse
            cx={240 - params.leftEyeX}
            cy={params.eyeY}
            fill={colors.textPrimary}
            rx={params.eyeWidth / 2}
            ry={reactiveEyeHeight / 2}
          />
          <Path
            d={mouthPath(params.mouthWidth, reactiveMouthCurve, reactiveMouthOpen)}
            fill="none"
            stroke={colors.textPrimary}
            strokeLinecap="round"
            strokeWidth={4.5}
          />
        </Svg>
      </Animated.View>
    </View>
  );
}

function face(params: Partial<FaceParams>): FaceParams {
  return {
    bodyScaleX: 1,
    bodyScaleY: 1,
    bodyTilt: 0,
    eyeHeight: 16,
    eyeWidth: 22,
    eyeY: 88,
    leftEyeX: 84,
    mouthCurve: 5,
    mouthOpen: 0,
    mouthWidth: 36,
    opacity: 1,
    ...params
  };
}

function mouthPath(width: number, curve: number, open: number) {
  const left = 120 - width / 2;
  const right = 120 + width / 2;
  const y = 124;
  const controlY = y + curve + open;

  return `M ${left} ${y} Q 120 ${controlY} ${right} ${y}`;
}

const styles = StyleSheet.create({
  shadow: {
    shadowColor: "transparent"
  },
  wrap: {
    alignItems: "center",
    height: 224,
    justifyContent: "center",
    width: 320
  }
});
