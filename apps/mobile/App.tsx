import { AssistantSurface } from "./src/components/assistant/AssistantSurface";
import { LoginPanel } from "./src/components/auth/LoginPanel";
import { BlobScreenLayout } from "./src/components/layout/BlobScreenLayout";
import { useBlobSession } from "./src/features/assistant/useBlobSession";
import { useEmailCodeLogin } from "./src/features/auth/useEmailCodeLogin";
import { useAuthSession } from "./src/features/auth/useAuthSession";

export default function App() {
  const { isAuthenticated, session } = useAuthSession();
  const isSignedIn = isAuthenticated;
  const sessionEmail = session?.user.email ?? null;
  const auth = useEmailCodeLogin(sessionEmail);
  const blob = useBlobSession({
    isSignedIn,
    sessionEmail
  });

  return (
    <BlobScreenLayout
      activity={blob.activity}
      contentFills={isSignedIn}
      faceState={blob.faceState}
      isSignedIn={isSignedIn}
      onLongPressBlob={blob.sleepBlob}
      onPressBlob={blob.wakeBlob}
    >
      {!isSignedIn ? (
        <LoginPanel
          authStep={auth.authStep}
          codeDigits={auth.codeDigits}
          cooldownSeconds={auth.codeCooldown}
          email={auth.email}
          error={auth.authError}
          hasSupabaseConfig={auth.hasSupabaseConfig}
          isSubmitting={auth.isSubmitting}
          onBack={auth.onBack}
          onChangeCodeDigits={auth.onChangeCodeDigits}
          onChangeEmail={auth.onChangeEmail}
          onResend={auth.onResend}
          onSubmit={auth.onSubmit}
        />
      ) : (
        <AssistantSurface
          components={blob.components}
          onAction={blob.handleComponentAction}
        />
      )}
    </BlobScreenLayout>
  );
}
