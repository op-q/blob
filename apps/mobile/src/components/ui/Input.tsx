import { StyleSheet, TextInput } from "react-native";
import type { TextInputProps } from "react-native";

import { colors, radius, typography } from "../../theme/theme";

type InputProps = TextInputProps & {
  compact?: boolean;
};

export function Input({ compact = false, style, ...props }: InputProps) {
  return (
    <TextInput
      placeholderTextColor={colors.muted}
      style={[compact ? styles.compact : styles.base, style]}
      {...props}
    />
  );
}

const styles = StyleSheet.create({
  base: {
    backgroundColor: colors.field,
    borderRadius: radius.secondary,
    color: colors.textDark,
    fontFamily: typography.family.regular,
    fontSize: 18,
    height: 58,
    letterSpacing: typography.letterSpacingTight,
    paddingHorizontal: 20
  },
  compact: {
    backgroundColor: colors.field,
    borderRadius: radius.secondary,
    color: colors.textDark,
    fontFamily: typography.family.regular,
    fontSize: typography.sizeBase,
    letterSpacing: typography.letterSpacingTight,
    maxHeight: 110,
    minHeight: 58,
    paddingHorizontal: 18,
    paddingVertical: 12
  }
});
