import { StyleSheet, View } from "react-native";

import { borders, colors, spacing } from "../../theme/theme";
import { Button } from "../ui/Button";
import { Input } from "../ui/Input";

type ComposerBarProps = {
  onChangeText: (value: string) => void;
  onSubmit: () => void;
  value: string;
};

export function ComposerBar({ onChangeText, onSubmit, value }: ComposerBarProps) {
  return (
    <View style={styles.bar}>
      <Input
        compact
        multiline
        onChangeText={onChangeText}
        onSubmitEditing={onSubmit}
        placeholder="talk to Blob"
        style={styles.input}
        value={value}
      />
      <Button
        accessibilityLabel="Send message"
        label="send"
        onPress={onSubmit}
        tone="green"
      />
    </View>
  );
}

const styles = StyleSheet.create({
  bar: {
    alignItems: "flex-end",
    backgroundColor: colors.backgroundTertiary,
    borderTopColor: colors.borderTertiary,
    borderTopWidth: borders.xs,
    flexDirection: "row",
    gap: spacing.md,
    padding: spacing.lg
  },
  input: {
    flex: 1
  }
});
