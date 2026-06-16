import { StyleSheet, Text, View } from "react-native";

import { borders, colors, spacing, typography } from "../../theme/theme";
import type { AssistantComponent, ButtonTone } from "../../types/blob";

type StatusComponentProps = {
  component: Extract<AssistantComponent, { kind: "status" }>;
};

export function StatusComponent({ component }: StatusComponentProps) {
  return (
    <View style={styles.row}>
      <View style={[styles.dot, toneDot(component.tone ?? "grey")]} />
      <Text style={styles.label}>{component.label}</Text>
      {component.value ? <Text style={styles.value}>{component.value}</Text> : null}
    </View>
  );
}

function toneDot(tone: ButtonTone) {
  switch (tone) {
    case "green":
      return styles.green;
    case "red":
      return styles.red;
    case "grey":
      return styles.grey;
  }
}

const styles = StyleSheet.create({
  dot: {
    borderRadius: 999,
    height: 10,
    width: 10
  },
  green: {
    backgroundColor: colors.textLight
  },
  grey: {
    backgroundColor: colors.border
  },
  label: {
    color: colors.textLight,
    fontFamily: typography.family.bold,
    fontSize: typography.sizeSmall,
    letterSpacing: typography.letterSpacingTight
  },
  red: {
    backgroundColor: colors.danger
  },
  row: {
    alignItems: "center",
    backgroundColor: colors.card,
    borderColor: colors.card,
    borderRadius: 8,
    borderWidth: borders.xs,
    flexDirection: "row",
    gap: spacing.sm,
    padding: spacing.xl
  },
  value: {
    color: colors.textLight,
    flex: 1,
    fontFamily: typography.family.regular,
    fontSize: typography.sizeSmall
  }
});
