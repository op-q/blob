import { useCallback } from "react";
import { useFonts } from "expo-font";
import { StyleSheet, View } from "react-native";

import { BlobTextComposer } from "./src/components/assistant/BlobTextComposer";
import { BlobTurnPanel } from "./src/components/assistant/BlobTurnPanel";
import { ConnectPrompt } from "./src/components/assistant/ConnectPrompt";
import { LoginPanel } from "./src/components/auth/LoginPanel";
import { BlobScreenLayout } from "./src/components/layout/BlobScreenLayout";
import { useBlobSession } from "./src/features/assistant/useBlobSession";
import { signOut } from "./src/features/auth/auth.service";
import { useEmailCodeLogin } from "./src/features/auth/useEmailCodeLogin";
import { useAuthSession } from "./src/features/auth/useAuthSession";
import { colors } from "./src/theme/theme";

const appArtwork = require("./assets/images/app-artwork.png");

export default function App() {
  const [fontsLoaded, fontLoadError] = useFonts({
    "SpaceGrotesk-Bold": require("./assets/fonts/space-grotesk/SpaceGrotesk-Bold.ttf"),
    "SpaceGrotesk-Light": require("./assets/fonts/space-grotesk/SpaceGrotesk-Light.ttf"),
    "SpaceGrotesk-Medium": require("./assets/fonts/space-grotesk/SpaceGrotesk-Medium.ttf"),
    "SpaceGrotesk-Regular": require("./assets/fonts/space-grotesk/SpaceGrotesk-Regular.ttf"),
    "SpaceGrotesk-SemiBold": require("./assets/fonts/space-grotesk/SpaceGrotesk-SemiBold.ttf")
  });
  const { isAuthenticated, session } = useAuthSession();
  const isSignedIn = isAuthenticated;
  const sessionEmail = session?.user.email ?? null;
  const auth = useEmailCodeLogin(sessionEmail);
  const blob = useBlobSession({
    accessToken: session?.access_token ?? null,
    isSignedIn,
    sessionEmail
  });
  const sleepBlob = blob.sleepBlob;
  const handleLogout = useCallback(async () => {
    await sleepBlob();
    await signOut();
  }, [sleepBlob]);

  if (!fontsLoaded && !fontLoadError) {
    return <View style={styles.loadingShell} />;
  }

  return (
    <BlobScreenLayout
      activity={blob.activity}
      contentFills={isSignedIn}
      currentProject={blob.currentProject}
      faceState={blob.faceState}
      faceVisuals={blob.faceVisuals}
      isSignedIn={isSignedIn}
      onLongPressBlob={blob.sleepBlob}
      onLogout={handleLogout}
      onPressBlob={blob.pressBlob}
    >
      {!isSignedIn ? (
        <LoginPanel
          authStep={auth.authStep}
          codeDigits={auth.codeDigits}
          cooldownSeconds={auth.codeCooldown}
          email={auth.email}
          error={auth.authError}
          hasSupabaseConfig={auth.hasSupabaseConfig}
          artworkSource={appArtwork}
          isSubmitting={auth.isSubmitting}
          onBack={auth.onBack}
          onChangeCodeDigits={auth.onChangeCodeDigits}
          onChangeEmail={auth.onChangeEmail}
          onResend={auth.onResend}
          onSubmit={auth.onSubmit}
        />
      ) : (
        <View style={styles.signedInTools}>
          <BlobTurnPanel turn={blob.lastTurn} />
          {blob.prompt?.kind !== "subscription" ? (
            <BlobTextComposer onSend={blob.sendTextMessage} />
          ) : null}
          <ConnectPrompt
            onAdmitMcp={blob.triggerMcpAdmit}
            onConnect={blob.triggerConnect}
            prompt={blob.prompt}
          />
        </View>
      )}
    </BlobScreenLayout>
  );
}

const styles = StyleSheet.create({
  loadingShell: {
    backgroundColor: colors.background,
    flex: 1
  },
  signedInTools: {
    flex: 1,
    gap: 12,
    justifyContent: "flex-end",
    width: "100%"
  }
});
