import { StyleSheet, Text, View } from "react-native";

import { borders, colors, spacing, typography } from "../../theme/theme";
import type { AssistantComponent } from "../../types/blob";
import { Button } from "../ui/Button";

type ActionPromptComponentProps = {
  component: Extract<AssistantComponent, { kind: "action_prompt" }>;
  onPress: () => void;
};

export function ActionPromptComponent({
  component,
  onPress
}: ActionPromptComponentProps) {
  return (
    <View style={styles.block}>
      <Text style={styles.title}>{component.title}</Text>
      <Text style={styles.body}>{component.body}</Text>
      <Button
        accessibilityLabel={component.primaryLabel}
        label={component.primaryLabel}
        onPress={onPress}
        tone={component.primaryTone ?? "green"}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  block: {
    backgroundColor: colors.backgroundTertiary,
    borderColor: colors.borderTertiary,
    borderRadius: 8,
    borderWidth: borders.xs,
    gap: spacing.xl,
    padding: spacing.xxxl
  },
  body: {
    color: colors.textTertiary,
    fontSize: 15,
    lineHeight: 21
  },
  title: {
    color: colors.textPrimary,
    fontSize: typography.sizeBase,
    fontWeight: typography.weightBold
  }
});
