import { StyleSheet, TextInput } from "react-native";
import type { TextInputProps } from "react-native";

import { borders, colors, radius, typography } from "../../theme/theme";

type InputProps = TextInputProps & {
  compact?: boolean;
};

export function Input({ compact = false, style, ...props }: InputProps) {
  return (
    <TextInput
      placeholderTextColor={colors.textDark}
      style={[compact ? styles.compact : styles.base, style]}
      {...props}
    />
  );
}

const styles = StyleSheet.create({
  base: {
    backgroundColor: "transparent",
    borderColor: colors.border,
    borderRadius: radius.pill,
    borderWidth: borders.xs + borders.xs,
    color: colors.textDark,
    fontFamily: typography.family.regular,
    fontSize: typography.sizeBase,
    height: 52,
    letterSpacing: typography.letterSpacingTight,
    paddingHorizontal: 20
  },
  compact: {
    backgroundColor: "transparent",
    borderColor: colors.border,
    borderRadius: radius.pill,
    borderWidth: borders.xs + borders.xs,
    color: colors.textDark,
    fontFamily: typography.family.regular,
    fontSize: typography.sizeBase,
    letterSpacing: typography.letterSpacingTight,
    maxHeight: 110,
    minHeight: 52,
    paddingHorizontal: 18,
    paddingVertical: 12
  }
});
