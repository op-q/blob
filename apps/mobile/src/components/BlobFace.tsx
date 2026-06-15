import { useEffect, useRef, useState } from "react";
import { Animated, Easing, StyleSheet, View } from "react-native";
import Svg, { Path, Rect } from "react-native-svg";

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
  leftEyeHeight: number;
  leftEyeTilt: number;
  leftEyeWidth: number;
  leftEyeX: number;
  leftEyeY: number;
  mouthCurve: number;
  mouthTilt: number;
  mouthOpen: number;
  mouthStrokeWidth: number;
  mouthWidth: number;
  mouthX: number;
  mouthY: number;
  opacity: number;
  rightEyeHeight: number;
  rightEyeTilt: number;
  rightEyeWidth: number;
  rightEyeX: number;
  rightEyeY: number;
};

type BlinkState = {
  left: number;
  right: number;
};

type BlinkPattern = "both" | "left" | "right" | "staggered";

const FACE_VARIANTS: Record<BlobFaceState, FaceParams[]> = {
  sleeping: [
    face({
      leftEyeHeight: 10,
      leftEyeWidth: 9,
      leftEyeY: 69,
      mouthCurve: 1,
      mouthWidth: 30,
      opacity: 0.58,
      rightEyeHeight: 3,
      rightEyeWidth: 46,
      rightEyeY: 70
    }),
    face({
      bodyTilt: -1,
      leftEyeHeight: 8,
      leftEyeWidth: 6,
      leftEyeY: 70,
      mouthCurve: 2,
      mouthWidth: 30,
      opacity: 0.52,
      rightEyeHeight: 2,
      rightEyeWidth: 38,
      rightEyeY: 71
    })
  ],
  knocked_out: [
    face({
      bodyScaleY: 0.97,
      bodyTilt: 3,
      leftEyeHeight: 14,
      leftEyeTilt: -12,
      leftEyeWidth: 8,
      mouthCurve: -5,
      mouthTilt: 4,
      mouthWidth: 28,
      opacity: 0.48,
      rightEyeHeight: 2,
      rightEyeTilt: -7,
      rightEyeWidth: 50
    }),
    face({
      bodyScaleY: 0.96,
      bodyTilt: -3,
      leftEyeHeight: 7,
      leftEyeWidth: 8,
      leftEyeY: 71,
      mouthCurve: -5,
      mouthWidth: 22,
      opacity: 0.44,
      rightEyeHeight: 3,
      rightEyeTilt: 5,
      rightEyeWidth: 42,
      rightEyeY: 72
    })
  ],
  waking: [
    face({
      bodyScaleY: 1.02,
      bodyTilt: -1,
      leftEyeHeight: 58,
      leftEyeWidth: 16,
      mouthCurve: 4,
      mouthOpen: 8,
      mouthWidth: 24,
      rightEyeHeight: 5,
      rightEyeWidth: 58
    }),
    face({
      bodyTilt: 1.5,
      leftEyeHeight: 38,
      leftEyeTilt: 3,
      mouthCurve: 5,
      mouthWidth: 42,
      rightEyeHeight: 5,
      rightEyeTilt: -2,
      rightEyeWidth: 54
    })
  ],
  idle: [
    face({
      leftEyeHeight: 48,
      leftEyeWidth: 15,
      mouthCurve: 12,
      mouthWidth: 70,
      rightEyeHeight: 8,
      rightEyeWidth: 60
    }),
    face({
      leftEyeTilt: 2,
      mouthCurve: 12,
      mouthWidth: 58,
      rightEyeHeight: 8,
      rightEyeTilt: -1
    })
  ],
  listening: [
    face({
      bodyScaleY: 1.025,
      leftEyeHeight: 64,
      leftEyeWidth: 17,
      mouthCurve: 3,
      mouthOpen: 1,
      mouthWidth: 34,
      rightEyeHeight: 14,
      rightEyeWidth: 72
    }),
    face({
      bodyTilt: -1,
      leftEyeHeight: 54,
      leftEyeTilt: -2,
      leftEyeWidth: 13,
      mouthCurve: 4,
      mouthWidth: 34,
      rightEyeHeight: 12,
      rightEyeTilt: 2,
      rightEyeWidth: 54
    })
  ],
  thinking: [
    face({
      bodyTilt: -3,
      leftEyeHeight: 38,
      leftEyeTilt: -12,
      leftEyeWidth: 9,
      mouthCurve: -2,
      mouthTilt: -4,
      mouthWidth: 18,
      mouthX: 112,
      rightEyeHeight: 5,
      rightEyeTilt: 8,
      rightEyeWidth: 34
    }),
    face({
      bodyTilt: 2,
      leftEyeHeight: 36,
      leftEyeTilt: 7,
      leftEyeWidth: 10,
      mouthCurve: 0,
      mouthWidth: 18,
      mouthX: 124,
      rightEyeHeight: 4,
      rightEyeTilt: 5,
      rightEyeWidth: 34
    })
  ],
  speaking: [
    face({
      bodyScaleY: 1.02,
      leftEyeHeight: 46,
      leftEyeWidth: 15,
      mouthCurve: 7,
      mouthOpen: 8,
      mouthWidth: 48,
      rightEyeHeight: 8,
      rightEyeWidth: 58
    }),
    face({
      bodyScaleY: 1.025,
      leftEyeHeight: 48,
      leftEyeTilt: -2,
      mouthCurve: 10,
      mouthOpen: 9,
      mouthWidth: 60,
      rightEyeHeight: 10,
      rightEyeTilt: 2,
      rightEyeWidth: 58
    })
  ],
  focused: [
    face({
      leftEyeHeight: 32,
      leftEyeWidth: 8,
      mouthCurve: -1,
      mouthWidth: 26,
      rightEyeHeight: 5,
      rightEyeWidth: 68
    }),
    face({
      bodyTilt: -1,
      leftEyeHeight: 34,
      leftEyeWidth: 8,
      mouthCurve: -1,
      mouthWidth: 22,
      rightEyeHeight: 4,
      rightEyeTilt: -2,
      rightEyeWidth: 44
    })
  ],
  working: [
    face({
      bodyScaleY: 1.015,
      bodyTilt: 1,
      leftEyeHeight: 30,
      leftEyeWidth: 8,
      mouthCurve: 0,
      mouthOpen: 1,
      mouthWidth: 18,
      rightEyeHeight: 4,
      rightEyeTilt: -2,
      rightEyeWidth: 36
    }),
    face({
      bodyTilt: 1,
      leftEyeHeight: 40,
      leftEyeTilt: -3,
      leftEyeWidth: 9,
      mouthCurve: 0,
      mouthWidth: 20,
      rightEyeHeight: 5,
      rightEyeTilt: 3,
      rightEyeWidth: 36
    })
  ],
  waiting_for_approval: [
    face({
      bodyScaleY: 1.02,
      leftEyeHeight: 66,
      leftEyeWidth: 18,
      mouthCurve: -1,
      mouthWidth: 30,
      rightEyeHeight: 15,
      rightEyeWidth: 74
    }),
    face({
      bodyTilt: -1,
      leftEyeHeight: 44,
      leftEyeWidth: 13,
      mouthCurve: 1,
      mouthWidth: 26,
      rightEyeHeight: 10,
      rightEyeTilt: -2,
      rightEyeWidth: 54
    })
  ],
  happy: [
    face({
      bodyScaleY: 1.035,
      leftEyeHeight: 20,
      leftEyeWidth: 20,
      mouthCurve: 20,
      mouthWidth: 86,
      rightEyeHeight: 5,
      rightEyeWidth: 70
    }),
    face({
      bodyScaleY: 1.04,
      bodyTilt: 1,
      leftEyeHeight: 16,
      leftEyeWidth: 18,
      mouthCurve: 20,
      mouthWidth: 82,
      rightEyeHeight: 4,
      rightEyeWidth: 66
    })
  ],
  confused: [
    face({
      bodyTilt: -5,
      leftEyeHeight: 54,
      leftEyeTilt: -16,
      leftEyeWidth: 13,
      mouthCurve: -5,
      mouthTilt: -8,
      mouthWidth: 24,
      mouthX: 116,
      rightEyeHeight: 13,
      rightEyeTilt: 12,
      rightEyeWidth: 46
    }),
    face({
      bodyTilt: 3,
      leftEyeHeight: 30,
      leftEyeTilt: 9,
      leftEyeWidth: 10,
      mouthCurve: -2,
      mouthTilt: 4,
      mouthWidth: 24,
      rightEyeHeight: 12,
      rightEyeTilt: -5,
      rightEyeWidth: 44
    })
  ],
  concerned: [
    face({
      bodyScaleY: 0.985,
      leftEyeHeight: 30,
      leftEyeWidth: 10,
      mouthCurve: -13,
      mouthWidth: 50,
      opacity: 0.86,
      rightEyeHeight: 6,
      rightEyeWidth: 50
    }),
    face({
      bodyScaleY: 0.98,
      bodyTilt: -1,
      leftEyeHeight: 28,
      leftEyeWidth: 10,
      mouthCurve: -8,
      mouthWidth: 36,
      opacity: 0.82,
      rightEyeHeight: 6,
      rightEyeWidth: 44
    })
  ],
  done: [
    face({
      bodyScaleY: 1.03,
      leftEyeHeight: 28,
      leftEyeWidth: 16,
      mouthCurve: 18,
      mouthWidth: 76,
      rightEyeHeight: 5,
      rightEyeWidth: 64
    }),
    face({
      bodyTilt: 1.5,
      leftEyeHeight: 22,
      leftEyeWidth: 15,
      mouthCurve: 17,
      mouthWidth: 68,
      rightEyeHeight: 5,
      rightEyeWidth: 58
    })
  ],
  error: [
    face({
      bodyScaleY: 0.985,
      bodyTilt: -2,
      leftEyeHeight: 16,
      leftEyeTilt: -12,
      leftEyeWidth: 9,
      mouthCurve: -17,
      mouthOpen: 1,
      mouthTilt: 2,
      mouthWidth: 44,
      rightEyeHeight: 3,
      rightEyeTilt: 7,
      rightEyeWidth: 56
    }),
    face({
      bodyTilt: -3,
      leftEyeHeight: 16,
      leftEyeWidth: 9,
      mouthCurve: -12,
      mouthWidth: 34,
      rightEyeHeight: 3,
      rightEyeWidth: 38
    })
  ]
};

