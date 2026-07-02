import { Image, StyleSheet, Text, View } from "react-native";
import type { ImageSourcePropType } from "react-native";

import { colors, spacing, typography } from "../../theme/theme";
import { CodeInput } from "./CodeInput";
import { Button } from "../ui/Button";
import { Input } from "../ui/Input";

type LoginPanelProps = {
  artworkSource?: ImageSourcePropType;
  authStep: "email" | "code";
  codeDigits: string[];
  cooldownSeconds: number;
  error: string | null;
  email: string;
  hasSupabaseConfig: boolean;
  isSubmitting: boolean;
  onBack: () => void;
  onChangeCodeDigits: (digits: string[]) => void;
  onChangeEmail: (value: string) => void;
  onResend: () => void;
  onSubmit: () => void;
};

export function LoginPanel({
  artworkSource,
  authStep,
  codeDigits,
  cooldownSeconds,
  error,
  email,
  hasSupabaseConfig,
  isSubmitting,
  onBack,
  onChangeCodeDigits,
  onChangeEmail,
  onResend,
  onSubmit
}: LoginPanelProps) {
  const submitLabel = authStep === "email" ? "continue" : "verify";
  const resendLabel = cooldownSeconds > 0 ? `resend ${cooldownSeconds}` : "resend";
  const status = error ?? (!hasSupabaseConfig ? "missing Supabase env" : null);

  return (
    <View style={styles.panel}>
      {artworkSource ? (
        <Image
          accessibilityIgnoresInvertColors
          resizeMode="contain"
          source={artworkSource}
          style={styles.artwork}
        />
      ) : null}

      <View style={styles.heading}>
        <Text style={styles.title}>{authStep === "email" ? "enter email" : "check email"}</Text>
      </View>

      {authStep === "email" ? (
        <Input
          autoCapitalize="none"
          autoComplete="email"
          editable={!isSubmitting}
          inputMode="email"
          onChangeText={onChangeEmail}
          onSubmitEditing={onSubmit}
          placeholder="email"
          returnKeyType="next"
          value={email}
        />
      ) : (
        <View style={styles.codeBlock}>
          <View style={styles.emailContext}>
            <Text style={styles.emailContextLabel}>code sent to</Text>
            <Text numberOfLines={1} style={styles.emailContextValue}>
              {maskEmail(email)}
            </Text>
          </View>
          <CodeInput
            digits={codeDigits}
            disabled={isSubmitting}
            onChangeDigits={onChangeCodeDigits}
            onSubmit={onSubmit}
          />
        </View>
      )}

      <Button
        accessibilityLabel={submitLabel}
        disabled={isSubmitting}
        fullWidth
        label={isSubmitting ? "wait" : submitLabel}
        onPress={onSubmit}
        tone="green"
      />

      {status ? (
        <View style={styles.statusSlot}>
          <Text accessibilityLiveRegion="polite" style={styles.inlineStatus}>
            {status}
          </Text>
        </View>
      ) : null}

      {authStep === "code" ? (
        <View style={styles.helpRow}>
          <Button
            accessibilityLabel="Back"
            disabled={isSubmitting}
            label="back"
            onPress={onBack}
            tone="grey"
          />
          <Button
            accessibilityLabel="Resend code"
            disabled={isSubmitting || cooldownSeconds > 0}
            label={resendLabel}
            onPress={onResend}
            tone="grey"
          />
        </View>
      ) : null}
    </View>
  );
}

function maskEmail(value: string) {
  const [local = "", domain = ""] = value.trim().toLowerCase().split("@");

  if (!local || !domain) return value;

  const visibleLocal = local.length <= 2 ? local.slice(0, 1) : local.slice(0, 2);
  const hiddenLocal = "*".repeat(Math.max(2, local.length - visibleLocal.length));
  const [domainName = "", ...tail] = domain.split(".");
  const hiddenDomain =
    domainName.length > 1
      ? `${domainName.slice(0, 1)}${"*".repeat(Math.min(5, domainName.length - 1))}`
      : domainName;

  return `${visibleLocal}${hiddenLocal}@${hiddenDomain}${tail.length ? `.${tail.join(".")}` : ""}`;
}

const styles = StyleSheet.create({
  artwork: {
    alignSelf: "center",
    height: 180,
    marginBottom: spacing.sm,
    width: "100%"
  },
  codeBlock: {
    gap: spacing.lg
  },
  emailContext: {
    gap: 3,
    paddingHorizontal: spacing.xl
  },
  emailContextLabel: {
    color: colors.muted,
    fontFamily: typography.family.medium,
    fontSize: typography.sizeMicro,
    letterSpacing: typography.letterSpacing,
    textTransform: "uppercase"
  },
  emailContextValue: {
    color: colors.textDark,
    fontFamily: typography.family.medium,
    fontSize: typography.sizeSmall
  },
  helpRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: spacing.sm,
    justifyContent: "space-between"
  },
  heading: {
    marginBottom: spacing.lg
  },
  inlineStatus: {
    color: colors.danger,
    fontFamily: typography.family.regular,
    fontSize: 13,
    lineHeight: 18,
    paddingHorizontal: spacing.xl,
    textAlign: "center"
  },
  panel: {
    gap: spacing.lg,
    marginTop: 10
  },
  statusSlot: {
    minHeight: 18
  },
  title: {
    color: colors.textDark,
    fontFamily: typography.family.bold,
    fontSize: 26,
    lineHeight: 32
  }
});
