"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import type { Session } from "@supabase/supabase-js";
import { AnimatePresence, motion } from "framer-motion";

import { AuthPanel } from "./auth-panel";
import { BlobFace } from "./blob-face";
import { ConnectPanel } from "./connect-panel";
import { DeleteAccountControl } from "./delete-account-control";
import { DownloadPanel } from "./download-panel";
import { LogoMark } from "./logo-mark";
import { ProfileCard } from "./profile-card";
import { PricingCard } from "./pricing-card";
import { PublicReference } from "./public-reference";
import {
  createEmptyCodeDigits,
  deleteAccountWithCode,
  getCurrentSession,
  getSupabaseClient,
  hasSupabaseConfig,
  normalizeEmail,
  sendEmailCode,
  signOut,
  validateCode,
  validateEmail,
  verifyEmailCode
} from "../lib/auth";

type AuthStep = "email" | "code";
type AccountUtilityPanel = "download" | "policies";
type DeleteAccountStep = "idle" | "code";
type ConnectorConnection = {
  id: string;
};

const MESSAGE_TIMEOUT_MS = 5000;
const billingPortalUrl = process.env.NEXT_PUBLIC_STRIPE_BILLING_PORTAL_URL?.trim() ?? "";
const initialConnectorConnections: ConnectorConnection[] = [];

function readConnectParam(): string | null {
  if (typeof window === "undefined") return null;
  return new URLSearchParams(window.location.search).get("connect");
}