export function BlobFace({ activity = 0, state }: BlobFaceProps) {
  const breath = useRef(new Animated.Value(0)).current;
  const transition = useRef(new Animated.Value(1)).current;
  const [blink, setBlink] = useState<BlinkState>({ left: 0, right: 0 });
  const [mouthPulse, setMouthPulse] = useState(0);
  const [transitionProgress, setTransitionProgress] = useState(1);
  const variants = FACE_VARIANTS[state];
  const params = variants[0];
  const previousParamsRef = useRef(params);
  const targetParamsRef = useRef(params);
  const transitionProgressRef = useRef(1);
  const visualParams = mixFaceParams(
    previousParamsRef.current,
    targetParamsRef.current,
    transitionProgress
  );
  const liveActivity = Math.max(0, Math.min(1, activity));
  const listenLift = state === "listening" ? liveActivity : 0;
  const speakingPulse = state === "speaking" ? mouthPulse : 0;
  const leftEyeHeight = blinkedSize(
    visualParams.leftEyeHeight + listenLift * 6,
    blink.left,
    2.5
  );
  const rightEyeHeight = blinkedSize(
    visualParams.rightEyeHeight + listenLift * 3,
    blink.right,
    1.8
  );
  const reactiveMouthCurve = visualParams.mouthCurve + listenLift * 4 + speakingPulse * 2;
  const reactiveMouthOpen = visualParams.mouthOpen + listenLift * 3 + speakingPulse * 12;
  const reactiveMouthWidth = visualParams.mouthWidth + speakingPulse * 10;

  useEffect(() => {
    const listenerId = transition.addListener(({ value }) => {
      transitionProgressRef.current = value;
      setTransitionProgress(value);
    });

    return () => transition.removeListener(listenerId);
  }, [transition]);

  useEffect(() => {
    setBlink({ left: 0, right: 0 });
    setMouthPulse(0);

    if (targetParamsRef.current === params) {
      return undefined;
    }

    previousParamsRef.current = mixFaceParams(
      previousParamsRef.current,
      targetParamsRef.current,
      transitionProgressRef.current
    );
    targetParamsRef.current = params;
    transitionProgressRef.current = 0;
    setTransitionProgress(0);
    transition.stopAnimation();
    transition.setValue(0);

    const animation = Animated.timing(transition, {
      duration: faceTransitionDuration(state),
      easing: Easing.out(Easing.cubic),
      toValue: 1,
      useNativeDriver: false
    });

    animation.start(({ finished }) => {
      if (!finished) {
        return;
      }

      previousParamsRef.current = params;
      transitionProgressRef.current = 1;
      setTransitionProgress(1);
    });

    return () => animation.stop();
  }, [params, state, transition]);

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

  useEffect(() => {
    if (state === "speaking") {
      const timer = setInterval(() => {
        setMouthPulse(0.18 + Math.random() * 0.82);
      }, 115);

      return () => clearInterval(timer);
    }

    setMouthPulse(0);
    return undefined;
  }, [state]);

  useEffect(() => {
    if (state === "sleeping" || state === "knocked_out") {
      setBlink({ left: 0, right: 0 });
      return undefined;
    }

    let cancelled = false;
    const timers: Array<ReturnType<typeof setTimeout>> = [];
    const setTimer = (callback: () => void, delay: number) => {
      const timer = setTimeout(callback, delay);
      timers.push(timer);
    };

    const scheduleBlink = () => {
      if (cancelled) {
        return;
      }

      setTimer(runBlink, blinkDelay(state));
    };

    const runBlink = () => {
      if (cancelled) {
        return;
      }

      const pattern = blinkPattern(state);
      if (pattern === "staggered") {
        setBlink({ left: 1, right: 0 });
        setTimer(() => setBlink({ left: 0, right: 1 }), 85);
        setTimer(() => setBlink({ left: 0, right: 0 }), 175);
        setTimer(scheduleBlink, 220);
        return;
      }

      setBlink({
        left: pattern === "both" || pattern === "left" ? 1 : 0,
        right: pattern === "both" || pattern === "right" ? 1 : 0
      });
      setTimer(() => setBlink({ left: 0, right: 0 }), 105);
      setTimer(scheduleBlink, 155);
    };

    scheduleBlink();

    return () => {
      cancelled = true;
      for (const timer of timers) {
        clearTimeout(timer);
      }
    };
  }, [state]);

  const translateY = breath.interpolate({
    inputRange: [0, 1],
    outputRange: [0, verticalBreathAmount(state)]
  });

  return (
    <View style={styles.wrap}>
      <Animated.View
        style={[
          styles.shadow,
          {
            opacity: visualParams.opacity,
            transform: [
              { translateY },
              { rotate: `${visualParams.bodyTilt}deg` },
              { scaleX: visualParams.bodyScaleX },
              { scaleY: visualParams.bodyScaleY }
            ]
          }
        ]}
      >
        <Svg height={224} viewBox="0 0 240 168" width={320}>
          <Rect
            fill={colors.textDark}
            height={leftEyeHeight}
            rx={eyeCornerRadius(visualParams.leftEyeWidth, leftEyeHeight)}
            ry={eyeCornerRadius(visualParams.leftEyeWidth, leftEyeHeight)}
            width={visualParams.leftEyeWidth}
            x={visualParams.leftEyeX - visualParams.leftEyeWidth / 2}
            y={visualParams.leftEyeY - leftEyeHeight / 2}
            transform={`rotate(${visualParams.leftEyeTilt} ${visualParams.leftEyeX} ${visualParams.leftEyeY})`}
          />
          <Rect
            fill={colors.textDark}
            height={rightEyeHeight}
            rx={eyeCornerRadius(visualParams.rightEyeWidth, rightEyeHeight)}
            ry={eyeCornerRadius(visualParams.rightEyeWidth, rightEyeHeight)}
            width={visualParams.rightEyeWidth}
            x={visualParams.rightEyeX - visualParams.rightEyeWidth / 2}
            y={visualParams.rightEyeY - rightEyeHeight / 2}
            transform={`rotate(${visualParams.rightEyeTilt} ${visualParams.rightEyeX} ${visualParams.rightEyeY})`}
          />
          {reactiveMouthOpen > 5 ? (
            <Path
              d={openMouthPath(
                reactiveMouthWidth,
                reactiveMouthCurve,
                reactiveMouthOpen,
                visualParams.mouthX,
                visualParams.mouthY
              )}
              fill={colors.textDark}
              opacity={0.92}
              transform={`rotate(${visualParams.mouthTilt} ${visualParams.mouthX} ${visualParams.mouthY})`}
            />
          ) : null}
          <Path
            d={mouthPath(
              reactiveMouthWidth,
              reactiveMouthCurve,
              visualParams.mouthX,
              visualParams.mouthY
            )}
            fill="none"
            stroke={colors.textDark}
            strokeLinecap="round"
            strokeWidth={visualParams.mouthStrokeWidth + speakingPulse * 0.7}
            transform={`rotate(${visualParams.mouthTilt} ${visualParams.mouthX} ${visualParams.mouthY})`}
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
    leftEyeHeight: 44,
    leftEyeTilt: 0,
    leftEyeWidth: 13,
    leftEyeX: 42,
    leftEyeY: 66,
    mouthCurve: 12,
    mouthTilt: 0,
    mouthOpen: 0,
    mouthStrokeWidth: 4.8,
    mouthWidth: 64,
    mouthX: 120,
    mouthY: 106,
    opacity: 1,
    rightEyeHeight: 8,
    rightEyeTilt: 0,
    rightEyeWidth: 54,
    rightEyeX: 198,
    rightEyeY: 66,
    ...params
  };
}

