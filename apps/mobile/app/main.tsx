import type { AssistantComponent, FaceState } from "@nova/contracts";
import { useEffect, useState } from "react";
import {
  KeyboardAvoidingView,
  LayoutAnimation,
  Platform,
  SafeAreaView,
  StyleSheet,
  UIManager,
  View
} from "react-native";
import { AssistantFace } from "../src/features/assistant/AssistantFace";
import { ComposerBar } from "../src/features/composer/ComposerBar";
import { DynamicComponentHost } from "../src/features/components/DynamicComponentHost";
import { respondToCommand } from "../src/lib/mockAssistant";
import { colors } from "../src/theme/colors";

if (Platform.OS === "android") {
  UIManager.setLayoutAnimationEnabledExperimental?.(true);
}

export default function MainView() {
  const [caption, setCaption] = useState("Tap to talk");
  const [component, setComponent] = useState<AssistantComponent | null>(null);
  const [faceState, setFaceState] = useState<FaceState>("idle");
  const [text, setText] = useState("");

  useEffect(() => {
    LayoutAnimation.configureNext(LayoutAnimation.Presets.easeInEaseOut);
  }, [component]);

  function handleFacePress() {
    if (faceState === "listening" || faceState === "speaking") {
      setFaceState("idle");
      setCaption("Stopped");
      return;
    }

    setFaceState("listening");
    setCaption("Listening");
  }

  function handleSubmit() {
    const response = respondToCommand(text);

    setFaceState(response.faceState);
    setCaption(response.caption ?? response.speech ?? "Done");
    setComponent(response.component ?? null);
    setText("");
  }

  function handleCloseComponent() {
    setComponent(null);
    setFaceState("idle");
    setCaption("Tap to talk");
  }

  function handleApproval(confirmed: boolean) {
    setComponent(null);
    setFaceState(confirmed ? "done" : "idle");
    setCaption(confirmed ? "Confirmed" : "Canceled");
  }

  const isCompact = Boolean(component);

  return (
    <SafeAreaView style={styles.safeArea}>
      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : undefined}
        style={styles.screen}
      >
        <View style={[styles.faceStage, isCompact && styles.compactFaceStage]}>
          <AssistantFace
            caption={caption}
            compact={isCompact}
            onPress={handleFacePress}
            state={faceState}
          />
        </View>

        {component ? (
          <DynamicComponentHost
            component={component}
            onClose={handleCloseComponent}
            onConfirmApproval={handleApproval}
          />
        ) : (
          <View style={styles.emptyComponentSpace} />
        )}

        <ComposerBar
          onChangeText={setText}
          onPressMic={handleFacePress}
          onSubmit={handleSubmit}
          value={text}
        />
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
    paddingBottom: 12
  },
  faceStage: {
    alignItems: "center",
    flex: 1,
    justifyContent: "center",
    paddingHorizontal: 24
  },
  compactFaceStage: {
    flex: 0,
    height: 230,
    justifyContent: "flex-end",
    paddingBottom: 4,
    paddingTop: 12
  },
  emptyComponentSpace: {
    height: 0
  }
});
