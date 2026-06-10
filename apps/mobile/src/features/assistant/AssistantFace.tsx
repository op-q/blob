import type { FaceState } from "@nova/contracts";
import { useEffect, useRef } from "react";
import {
  Animated,
  Easing,
  Pressable,
  StyleSheet,
  Text,
  View
} from "react-native";
import { colors } from "../../theme/colors";

type AssistantFaceProps = {
  caption?: string;
  compact?: boolean;
  name?: string;
  onPress?: () => void;
  state: FaceState;
};

const stateColor: Record<FaceState, string> = {
  sleeping: colors.faint,
  waking: colors.ink,
  idle: colors.ink,
  listening: colors.accent,
  thinking: colors.ink,
  speaking: colors.ink,
  happy: colors.success,
  confused: colors.warning,
  concerned: colors.warning,
  focused: colors.ink,
  waiting_for_approval: colors.warning,
  working: colors.accent,
  error: colors.danger,
  done: colors.success
};

export function AssistantFace({
  caption,
  compact = false,
  name = "Nova",
  onPress,
  state
}: AssistantFaceProps) {
  const pulse = useRef(new Animated.Value(1)).current;
  const blink = useRef(new Animated.Value(1)).current;

  useEffect(() => {
    if (state === "listening" || state === "working" || state === "thinking") {
      const animation = Animated.loop(
        Animated.sequence([
          Animated.timing(pulse, {
            duration: 900,
            easing: Easing.inOut(Easing.ease),
            toValue: 1.035,
            useNativeDriver: true
          }),
          Animated.timing(pulse, {
            duration: 900,
            easing: Easing.inOut(Easing.ease),
            toValue: 1,
            useNativeDriver: true
          })
        ])
      );

      animation.start();
      return () => animation.stop();
    }

    pulse.setValue(1);
    return undefined;
  }, [pulse, state]);

  useEffect(() => {
    if (state !== "idle" && state !== "sleeping") {
      blink.setValue(1);
      return undefined;
    }

    const animation = Animated.loop(
      Animated.sequence([
        Animated.delay(2800),
        Animated.timing(blink, {
          duration: 90,
          toValue: 0.16,
          useNativeDriver: true
        }),
        Animated.timing(blink, {
          duration: 120,
          toValue: 1,
          useNativeDriver: true
        })
      ])
    );

    animation.start();
    return () => animation.stop();
  }, [blink, state]);

  const size = compact ? 118 : 228;
  const eyeColor = stateColor[state];

  return (
    <View style={styles.wrap}>
      <Pressable
        accessibilityLabel={`${name} face`}
        accessibilityRole="button"
        onPress={onPress}
        style={({ pressed }) => [styles.pressable, pressed && styles.pressed]}
      >
        <Animated.View
          style={[
            styles.face,
            {
              height: size,
              transform: [{ scale: pulse }],
              width: size
            }
          ]}
        >
          <View style={styles.eyeRow}>
            <Animated.View
              style={[
                styles.eye,
                eyeStyleForState(state, compact),
                { backgroundColor: eyeColor, transform: [{ scaleY: blink }] }
              ]}
            />
            <Animated.View
              style={[
                styles.eye,
                eyeStyleForState(state, compact),
                { backgroundColor: eyeColor, transform: [{ scaleY: blink }] }
              ]}
            />
          </View>
          <View style={[styles.mouth, mouthStyleForState(state, compact)]} />
        </Animated.View>
      </Pressable>
      <Text style={[styles.name, compact && styles.compactName]}>{name}</Text>
      {caption ? <Text style={styles.caption}>{caption}</Text> : null}
    </View>
  );
}

function eyeStyleForState(state: FaceState, compact: boolean) {
  const baseWidth = compact ? 24 : 38;
  const baseHeight = compact ? 16 : 26;

  switch (state) {
    case "sleeping":
      return { height: 4, width: baseWidth + 6 };
    case "confused":
      return { height: baseHeight - 4, width: baseWidth - 4 };
    case "waiting_for_approval":
      return { height: baseHeight - 2, width: baseWidth + 2 };
    case "listening":
      return { height: baseHeight + 4, width: baseWidth + 3 };
    default:
      return { height: baseHeight, width: baseWidth };
  }
}

function mouthStyleForState(state: FaceState, compact: boolean) {
  const scale = compact ? 0.68 : 1;

  switch (state) {
    case "speaking":
      return {
        borderRadius: 999,
        height: 34 * scale,
        width: 42 * scale
      };
    case "happy":
    case "done":
      return {
        backgroundColor: "transparent",
        borderBottomWidth: 5 * scale,
        borderColor: colors.success,
        borderRadius: 999,
        height: 22 * scale,
        width: 56 * scale
      };
    case "concerned":
    case "waiting_for_approval":
      return {
        height: 6 * scale,
        width: 52 * scale
      };
    case "sleeping":
      return {
        height: 4 * scale,
        width: 44 * scale
      };
    default:
      return {
        height: 9 * scale,
        width: 54 * scale
      };
  }
}

const styles = StyleSheet.create({
  wrap: {
    alignItems: "center"
  },
  pressable: {
    borderRadius: 999,
    padding: 12
  },
  pressed: {
    opacity: 0.78
  },
  face: {
    alignItems: "center",
    justifyContent: "center"
  },
  eyeRow: {
    flexDirection: "row",
    gap: 30,
    marginBottom: 38
  },
  eye: {
    borderRadius: 999
  },
  mouth: {
    backgroundColor: colors.ink,
    borderColor: colors.ink,
    borderRadius: 999
  },
  name: {
    color: colors.ink,
    fontSize: 24,
    fontWeight: "600",
    letterSpacing: 0,
    lineHeight: 30,
    marginTop: 4
  },
  compactName: {
    fontSize: 18,
    lineHeight: 24
  },
  caption: {
    color: colors.muted,
    fontSize: 14,
    lineHeight: 20,
    marginTop: 6,
    textAlign: "center"
  }
});
