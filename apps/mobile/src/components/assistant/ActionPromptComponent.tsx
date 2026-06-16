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
  const tone = component.primaryTone === "red" ? "red" : "grey";

  return (
    <View style={styles.block}>
      <Text style={styles.title}>{component.title}</Text>
      <Text style={styles.body}>{component.body}</Text>
      <Button
        accessibilityLabel={component.primaryLabel}
        inverse
        label={component.primaryLabel}
        onPress={onPress}
        tone={tone}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  block: {
    backgroundColor: colors.card,
    borderColor: colors.card,
    borderRadius: 8,
    borderWidth: borders.xs,
    gap: spacing.xl,
    padding: spacing.xxxl
  },
  body: {
    color: colors.textLight,
    fontFamily: typography.family.regular,
    fontSize: 15,
    lineHeight: 21
  },
  title: {
    color: colors.textLight,
    fontFamily: typography.family.bold,
    fontSize: typography.sizeBase
  }
});
