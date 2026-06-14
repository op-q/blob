import { useRef } from "react";
import { StyleSheet, TextInput, View } from "react-native";

import { borders, colors, spacing, typography } from "../../theme/theme";
import { OTP_LENGTH } from "../../features/auth/auth.service";

type CodeInputProps = {
  digits: string[];
  disabled?: boolean;
  onChangeDigits: (digits: string[]) => void;
  onSubmit: () => void;
};

export function CodeInput({
  digits,
  disabled = false,
  onChangeDigits,
  onSubmit
}: CodeInputProps) {
  const refs = useRef<Array<TextInput | null>>([]);

  const updateFrom = (index: number, rawValue: string) => {
    const numbers = rawValue.replace(/\D/g, "");

    if (!numbers) {
      const next = [...digits];
      next[index] = "";
      onChangeDigits(next);
      return;
    }

    const next = [...digits];
    numbers
      .slice(0, OTP_LENGTH - index)
      .split("")
      .forEach((digit, offset) => {
        next[index + offset] = digit;
      });
    onChangeDigits(next);

    const nextIndex = Math.min(index + numbers.length, OTP_LENGTH - 1);
    refs.current[nextIndex]?.focus();
  };

  const handleBackspace = (index: number) => {
    if (digits[index] || index === 0) return;

    const next = [...digits];
    next[index - 1] = "";
    onChangeDigits(next);
    refs.current[index - 1]?.focus();
  };

  return (
    <View style={styles.fields}>
      {digits.map((digit, index) => (
        <View
          key={`code-${index}`}
          style={[styles.slot, digit ? styles.slotFilled : null]}
        >
          <TextInput
            accessibilityLabel={`Digit ${index + 1} of ${OTP_LENGTH}`}
            autoComplete={index === 0 ? "one-time-code" : "off"}
            editable={!disabled}
            inputMode="numeric"
            keyboardType="number-pad"
            maxLength={index === 0 ? OTP_LENGTH : 1}
            onChangeText={(value) => updateFrom(index, value)}
            onKeyPress={({ nativeEvent }) => {
              if (nativeEvent.key === "Backspace") handleBackspace(index);
            }}
            onSubmitEditing={onSubmit}
            ref={(node) => {
              refs.current[index] = node;
            }}
            returnKeyType="done"
            style={styles.input}
            textContentType={index === 0 ? "oneTimeCode" : "none"}
            value={digit}
          />
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  fields: {
    flexDirection: "row",
    gap: spacing.sm,
    width: "100%"
  },
  input: {
    color: colors.textPrimary,
    flex: 1,
    fontSize: 18,
    fontWeight: typography.weightBold,
    height: 52,
    letterSpacing: 0,
    paddingBottom: 8,
    textAlign: "center"
  },
  slot: {
    borderBottomColor: colors.borderSecondary,
    borderBottomWidth: borders.md,
    flex: 1,
    height: 52,
    justifyContent: "center"
  },
  slotFilled: {
    borderBottomColor: colors.accentPrimary
  }
});
