import { router } from "expo-router";
import { useState } from "react";
import {
  KeyboardAvoidingView,
  Platform,
  Pressable,
  SafeAreaView,
  StyleSheet,
  Text,
  TextInput,
  View
} from "react-native";
import { AssistantFace } from "../src/features/assistant/AssistantFace";
import { colors } from "../src/theme/colors";

export default function LoginView() {
  const [email, setEmail] = useState("");
  const [otp, setOtp] = useState("");
  const [step, setStep] = useState<"email" | "otp">("email");

  function handleContinue() {
    if (step === "email") {
      setStep("otp");
      return;
    }

    router.replace("/main");
  }

  const isOtpStep = step === "otp";

  return (
    <SafeAreaView style={styles.safeArea}>
      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : undefined}
        style={styles.screen}
      >
        <View style={styles.faceStage}>
          <AssistantFace
            caption={isOtpStep ? "Check your email" : "Sign in with email"}
            state={isOtpStep ? "waking" : "sleeping"}
          />
        </View>
        <View style={styles.loginPanel}>
          {isOtpStep ? (
            <TextInput
              accessibilityLabel="One-time passcode"
              keyboardType="number-pad"
              onChangeText={setOtp}
              placeholder="One-time code"
              placeholderTextColor={colors.faint}
              style={styles.input}
              value={otp}
            />
          ) : (
            <TextInput
              accessibilityLabel="Email"
              autoCapitalize="none"
              keyboardType="email-address"
              onChangeText={setEmail}
              placeholder="Email"
              placeholderTextColor={colors.faint}
              style={styles.input}
              value={email}
            />
          )}
          <Pressable
            accessibilityRole="button"
            onPress={handleContinue}
            style={({ pressed }) => [styles.button, pressed && styles.pressed]}
          >
            <Text style={styles.buttonLabel}>{isOtpStep ? "Log in" : "Continue"}</Text>
          </Pressable>
          {isOtpStep ? (
            <Pressable
              accessibilityRole="button"
              onPress={() => setStep("email")}
              style={({ pressed }) => [styles.linkButton, pressed && styles.pressed]}
            >
              <Text style={styles.linkLabel}>Use another email</Text>
            </Pressable>
          ) : null}
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    backgroundColor: colors.canvas,
    flex: 1
  },
  screen: {
    flex: 1,
    justifyContent: "space-between",
    paddingBottom: 16
  },
  faceStage: {
    alignItems: "center",
    flex: 1,
    justifyContent: "center",
    paddingHorizontal: 24
  },
  loginPanel: {
    gap: 10,
    paddingHorizontal: 16
  },
  input: {
    backgroundColor: colors.surface,
    borderColor: colors.line,
    borderRadius: 22,
    borderWidth: 1,
    color: colors.ink,
    fontSize: 16,
    minHeight: 52,
    paddingHorizontal: 18
  },
  button: {
    alignItems: "center",
    backgroundColor: colors.ink,
    borderRadius: 22,
    justifyContent: "center",
    minHeight: 52
  },
  buttonLabel: {
    color: colors.surface,
    fontSize: 16,
    fontWeight: "600",
    lineHeight: 20
  },
  linkButton: {
    alignItems: "center",
    justifyContent: "center",
    minHeight: 44
  },
  linkLabel: {
    color: colors.muted,
    fontSize: 15,
    lineHeight: 20
  },
  pressed: {
    opacity: 0.78
  }
});
