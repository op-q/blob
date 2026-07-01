import { StyleSheet, Text, View } from "react-native";

import { colors, radius, spacing, typography } from "../../theme/theme";
import type { BlobPrompt } from "../../types/blob";
import { Button } from "../ui/Button";

type ConnectPromptProps = {
  onConnect: () => void;
  prompt: BlobPrompt | null;
};

// The only thing that ever shares the screen with Blob's face: a single connect
// button when Blob needs a connection, or a muted pill when it's offline.
export function ConnectPrompt({ onConnect, prompt }: ConnectPromptProps) {
  if (!prompt) {
    return null;
  }

  if (prompt.kind === "connect") {
    return (
      <View style={styles.wrap}>
        <Button
          accessibilityLabel="Connect"
          label={prompt.label}
          onPress={onConnect}
          tone="green"
        />
      </View>
    );
  }

  return (
    <View style={styles.wrap}>
      <View style={styles.pill}>
        <Text style={styles.pillText}>{prompt.label}</Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  pill: {
    backgroundColor: colors.field,
    borderRadius: radius.circle,
    paddingHorizontal: spacing.xl,
    paddingVertical: spacing.sm
  },
  pillText: {
    color: colors.muted,
    fontFamily: typography.family.medium,
    fontSize: typography.sizeSmall
  },
  wrap: {
    alignItems: "center"
  }
});
