import type { ReactNode } from "react";
import { StatusBar } from "expo-status-bar";
import {
  KeyboardAvoidingView,
  Platform,
  Pressable,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  View
} from "react-native";

import { BlobFace } from "../BlobFace";
import { colors, spacing } from "../../theme/theme";
import type { BlobFaceState } from "../../types/blob";

type BlobScreenLayoutProps = {
  activity: number;
  children: ReactNode;
  contentFills?: boolean;
  faceState: BlobFaceState;
  isSignedIn: boolean;
  onLongPressBlob: () => void;
  onPressBlob: () => void;
};

export function BlobScreenLayout({
  activity,
  children,
  contentFills = false,
  faceState,
  isSignedIn,
  onLongPressBlob,
  onPressBlob
}: BlobScreenLayoutProps) {
  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar style="dark" />
      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : undefined}
        style={styles.screen}
      >
        <Pressable
          accessibilityLabel="Blob"
          accessibilityRole="button"
          disabled={!isSignedIn}
          onLongPress={onLongPressBlob}
          onPress={onPressBlob}
          style={[styles.faceDock, !isSignedIn ? styles.faceDockLocked : null]}
        >
          <BlobFace activity={activity} state={faceState} />
        </Pressable>

        <ScrollView
          contentContainerStyle={styles.content}
          keyboardShouldPersistTaps="handled"
          style={styles.scroll}
        >
          <View style={[styles.contentFrame, contentFills ? styles.contentFrameFill : null]}>
            {children}
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: colors.background
  },
  screen: {
    flex: 1
  },
  faceDock: {
    alignItems: "center",
    backgroundColor: colors.background,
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
