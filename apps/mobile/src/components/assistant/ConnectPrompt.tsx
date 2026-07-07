import { useEffect, useState } from "react";
import { StyleSheet, Text, View } from "react-native";

import { colors, radius, spacing, typography } from "../../theme/theme";
import type { BlobPrompt } from "../../types/blob";
import { Button } from "../ui/Button";
import { Input } from "../ui/Input";

type ConnectPromptProps = {
  onConnect: (connector: string, key: string) => Promise<void>;
  prompt: BlobPrompt | null;
};

const CONNECTOR_LABELS: Record<string, string> = {
  calendar: "Calendar",
  codex_cloud: "Codex",
  github: "GitHub",
  web_search: "Web Search"
};

function connectorLabel(connector: string) {
  return CONNECTOR_LABELS[connector] ?? connector.replace(/_/g, " ");
}

// Temporary Blob-summoned prompt surface. Secrets go straight from mobile to
// the user's Blob server; they never pass through chat.
export function ConnectPrompt({ onConnect, prompt }: ConnectPromptProps) {
  const [key, setKey] = useState("");
  const [status, setStatus] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    setKey("");
    setStatus(null);
  }, [prompt?.kind === "connect" ? prompt.connector : prompt?.kind]);

  if (!prompt) {
    return null;
  }

  if (prompt.kind === "connect") {
    const label = connectorLabel(prompt.connector);
    const submit = async () => {
      const trimmed = key.trim();
      if (!trimmed) {
        setStatus("Paste the key first.");
        return;
      }

      setIsSubmitting(true);
      setStatus(null);
      try {
        await onConnect(prompt.connector, trimmed);
        setKey("");
      } catch (error) {
        setStatus(error instanceof Error ? error.message : "Could not connect.");
      } finally {
        setIsSubmitting(false);
      }
    };

    return (
      <View style={styles.card}>
        <View style={styles.copy}>
          <Text numberOfLines={1} style={styles.title}>
            Connect {label}
          </Text>
          <Text style={styles.body}>
            Add the key here. Blob stores it on your server, encrypted.
          </Text>
        </View>
        <Input
          autoCapitalize="none"
          autoCorrect={false}
          compact
          onChangeText={setKey}
          placeholder="API key"
          secureTextEntry
          style={styles.input}
          value={key}
        />
        <Button
          accessibilityLabel={`Connect ${label}`}
          disabled={isSubmitting}
          fullWidth
          label={isSubmitting ? "connecting..." : prompt.label || "connect"}
          onPress={submit}
          tone="green"
        />
        {status ? (
          <Text style={styles.status}>
            {status}
          </Text>
        ) : null}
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
  body: {
    color: colors.muted,
    fontFamily: typography.family.regular,
    fontSize: typography.sizeSmall,
    letterSpacing: typography.letterSpacing,
    lineHeight: 20
  },
  card: {
    borderColor: colors.border,
    borderRadius: radius.primary,
    borderWidth: 1,
    gap: spacing.lg,
    padding: spacing.lg,
    width: "100%"
  },
  copy: {
    gap: spacing.xs,
    minWidth: 0
  },
  input: {
    width: "100%"
  },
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
  status: {
    color: colors.danger,
    fontFamily: typography.family.medium,
    fontSize: typography.sizeSmall,
    letterSpacing: typography.letterSpacing,
    lineHeight: 20
  },
  title: {
    color: colors.textDark,
    fontFamily: typography.family.semiBold,
    fontSize: typography.sizeBase,
    letterSpacing: typography.letterSpacing,
    lineHeight: 22
  },
  wrap: {
    alignItems: "center"
  }
});
