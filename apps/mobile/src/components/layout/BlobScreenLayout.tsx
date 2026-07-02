import { useEffect, useState, type ReactNode } from "react";
import { StatusBar } from "expo-status-bar";
import {
  Keyboard,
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
  currentProject?: string | null;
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
  currentProject,
  faceState,
  faceVisuals,
  isSignedIn,
  onLongPressBlob,
  onLogout,
  onPressBlob
}: BlobScreenLayoutProps) {
  const [isKeyboardVisible, setIsKeyboardVisible] = useState(false);
  const compactForKeyboard = isKeyboardVisible;

  useEffect(() => {
    const showSubscription = Keyboard.addListener("keyboardDidShow", () => {
      setIsKeyboardVisible(true);
    });
    const hideSubscription = Keyboard.addListener("keyboardDidHide", () => {
      setIsKeyboardVisible(false);
    });

    return () => {
      showSubscription.remove();
      hideSubscription.remove();
    };
  }, []);

  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar style="dark" />
      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : "height"}
        style={styles.screen}
      >
        {isSignedIn && onLogout ? (
          <Pressable
            accessibilityLabel="Log out"
            accessibilityRole="button"
            onPress={onLogout}
            style={styles.logoutButton}
          >
            <Text style={styles.logoutText}>←</Text>
          </Pressable>
        ) : null}

        <View pointerEvents="none" style={styles.stateBadge}>
          <Text numberOfLines={1} style={styles.stateBadgeText}>
            {currentProject
              ? `${faceState.replace(/_/g, " ")} / ${currentProject}`
              : faceState.replace(/_/g, " ")}
          </Text>
        </View>

        <Pressable
          accessibilityLabel="Blob"
          accessibilityRole="button"
          disabled={!isSignedIn}
          onLongPress={onLongPressBlob}
          onPress={onPressBlob}
          style={[
            styles.faceDock,
            !isSignedIn ? styles.faceDockLocked : null,
            compactForKeyboard ? styles.faceDockKeyboardCompact : null
          ]}
        >
          <BlobFaceSurface activity={activity} state={faceState} visuals={faceVisuals} />
        </Pressable>

        <ScrollView
          contentContainerStyle={[
            styles.content,
            !contentFills ? styles.contentAuth : null,
            compactForKeyboard ? styles.contentKeyboardVisible : null
          ]}
          keyboardDismissMode={Platform.OS === "ios" ? "interactive" : "none"}
          keyboardShouldPersistTaps="handled"
          style={styles.scroll}
        >
          <View
            style={[
              styles.contentFrame,
              contentFills ? styles.contentFrameFill : null,
              compactForKeyboard ? styles.contentFrameKeyboardVisible : null
            ]}
          >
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
  faceDockKeyboardCompact: {
    minHeight: 128,
    paddingBottom: spacing.md,
    paddingTop: spacing.lg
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
  contentAuth: {
    justifyContent: "flex-start"
  },
  contentKeyboardVisible: {
    paddingBottom: spacing.xxxl * 2,
    paddingTop: spacing.md,
    justifyContent: "flex-start"
  },
  contentFrame: {
    maxWidth: 420,
    width: "100%"
  },
  contentFrameFill: {
    flexGrow: 1,
    justifyContent: "center"
  },
  contentFrameKeyboardVisible: {
    justifyContent: "flex-start"
  },
  logoutButton: {
    alignItems: "center",
    backgroundColor: "transparent",
    borderRadius: radius.secondary,
    height: 44,
    justifyContent: "center",
    left: spacing.lg,
    position: "absolute",
    top: spacing.xxxl + spacing.lg,
    width: 52,
    zIndex: 4
  },
  logoutText: {
    color: colors.textDark,
    fontSize: 36,
    lineHeight: 38
  },
  stateBadge: {
    alignItems: "center",
    backgroundColor: "transparent",
    borderRadius: radius.secondary,
    minHeight: 34,
    justifyContent: "center",
    maxWidth: 220,
    paddingHorizontal: spacing.lg,
    position: "absolute",
    right: spacing.lg,
    top: spacing.xxxl + spacing.lg,
    zIndex: 4
  },
  stateBadgeText: {
    color: colors.textDark,
    fontFamily: typography.family.semiBold,
    fontSize: typography.sizeMicro,
    letterSpacing: typography.letterSpacing,
    textTransform: "lowercase"
  }
});