function blinkedSize(size: number, blinkAmount: number, minimumSize: number) {
  return Math.max(minimumSize, size * (1 - blinkAmount * 0.94));
}

function mixFaceParams(from: FaceParams, to: FaceParams, progress: number): FaceParams {
  const amount = clamp(progress);

  return {
    bodyScaleX: mix(from.bodyScaleX, to.bodyScaleX, amount),
    bodyScaleY: mix(from.bodyScaleY, to.bodyScaleY, amount),
    bodyTilt: mix(from.bodyTilt, to.bodyTilt, amount),
    leftEyeHeight: mix(from.leftEyeHeight, to.leftEyeHeight, amount),
    leftEyeTilt: mix(from.leftEyeTilt, to.leftEyeTilt, amount),
    leftEyeWidth: mix(from.leftEyeWidth, to.leftEyeWidth, amount),
    leftEyeX: mix(from.leftEyeX, to.leftEyeX, amount),
    leftEyeY: mix(from.leftEyeY, to.leftEyeY, amount),
    mouthCurve: mix(from.mouthCurve, to.mouthCurve, amount),
    mouthTilt: mix(from.mouthTilt, to.mouthTilt, amount),
    mouthOpen: mix(from.mouthOpen, to.mouthOpen, amount),
    mouthStrokeWidth: mix(from.mouthStrokeWidth, to.mouthStrokeWidth, amount),
    mouthWidth: mix(from.mouthWidth, to.mouthWidth, amount),
    mouthX: mix(from.mouthX, to.mouthX, amount),
    mouthY: mix(from.mouthY, to.mouthY, amount),
    opacity: mix(from.opacity, to.opacity, amount),
    rightEyeHeight: mix(from.rightEyeHeight, to.rightEyeHeight, amount),
    rightEyeTilt: mix(from.rightEyeTilt, to.rightEyeTilt, amount),
    rightEyeWidth: mix(from.rightEyeWidth, to.rightEyeWidth, amount),
    rightEyeX: mix(from.rightEyeX, to.rightEyeX, amount),
    rightEyeY: mix(from.rightEyeY, to.rightEyeY, amount)
  };
}

