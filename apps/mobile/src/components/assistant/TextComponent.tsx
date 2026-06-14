import { StyleSheet, Text, View } from "react-native";

import { borders, colors, spacing, typography } from "../../theme/theme";
import type { AssistantComponent } from "../../types/blob";

type TextComponentProps = {
  component: Extract<AssistantComponent, { kind: "text" }>;
};

export function TextComponent({ component }: TextComponentProps) {
  return (
    <View style={styles.block}>
      {component.title ? <Text style={styles.title}>{component.title}</Text> : null}
      <Text style={styles.body}>{component.body}</Text>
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
