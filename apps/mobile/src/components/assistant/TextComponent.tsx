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
