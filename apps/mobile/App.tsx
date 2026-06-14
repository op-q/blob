import { StatusBar } from "expo-status-bar";
import { useEffect, useState } from "react";
import {
  KeyboardAvoidingView,
  Platform,
  Pressable,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  View,
} from "react-native";

import { AssistantSurface } from "./src/components/assistant/AssistantSurface";
import { BlobFace } from "./src/components/BlobFace";
import { LoginPanel } from "./src/components/auth/LoginPanel";
import {
  createEmptyCodeDigits,
  normalizeEmail,
  sendEmailCode,
  validateCode,
  validateEmail,
  verifyEmailCode
} from "./src/features/auth/auth.service";
import { useAuthSession } from "./src/features/auth/useAuthSession";
import { useBlobVoice } from "./src/features/voice/useBlobVoice";
import { hasSupabaseConfig } from "./src/lib/supabase";
import { colors, spacing } from "./src/theme/theme";
import type { AssistantComponent, BlobFaceState } from "./src/types/blob";

type AuthStep = "email" | "code";

export default function App() {
  const { isAuthenticated, session } = useAuthSession();
  const [email, setEmail] = useState("");
  const [authStep, setAuthStep] = useState<AuthStep>("email");
  const [codeDigits, setCodeDigits] = useState(createEmptyCodeDigits);
  const [codeCooldown, setCodeCooldown] = useState(0);
  const [authError, setAuthError] = useState<string | null>(null);
  const [faceState, setFaceState] = useState<BlobFaceState>("sleeping");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [components, setComponents] = useState<AssistantComponent[]>([]);
  const isSignedIn = isAuthenticated;
  const voice = useBlobVoice({
    enabled: isSignedIn,
    onListening: () => setFaceState("listening"),
    onProcessing: () => setFaceState("thinking"),
    onSleeping: () => setFaceState("sleeping"),
    onSpeaking: () => setFaceState("speaking")
  });

  useEffect(() => {
    const sessionEmail = session?.user.email;

    if (!sessionEmail) {
      setComponents([]);
      setFaceState("sleeping");
      return;
    }

    setEmail(sessionEmail);
    setAuthError(null);
    setAuthStep("email");
    setCodeDigits(createEmptyCodeDigits());
    setCodeCooldown(0);
    setFaceState("sleeping");
    setComponents([]);
  }, [session?.user.email]);

  useEffect(() => {
    if (codeCooldown <= 0) {
      return;
    }

    const timer = setInterval(() => {
      setCodeCooldown((current) => Math.max(0, current - 1));
    }, 1000);

    return () => clearInterval(timer);
  }, [codeCooldown]);

  const wakeBlob = async () => {
    if (!isSignedIn) {
      return;
    }
    if (voice.isAwake) {
      return;
    }
    setComponents([]);
    setFaceState("waking");
    await voice.startListening();
  };

  const sleepBlob = async () => {
    if (!isSignedIn) {
      return;
    }
    setComponents([]);
    await voice.sleep();
  };

  const startEmailCode = async () => {
    const nextEmail = email.trim();
    const emailError = validateEmail(nextEmail);

    if (emailError) {
      setAuthError(emailError);
      return;
    }

    if (!hasSupabaseConfig) {
      setAuthError("Set EXPO_PUBLIC_SUPABASE_URL and EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY.");
      return;
    }

    setAuthError(null);
    setIsSubmitting(true);

    try {
      const { cooldownSeconds } = await sendEmailCode(nextEmail);
      setEmail(normalizeEmail(nextEmail));
      setCodeDigits(createEmptyCodeDigits());
      setCodeCooldown(cooldownSeconds);
      setAuthStep("code");
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : "Could not send a code right now.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const verifyCode = async () => {
    const nextEmail = email.trim();
    const code = codeDigits.join("");
    const emailError = validateEmail(nextEmail);
    const codeError = validateCode(code);

    if (emailError || codeError) {
      setAuthError(emailError ?? codeError);
      return;
    }

    if (!hasSupabaseConfig) {
      setAuthError("Set EXPO_PUBLIC_SUPABASE_URL and EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY.");
      return;
    }

    setAuthError(null);
    setIsSubmitting(true);

    try {
      await verifyEmailCode(nextEmail, code);
    } catch (error) {
      setCodeDigits(createEmptyCodeDigits());
      setAuthError(error instanceof Error ? error.message : "Could not verify that code right now.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const resendCode = async () => {
    if (codeCooldown > 0 || isSubmitting) {
      return;
    }

    await startEmailCode();
  };

  const handleComponentAction = (component: AssistantComponent) => {
    setFaceState("happy");
    setComponents([
      {
        id: `${Date.now()}`,
        kind: "text",
        title: "Blob",
        body: `Handled ${component.kind}. Once the server API is connected, this action will round-trip through Blob policy.`
      }
    ]);
    setTimeout(() => setFaceState("idle"), 900);
  };

  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar style="light" />
      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : undefined}
        style={styles.screen}
      >
        <Pressable
          accessibilityLabel="Blob"
          accessibilityRole="button"
          disabled={!isSignedIn}
          onLongPress={sleepBlob}
          onPress={wakeBlob}
          style={[styles.faceDock, !isSignedIn ? styles.faceDockLocked : null]}
        >
          <BlobFace activity={voice.activity} state={faceState} />
        </Pressable>

        <ScrollView
          contentContainerStyle={styles.content}
          keyboardShouldPersistTaps="handled"
          style={styles.scroll}
        >
          <View style={[styles.contentFrame, isSignedIn ? styles.contentFrameFill : null]}>
            {!isSignedIn ? (
              <LoginPanel
                authStep={authStep}
                codeDigits={codeDigits}
                cooldownSeconds={codeCooldown}
                email={email}
                error={authError}
                hasSupabaseConfig={hasSupabaseConfig}
                isSubmitting={isSubmitting}
                onBack={() => {
                  setAuthError(null);
                  setAuthStep("email");
                }}
                onChangeCodeDigits={setCodeDigits}
                onChangeEmail={setEmail}
                onResend={resendCode}
                onSubmit={authStep === "email" ? startEmailCode : verifyCode}
              />
            ) : (
              <AssistantSurface components={components} onAction={handleComponentAction} />
            )}
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: colors.backgroundPrimary
  },
  screen: {
    flex: 1
  },
  faceDock: {
    alignItems: "center",
    backgroundColor: colors.backgroundPrimary,
    minHeight: 300,
    paddingBottom: spacing.xxl,
    paddingTop: spacing.xxxl,
    zIndex: 2
  },
  faceDockLocked: {
    opacity: 0.76
  },
  scroll: {
    flex: 1
  },
  content: {
    alignItems: "center",
    flexGrow: 1,
    justifyContent: "center",
    padding: spacing.xxl,
    paddingBottom: spacing.xxxl
  },
  contentFrame: {
    maxWidth: 420,
    width: "100%"
  },
  contentFrameFill: {
    flexGrow: 1,
    justifyContent: "center"
  }
});
