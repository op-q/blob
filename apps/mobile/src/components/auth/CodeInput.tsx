import { useRef } from "react";
import { StyleSheet, TextInput, View } from "react-native";

import { colors, radius, spacing, typography } from "../../theme/theme";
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
    let numbers = rawValue.replace(/\D/g, "");

    if (!numbers) {
      const next = [...digits];
      next[index] = "";
      onChangeDigits(next);
      return;
    }

    if (numbers.length >= OTP_LENGTH) {
      onChangeDigits(numbers.slice(0, OTP_LENGTH).split(""));
      refs.current[OTP_LENGTH - 1]?.focus();
      return;
    }

    if (numbers.length > 1 && digits[index] && numbers.startsWith(digits[index])) {
      numbers = numbers.slice(-1);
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
    if (digits[index]) {
      const next = [...digits];
      next[index] = "";
      onChangeDigits(next);
      return;
    }

    if (index === 0) return;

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
            maxLength={OTP_LENGTH}
            onChangeText={(value) => updateFrom(index, value)}
            onKeyPress={({ nativeEvent }) => {
              if (nativeEvent.key === "Backspace") handleBackspace(index);
            }}
            onSubmitEditing={onSubmit}
            ref={(node) => {
              refs.current[index] = node;
            }}
            returnKeyType="done"
            selectTextOnFocus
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
    color: colors.textDark,
    flex: 1,
    fontFamily: typography.family.semiBold,
    fontSize: 18,
    height: 58,
    letterSpacing: 0,
    textAlign: "center"
  },
  slot: {
    backgroundColor: colors.field,
    borderRadius: radius.secondary,
    flex: 1,
    height: 58,
    justifyContent: "center"
  },
  slotFilled: {
    backgroundColor: colors.field
  }
});
