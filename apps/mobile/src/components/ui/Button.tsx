import type { ReactNode } from "react";
import { Pressable, StyleSheet, Text } from "react-native";

import { colors, radius, spacing, typography } from "../../theme/theme";
import type { ButtonTone } from "../../types/blob";

type ButtonProps = {
  accessibilityLabel: string;
  children?: ReactNode;
  disabled?: boolean;
  fullWidth?: boolean;
  label?: string;
  onPress: () => void;
  tone?: ButtonTone;
};

export function Button({
  accessibilityLabel,
  children,
  disabled = false,
  fullWidth = false,
  label,
  onPress,
  tone = "grey"
}: ButtonProps) {
  return (
    <Pressable
      accessibilityLabel={accessibilityLabel}
      accessibilityRole="button"
      disabled={disabled}
      onPress={onPress}
      style={({ pressed }) => [
        styles.base,
        toneStyles[tone],
        fullWidth ? styles.fullWidth : null,
        pressed ? styles.pressed : null,
        disabled ? styles.disabled : null
      ]}
    >
      {children}
      {label ? <Text style={[styles.label, labelToneStyles[tone]]}>{label}</Text> : null}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: {
    alignItems: "center",
    alignSelf: "flex-start",
    borderRadius: radius.pill,
    flexDirection: "row",
    gap: spacing.sm,
    height: 52,
    justifyContent: "center",
    minWidth: 132,
    paddingHorizontal: spacing.xxl
  },
  disabled: {
    opacity: 0.62
  },
  fullWidth: {
    alignSelf: "stretch",
    width: "100%"
  },
  label: {
    fontSize: typography.sizeBase,
    fontWeight: typography.weightBold,
    letterSpacing: typography.letterSpacing
  },
  pressed: {
    opacity: 0.88,
    transform: [{ scale: 0.985 }]
  }
});

const toneStyles = StyleSheet.create({
  grey: {
    backgroundColor: colors.accentSecondary
  },
  green: {
    backgroundColor: colors.success
  },
  red: {
    backgroundColor: colors.danger
  }
});

const labelToneStyles = StyleSheet.create({
  grey: {
    color: colors.textPrimary
  },
  green: {
    color: "#f8fbff"
  },
  red: {
    color: "#f8fbff"
  }
});
