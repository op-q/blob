import type { ReactNode } from "react";
import { StatusBar } from "expo-status-bar";
import {
  KeyboardAvoidingView,
  Platform,
  Pressable,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  View
} from "react-native";

import { BlobFaceSurface } from "../BlobFaceSurface";
import { colors, radius, spacing, typography } from "../../theme/theme";
import type { BlobFaceState, BlobFaceVisuals } from "../../types/blob";

type BlobScreenLayoutProps = {
  activity: number;
  children: ReactNode;
  contentFills?: boolean;
  faceState: BlobFaceState;
  faceVisuals?: BlobFaceVisuals;
  isSignedIn: boolean;
  onLongPressBlob: () => void;
  onLogout?: () => void;
  onPressBlob: () => void;
};

export function BlobScreenLayout({
  activity,
  children,
  contentFills = false,
  faceState,
  faceVisuals,
  isSignedIn,
  onLongPressBlob,
  onLogout,
  onPressBlob
}: BlobScreenLayoutProps) {
  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar style="dark" />
      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : undefined}
        style={styles.screen}
      >
        {isSignedIn && onLogout ? (
          <Pressable
            accessibilityLabel="Log out"
            accessibilityRole="button"
            onPress={onLogout}
            style={styles.logoutButton}
          >
            <Text style={styles.logoutText}>out</Text>
          </Pressable>
        ) : null}

        <Pressable
          accessibilityLabel="Blob"
          accessibilityRole="button"
          disabled={!isSignedIn}
          onLongPress={onLongPressBlob}
          onPress={onPressBlob}
          style={[styles.faceDock, !isSignedIn ? styles.faceDockLocked : null]}
        >
          <BlobFaceSurface activity={activity} state={faceState} visuals={faceVisuals} />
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
  },
  logoutButton: {
    alignItems: "center",
    backgroundColor: colors.card,
    borderRadius: radius.secondary,
    height: 38,
    justifyContent: "center",
    left: spacing.lg,
    position: "absolute",
    top: spacing.lg,
    width: 46,
    zIndex: 4
  },
  logoutText: {
    color: colors.textLight,
    fontFamily: typography.family.bold,
    fontSize: 13
  }
});
