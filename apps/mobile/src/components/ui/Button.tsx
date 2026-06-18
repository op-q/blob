import type { ReactNode } from "react";
import { Pressable, StyleSheet, Text } from "react-native";

import { borders, colors, radius, spacing, typography } from "../../theme/theme";
import type { ButtonTone } from "../../types/blob";

type ButtonProps = {
  accessibilityLabel: string;
  children?: ReactNode;
  disabled?: boolean;
  fullWidth?: boolean;
  inverse?: boolean;
  label?: string;
  onPress: () => void;
  tone?: ButtonTone;
};

export function Button({
  accessibilityLabel,
  children,
  disabled = false,
  fullWidth = false,
  inverse = false,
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
        inverse && tone === "grey" ? styles.inverseOutline : null,
        fullWidth ? styles.fullWidth : null,
        pressed ? styles.pressed : null,
        disabled ? styles.disabled : null
      ]}
    >
      {children}
      {label ? (
        <Text
          style={[
            styles.label,
            labelToneStyles[tone],
            inverse && tone === "grey" ? styles.inverseLabel : null
          ]}
        >
          {label}
        </Text>
      ) : null}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: {
    alignItems: "center",
    alignSelf: "flex-start",
    borderColor: "transparent",
    borderRadius: radius.secondary,
    borderWidth: 0,
    flexDirection: "row",
    gap: spacing.sm,
    height: 58,
    justifyContent: "center",
    minWidth: 132,
    paddingHorizontal: spacing.xl
  },
  disabled: {
    opacity: 0.62
  },
  fullWidth: {
    alignSelf: "stretch",
    width: "100%"
  },
  inverseLabel: {
    color: colors.textLight
  },
  inverseOutline: {
    borderColor: colors.textLight,
    borderWidth: borders.xs
  },
  label: {
    fontFamily: typography.family.semiBold,
    fontSize: typography.sizeBase,
    letterSpacing: typography.letterSpacing
  },
  pressed: {
    opacity: 0.88,
    transform: [{ scale: 0.985 }]
  }
});

const toneStyles = StyleSheet.create({
  grey: {
    backgroundColor: colors.field,
    borderColor: "transparent"
  },
  green: {
    backgroundColor: colors.card,
    borderColor: colors.card
  },
  red: {
    backgroundColor: colors.danger,
    borderColor: colors.danger
  }
});

const labelToneStyles = StyleSheet.create({
  grey: {
    color: colors.textDark
  },
  green: {
    color: colors.textLight
  },
  red: {
    color: colors.textLight
  }
});