function faceTransitionDuration(state: BlobFaceState) {
  if (state === "waking") {
    return 360;
  }

  if (state === "sleeping" || state === "knocked_out") {
    return 460;
  }

  if (state === "speaking") {
    return 170;
  }

  return 280;
}

function mix(from: number, to: number, progress: number) {
  return from + (to - from) * progress;
}

function clamp(value: number) {
  return Math.max(0, Math.min(1, value));
}

function eyeCornerRadius(width: number, height: number) {
  return Math.min(5, Math.max(1.8, Math.min(width, height) * 0.24));
}

function verticalBreathAmount(state: BlobFaceState) {
  if (state === "sleeping" || state === "knocked_out") {
    return -0.6;
  }

  if (state === "happy") {
    return -4;
  }

  return -1.4;
}

function mouthPath(width: number, curve: number, x: number, y: number) {
  const left = x - width / 2;
  const right = x + width / 2;
  const controlY = y + curve;

  return `M ${left} ${y} Q ${x} ${controlY} ${right} ${y}`;
}

function openMouthPath(
  width: number,
  curve: number,
  open: number,
  x: number,
  y: number
) {
  const left = x - width / 2;
  const right = x + width / 2;
  const topY = y - open * 0.12;
  const topControlY = y + curve * 0.45;
  const bottomControlY = y + curve + open;

  return [
    `M ${left} ${topY}`,
    `Q ${x} ${topControlY} ${right} ${topY}`,
    `Q ${x} ${bottomControlY} ${left} ${topY}`,
    "Z"
  ].join(" ");
}

function blinkDelay(state: BlobFaceState) {
  if (state === "sleeping" || state === "knocked_out") {
    return 2600 + Math.random() * 2400;
  }

  if (state === "thinking" || state === "working") {
    return 900 + Math.random() * 1500;
  }

  if (state === "speaking") {
    return 1300 + Math.random() * 1800;
  }

  return 1600 + Math.random() * 2500;
}

function blinkPattern(state: BlobFaceState): BlinkPattern {
  const roll = Math.random();

  if (state === "thinking" || state === "confused" || state === "working") {
    if (roll < 0.36) return "left";
    if (roll < 0.68) return "right";
    if (roll < 0.84) return "staggered";
    return "both";
  }

  if (state === "happy" || state === "done") {
    if (roll < 0.6) return "both";
    if (roll < 0.8) return "left";
    return "right";
  }

  if (roll < 0.46) return "both";
  if (roll < 0.68) return "left";
  if (roll < 0.9) return "right";
  return "staggered";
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