export function BlobWebApp() {
  const [connectTarget, setConnectTarget] = useState<string | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);
  const [authStep, setAuthStep] = useState<AuthStep>("email");
  const [openUtilityPanel, setOpenUtilityPanel] = useState<AccountUtilityPanel | null>(null);
  const [codeDigits, setCodeDigits] = useState(createEmptyCodeDigits);
  const [codeCooldown, setCodeCooldown] = useState(0);
  const [deleteAccountCode, setDeleteAccountCode] = useState("");
  const [deleteAccountCooldown, setDeleteAccountCooldown] = useState(0);
  const [deleteAccountError, setDeleteAccountError] = useState<string | null>(null);
  const [deleteAccountNotice, setDeleteAccountNotice] = useState<string | null>(null);
  const [deleteAccountStep, setDeleteAccountStep] = useState<DeleteAccountStep>("idle");
  const [email, setEmail] = useState("");
  const [loginPrompt, setLoginPrompt] = useState<string | null>(null);
  const [connectorConnections, setConnectorConnections] = useState<ConnectorConnection[]>(
    initialConnectorConnections
  );
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isDeletingAccount, setIsDeletingAccount] = useState(false);
  const [isAuthReady, setIsAuthReady] = useState(!hasSupabaseConfig);
  const [session, setSession] = useState<Session | null>(null);

  const code = useMemo(() => codeDigits.join(""), [codeDigits]);
  const isSignedIn = Boolean(session);
  const connectedConnectorCount = connectorConnections.length;
  const sessionEmail = session?.user.email ?? null;
  const userId = session?.user.id ?? null;
  const accessToken = session?.access_token ?? null;

  useEffect(() => {
    let mounted = true;

    getCurrentSession()
      .then((currentSession) => {
        if (mounted) {
          setSession(currentSession);
          setIsAuthReady(true);
        }
      })
      .catch((error) => {
        if (mounted) {
          setAuthError(error instanceof Error ? error.message : "Could not read session.");
          setIsAuthReady(true);
        }
      });

    const client = getSupabaseClient();
    const listener = client?.auth.onAuthStateChange((_event, nextSession) => {
      if (!mounted) {
        return;
      }

      setSession(nextSession);
      setIsAuthReady(true);
    });

    return () => {
      mounted = false;
      listener?.data.subscription.unsubscribe();
    };
  }, []);

  useEffect(() => {
    setConnectTarget(readConnectParam());
  }, []);

  useEffect(() => {
    if (codeCooldown <= 0) {
      return;
    }

    const timer = window.setInterval(() => {
      setCodeCooldown((current) => Math.max(0, current - 1));
    }, 1000);

    return () => window.clearInterval(timer);
  }, [codeCooldown]);

  useEffect(() => {
    if (deleteAccountCooldown <= 0) {
      return;
    }

    const timer = window.setInterval(() => {
      setDeleteAccountCooldown((current) => Math.max(0, current - 1));
    }, 1000);

    return () => window.clearInterval(timer);
  }, [deleteAccountCooldown]);

  useEffect(() => {
    if (!authError) {
      return;
    }

    const timer = window.setTimeout(() => setAuthError(null), MESSAGE_TIMEOUT_MS);

    return () => window.clearTimeout(timer);
  }, [authError]);

  useEffect(() => {
    if (!loginPrompt) {
      return;
    }

    const timer = window.setTimeout(() => setLoginPrompt(null), MESSAGE_TIMEOUT_MS);

    return () => window.clearTimeout(timer);
  }, [loginPrompt]);

  useEffect(() => {
    if (!deleteAccountError && !deleteAccountNotice) {
      return;
    }

    const timer = window.setTimeout(() => {
      setDeleteAccountError(null);
      setDeleteAccountNotice(null);
    }, MESSAGE_TIMEOUT_MS);

    return () => window.clearTimeout(timer);
  }, [deleteAccountError, deleteAccountNotice]);

  const startEmailCode = useCallback(async () => {
    const nextEmail = email.trim();
    const emailError = validateEmail(nextEmail);

    if (emailError) {
      setAuthError(emailError);
      return;
    }

    if (!hasSupabaseConfig) {
      setAuthError("Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY.");
      return;
    }

    setAuthError(null);
    setLoginPrompt(null);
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
  }, [email]);

  const verifyCode = useCallback(async () => {
    const nextEmail = email.trim();
    const emailError = validateEmail(nextEmail);
    const codeError = validateCode(code);

    if (emailError || codeError) {
      setAuthError(emailError ?? codeError);
      return;
    }

    if (!hasSupabaseConfig) {
      setAuthError("Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY.");
      return;
    }

    setAuthError(null);
    setLoginPrompt(null);
    setIsSubmitting(true);

    try {
      const nextSession = await verifyEmailCode(nextEmail, code);
      setSession(nextSession);
      setAuthStep("email");
      setCodeDigits(createEmptyCodeDigits());
      setCodeCooldown(0);
    } catch (error) {
      setCodeDigits(createEmptyCodeDigits());
      setAuthError(error instanceof Error ? error.message : "Could not verify that code right now.");
    } finally {
      setIsSubmitting(false);
    }
  }, [code, email]);

  const resendCode = useCallback(() => {
    if (codeCooldown > 0 || isSubmitting) {
      return;
    }

    void startEmailCode();
  }, [codeCooldown, isSubmitting, startEmailCode]);

  const promptLoginForBilling = useCallback(() => {
    setAuthError(null);
    setAuthStep("email");
    setLoginPrompt("log in to activate Blob");
  }, []);

  const disconnectAllConnectors = useCallback(() => {
    setConnectorConnections([]);
  }, []);

  const handleUtilityPanelOpenChange = useCallback(
    (panel: AccountUtilityPanel, isOpen: boolean) => {
      setOpenUtilityPanel((current) => {
        if (isOpen) {
          return panel;
        }

        return current === panel ? null : current;
      });
    },
    []
  );

  const cancelDeleteAccount = useCallback(() => {
    setDeleteAccountStep("idle");
    setDeleteAccountCode("");
    setDeleteAccountError(null);
    setDeleteAccountNotice(null);
  }, []);

  const requestDeleteAccountCode = useCallback(async () => {
    if (!sessionEmail || isDeletingAccount) {
      return;
    }

    if (!hasSupabaseConfig) {
      setDeleteAccountError("Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY.");
      return;
    }

    setDeleteAccountError(null);
    setDeleteAccountNotice(null);
    setIsDeletingAccount(true);

    try {
      const { cooldownSeconds } = await sendEmailCode(sessionEmail, { createUser: false });
      setDeleteAccountCode("");
      setDeleteAccountCooldown(cooldownSeconds);
      setDeleteAccountStep("code");
      setDeleteAccountNotice("code sent");
    } catch (error) {
      setDeleteAccountError(
        error instanceof Error ? error.message : "Could not send a delete code right now."
      );
    } finally {
      setIsDeletingAccount(false);
    }
  }, [isDeletingAccount, sessionEmail]);

  const resendDeleteAccountCode = useCallback(() => {
    if (deleteAccountCooldown > 0 || isDeletingAccount) {
      return;
    }

    void requestDeleteAccountCode();
  }, [deleteAccountCooldown, isDeletingAccount, requestDeleteAccountCode]);

  const submitDeleteAccount = useCallback(async () => {
    const codeError = validateCode(deleteAccountCode);

    if (codeError) {
      setDeleteAccountError(codeError);
      return;
    }

    if (!sessionEmail || !accessToken) {
      setDeleteAccountError("Sign in again before deleting this account.");
      return;
    }

    setDeleteAccountError(null);
    setDeleteAccountNotice(null);
    setIsDeletingAccount(true);

    try {
      await deleteAccountWithCode(sessionEmail, deleteAccountCode, accessToken);

      if (userId) {
        try {
          window.localStorage.removeItem(`blob:web:profile-image:${userId}`);
        } catch {
          // Local profile image cleanup is best-effort.
        }
      }

      try {
        await signOut();
      } catch {
        // The Supabase Auth user may already be gone, so local UI reset still wins.
      }

      setSession(null);
      setConnectorConnections([]);
      setDeleteAccountStep("idle");
      setDeleteAccountCode("");
      setDeleteAccountCooldown(0);
      setDeleteAccountError(null);
      setDeleteAccountNotice(null);
      setEmail("");
      setAuthStep("email");
      setLoginPrompt("account deleted");
    } catch (error) {
      setDeleteAccountError(
        error instanceof Error ? error.message : "Could not delete this account right now."
      );
    } finally {
      setIsDeletingAccount(false);
    }
  }, [accessToken, deleteAccountCode, sessionEmail, userId]);

  const clearConnectTarget = useCallback(() => {
    setConnectTarget(null);
    const url = new URL(window.location.href);
    url.searchParams.delete("connect");
    window.history.replaceState(null, "", url.toString());
  }, []);

  const handleSignOut = useCallback(async () => {
    setAuthError(null);
    setLoginPrompt(null);
    cancelDeleteAccount();

    try {
      await signOut();
      setSession(null);
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : "Could not sign out.");
    }
  }, [cancelDeleteAccount]);

  return (
    <main className="web-shell">
      <LogoMark />

      <section className="face-section" aria-label="Blob">
        <BlobFace />
      </section>

      <section className="content-section" aria-busy={!isAuthReady} aria-label="Account">
        <div className="stack">
          {isAuthReady ? (
            <>
              <AnimatePresence initial={false} mode="wait">
                {connectTarget && isSignedIn ? (
                  <motion.div
                    animate={{ opacity: 1, y: 0 }}
                    className="account-state"
                    exit={{ opacity: 0, y: -8 }}
                    initial={{ opacity: 0, y: 10 }}
                    key={`connect-${connectTarget}`}
                    transition={{ duration: 0.24, ease: "easeOut" }}
                  >
                    <ConnectPanel
                      accessToken={accessToken}
                      connector={connectTarget}
                      onDone={clearConnectTarget}
                    />
                  </motion.div>
                ) : isSignedIn && userId ? (
                  <motion.div
                    animate={{ opacity: 1, y: 0 }}
                    className="account-state"
                    exit={{ opacity: 0, y: -8 }}
                    initial={{ opacity: 0, y: 10 }}
                    key="account"
                    transition={{ duration: 0.24, ease: "easeOut" }}
                  >
                    <ProfileCard
                      connectorCount={connectedConnectorCount}
                      email={sessionEmail}
                      error={authError}
                      onDisconnectAllConnectors={disconnectAllConnectors}
                      onSignOut={handleSignOut}
                      userId={userId}
                      footerAction={
                        <DeleteAccountControl
                          code={deleteAccountCode}
                          cooldownSeconds={deleteAccountCooldown}
                          email={sessionEmail}
                          error={deleteAccountError}
                          isCodeSent={deleteAccountStep === "code"}
                          isSubmitting={isDeletingAccount}
                          notice={deleteAccountNotice}
                          onCancel={cancelDeleteAccount}
                          onChangeCode={(value) => setDeleteAccountCode(value.slice(0, 6))}
                          onRequestCode={requestDeleteAccountCode}
                          onResend={resendDeleteAccountCode}
                          onSubmit={submitDeleteAccount}
                        />
                      }
                    />
                  </motion.div>
                ) : (
                  <motion.div
                    animate={{ opacity: 1, y: 0 }}
                    className="account-state"
                    exit={{ opacity: 0, y: -8 }}
                    initial={{ opacity: 0, y: 10 }}
                    key="auth"
                    transition={{ duration: 0.24, ease: "easeOut" }}
                  >
                    <AuthPanel
                      authStep={authStep}
                      code={code}
                      cooldownSeconds={codeCooldown}
                      email={email}
                      error={authError}
                      hasSupabaseConfig={hasSupabaseConfig}
                      isSubmitting={isSubmitting}
                      prompt={connectTarget ? "sign in to connect" : loginPrompt}
                      onBack={() => {
                        setAuthError(null);
                        setLoginPrompt(null);
                        setAuthStep("email");
                      }}
                      onChangeCode={(value) => setCodeDigits(value.slice(0, 6).split(""))}
                      onChangeEmail={(value) => {
                        setLoginPrompt(null);
                        setEmail(value);
                      }}
                      onResend={resendCode}
                      onSubmit={authStep === "email" ? startEmailCode : verifyCode}
                    />
                  </motion.div>
                )}
              </AnimatePresence>

              <PricingCard
                billingPortalUrl={billingPortalUrl}
                isSignedIn={isSignedIn}
                onRequireLogin={promptLoginForBilling}
              />
              <DownloadPanel
                isOpen={openUtilityPanel === "download"}
                onOpenChange={(isOpen) => handleUtilityPanelOpenChange("download", isOpen)}
              />
              <PublicReference
                isOpen={openUtilityPanel === "policies"}
                onOpenChange={(isOpen) => handleUtilityPanelOpenChange("policies", isOpen)}
              />
            </>
          ) : (
            <div className="account-hydration-shell" aria-hidden="true" />
          )}
        </div>
      </section>
    </main>
  );
}
