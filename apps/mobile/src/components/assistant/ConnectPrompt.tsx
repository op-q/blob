import { useEffect, useState } from "react";
import { Linking, Pressable, StyleSheet, Text, View } from "react-native";

import type { BlobMcpAdmitFields } from "../../features/assistant/blobApi";
import { colors, radius, spacing, typography } from "../../theme/theme";
import type { BlobPrompt } from "../../types/blob";
import { Button } from "../ui/Button";
import { Input } from "../ui/Input";

type ConnectPromptProps = {
  onAdmitMcp: (fields: BlobMcpAdmitFields) => Promise<void>;
  onConnect: (
    connector: string,
    key: string,
    projectId?: string | null
  ) => Promise<void>;
  prompt: BlobPrompt | null;
};

const EMPTY_MCP_FIELDS: BlobMcpAdmitFields = {
  actions: "",
  command: "",
  docsUrl: "",
  name: "",
  url: ""
};

function connectScopeCopy(
  scope: string | null | undefined,
  projectName: string | null | undefined
): string {
  if (scope === "project" && projectName) {
    return `This connection is for project ${projectName} only.`;
  }
  if (scope === "global") {
    return "This connection is global and can be used inside projects.";
  }
  return "Tell Blob whether this is for the current project or global before submitting.";
}

// Temporary Blob-summoned prompt surface. Secrets go straight from mobile to
// the user's Blob server; they never pass through chat. The connector label,
// auth type, and key link are server-owned metadata from GET /v1/connectors.
export function ConnectPrompt({ onAdmitMcp, onConnect, prompt }: ConnectPromptProps) {
  const [key, setKey] = useState("");
  const [mcpFields, setMcpFields] = useState<BlobMcpAdmitFields>(EMPTY_MCP_FIELDS);
  const [status, setStatus] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    setKey("");
    setMcpFields(EMPTY_MCP_FIELDS);
    setStatus(null);
  }, [
    prompt?.kind === "connect" ? prompt.connector : prompt?.kind,
    prompt?.kind === "connect" ? prompt.projectId : null,
    prompt?.kind === "connect" ? prompt.scope : null
  ]);

  if (!prompt) {
    return null;
  }

  if (prompt.kind === "subscription") {
    return (
      <View style={styles.card}>
        <View style={styles.copy}>
          <Text style={styles.title}>Subscription required</Text>
          <Text style={styles.body}>{prompt.label}</Text>
          <Text style={styles.body}>
            Blob will recheck when the app returns to the foreground.
          </Text>
        </View>
      </View>
    );
  }

  if (prompt.kind === "connect" && prompt.authType === "mcp") {
    const setMcpField = (field: keyof BlobMcpAdmitFields) => (value: string) =>
      setMcpFields((current) => ({ ...current, [field]: value }));
    const submitMcp = async () => {
      if (prompt.scope !== "project" && prompt.scope !== "global") {
        setStatus("Confirm project-only or global with Blob first.");
        return;
      }
      if (!mcpFields.name.trim()) {
        setStatus("Give the MCP server a name first.");
        return;
      }
      if (!mcpFields.command.trim() && !mcpFields.url.trim()) {
        setStatus("Add the stdio command or the server URL.");
        return;
      }

      setIsSubmitting(true);
      setStatus(null);
      try {
        await onAdmitMcp({
          ...mcpFields,
          projectId: prompt.projectId
        });
      } catch (error) {
        setStatus(error instanceof Error ? error.message : "Could not check it.");
      } finally {
        setIsSubmitting(false);
      }
    };

    return (
      <View style={styles.card}>
        <View style={styles.copy}>
          <Text numberOfLines={1} style={styles.title}>
            Add MCP server
          </Text>
          <Text style={styles.body}>
            Point Blob at the server. It gets checked and saved to the catalog;
            nothing runs without approval.
          </Text>
          <Text style={styles.body}>
            {connectScopeCopy(prompt.scope, prompt.projectName)}
          </Text>
        </View>
        <Input
          autoCapitalize="none"
          autoCorrect={false}
          compact
          onChangeText={setMcpField("name")}
          placeholder="name"
          style={styles.input}
          value={mcpFields.name}
        />
        <Input
          autoCapitalize="none"
          autoCorrect={false}
          compact
          onChangeText={setMcpField("command")}
          placeholder="stdio command (npx ...)"
          style={styles.input}
          value={mcpFields.command}
        />
        <Input
          autoCapitalize="none"
          autoCorrect={false}
          compact
          keyboardType="url"
          onChangeText={setMcpField("url")}
          placeholder="or server URL"
          style={styles.input}
          value={mcpFields.url}
        />
        <Input
          autoCapitalize="none"
          autoCorrect={false}
          compact
          keyboardType="url"
          onChangeText={setMcpField("docsUrl")}
          placeholder="docs URL"
          style={styles.input}
          value={mcpFields.docsUrl}
        />
        <Input
          autoCapitalize="none"
          autoCorrect={false}
          compact
          onChangeText={setMcpField("actions")}
          placeholder="first actions, comma separated"
          style={styles.input}
          value={mcpFields.actions}
        />
        <Button
          accessibilityLabel="Check MCP server"
          disabled={isSubmitting}
          fullWidth
          label={isSubmitting ? "checking..." : "check server"}
          onPress={submitMcp}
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

  if (prompt.kind === "connect") {
    const label = prompt.label;
    const authType = prompt.authType ?? "api_key";
    const takesKey = authType === "api_key";
    const submit = async () => {
      if (prompt.scope !== "project" && prompt.scope !== "global") {
        setStatus("Confirm project-only or global with Blob first.");
        return;
      }
      const trimmed = key.trim();
      if (!trimmed) {
        setStatus("Paste the key first.");
        return;
      }

      setIsSubmitting(true);
      setStatus(null);
      try {
        await onConnect(prompt.connector, trimmed, prompt.projectId);
        setKey("");
      } catch (error) {
        setStatus(error instanceof Error ? error.message : "Could not connect.");
      } finally {
        setIsSubmitting(false);
      }
    };

    if (!takesKey) {
      return (
        <View style={styles.card}>
          <View style={styles.copy}>
            <Text numberOfLines={1} style={styles.title}>
              Connect {label}
            </Text>
            <Text style={styles.body}>
              This one doesn&apos;t take a pasted key yet. Blob will walk you
              through it when that path is built.
            </Text>
            <Text style={styles.body}>
              {connectScopeCopy(prompt.scope, prompt.projectName)}
            </Text>
          </View>
        </View>
      );
    }

    return (
      <View style={styles.card}>
        <View style={styles.copy}>
          <Text numberOfLines={1} style={styles.title}>
            Connect {label}
          </Text>
          <Text style={styles.body}>
            Add the key here. Blob stores it on your server, encrypted.
          </Text>
          <Text style={styles.body}>
            {connectScopeCopy(prompt.scope, prompt.projectName)}
          </Text>
          {prompt.keyUrl ? (
            <Pressable
              accessibilityLabel={`Where to get the ${label} key`}
              accessibilityRole="link"
              onPress={() => Linking.openURL(prompt.keyUrl ?? "").catch(() => undefined)}
            >
              <Text style={styles.link}>where to get the key</Text>
            </Pressable>
          ) : null}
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
          label={isSubmitting ? "connecting..." : "connect"}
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
  link: {
    color: colors.textDark,
    fontFamily: typography.family.medium,
    fontSize: typography.sizeSmall,
    letterSpacing: typography.letterSpacing,
    lineHeight: 20,
    textDecorationLine: "underline"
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
