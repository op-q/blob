"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import type { Session } from "@supabase/supabase-js";
import { AnimatePresence, motion } from "framer-motion";

import { AuthPanel } from "./auth-panel";
import { DeleteAccountForm, DeleteAccountTrigger } from "./delete-account-control";
import { DownloadSection } from "./download-section";
import { LogoMark } from "./logo-mark";
import { MascotHero } from "./mascot-hero";
import { ProfileCard } from "./profile-card";
import { PurchaseModal } from "./purchase-modal";
import { Modal } from "./ui/modal";
import { openBillingPortal, subscribeWithSetupIntent } from "../lib/billing";
import { PRICE_LABEL, TRIAL_DURATION_DAYS } from "../config/billing";
import { deriveSubscriptionState, nextTrialTickMs, trialRemainingMs } from "../lib/subscription";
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
type DeleteAccountStep = "idle" | "code";
type ConnectorConnection = {
  id: string;
};

const MESSAGE_TIMEOUT_MS = 5000;
const initialConnectorConnections: ConnectorConnection[] = [];

export function BlobWebApp() {
  const [authError, setAuthError] = useState<string | null>(null);
  const [authStep, setAuthStep] = useState<AuthStep>("email");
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
  const [isPurchaseOpen, setIsPurchaseOpen] = useState(false);
  const [purchaseNotice, setPurchaseNotice] = useState<string | null>(null);
  const [billingError, setBillingError] = useState<string | null>(null);
  const [subscriptionStatus, setSubscriptionStatus] = useState<string | null>(null);
  const [trialEndsAt, setTrialEndsAt] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());

  const code = useMemo(() => codeDigits.join(""), [codeDigits]);
  const isSignedIn = Boolean(session);
  const connectedConnectorCount = connectorConnections.length;
  const sessionEmail = session?.user.email ?? null;
  const userId = session?.user.id ?? null;
  const accessToken = session?.access_token ?? null;
  const subscription = useMemo(
    () => deriveSubscriptionState(subscriptionStatus, trialEndsAt, now),
    [subscriptionStatus, trialEndsAt, now]
  );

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

  // Drive the free-trial countdown. Re-tick at a self-adjusting cadence: every
  // 30s while hours remain, every second in the final hour.
  useEffect(() => {
    if (!isSignedIn) {
      return;
    }

    let timer = 0;

    const schedule = () => {
      const remaining = trialRemainingMs(trialEndsAt, Date.now());
      timer = window.setTimeout(() => {
        setNow(Date.now());
        schedule();
      }, nextTrialTickMs(remaining));
    };

    schedule();

    return () => window.clearTimeout(timer);
  }, [isSignedIn, trialEndsAt]);

  useEffect(() => {
    if (!userId) {
      setSubscriptionStatus(null);
      setTrialEndsAt(null);
      return;
    }

    let cancelled = false;
    const client = getSupabaseClient();

    if (!client) {
      setSubscriptionStatus(null);
      setTrialEndsAt(null);
      return;
    }

    Promise.all([
      client.from("profiles").select("subscription_status").eq("id", userId).maybeSingle(),
      client.from("account_access").select("trial_ends_at").eq("user_id", userId).maybeSingle()
    ]).then(([profileResult, accessResult]) => {
      if (!cancelled) {
        setSubscriptionStatus(profileResult.data?.subscription_status ?? null);
        setTrialEndsAt(accessResult.data?.trial_ends_at ?? null);
      }
    });

    return () => {
      cancelled = true;
    };
  }, [userId]);

  useEffect(() => {
    if (!authError) {
      return;
    }

    const timer = window.setTimeout(() => setAuthError(null), MESSAGE_TIMEOUT_MS);

    return () => window.clearTimeout(timer);
  }, [authError]);

  useEffect(() => {
    if (!billingError) {
      return;
    }

    const timer = window.setTimeout(() => setBillingError(null), MESSAGE_TIMEOUT_MS);

    return () => window.clearTimeout(timer);
  }, [billingError]);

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

  const disconnectAllConnectors = useCallback(() => {
    setConnectorConnections([]);
  }, []);

  // No memory-wipe endpoint exists yet; this stub mirrors disconnectAllConnectors
  // until the server exposes one.
  const revokeMemory = useCallback(() => {}, []);

  const openPurchase = useCallback(() => {
    setPurchaseNotice(null);
    setIsPurchaseOpen(true);
  }, []);

  const closePurchase = useCallback(() => {
    setIsPurchaseOpen(false);
    setPurchaseNotice(null);
  }, []);

  const confirmSubscribe = useCallback(
    async (setupIntentId: string) => {
      if (!accessToken) {
        setPurchaseNotice("Sign in again before subscribing.");
        return;
      }

      setPurchaseNotice("Confirming subscription…");

      try {
        const status = await subscribeWithSetupIntent(accessToken, setupIntentId);
        setSubscriptionStatus(status);
        setIsPurchaseOpen(false);
        setPurchaseNotice(null);
      } catch (error) {
        setPurchaseNotice(
          error instanceof Error ? error.message : "Could not confirm the subscription."
        );
      }
    },
    [accessToken]
  );

  const manageBilling = useCallback(async () => {
    if (!accessToken) {
      setBillingError("Sign in again before managing billing.");
      return;
    }

    const errorMessage = await openBillingPortal(accessToken);

    if (errorMessage) {
      setBillingError(errorMessage);
    }
  }, [accessToken]);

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
        <MascotHero />
        <div className="hero-pricing">
          <span className="hero-pricing__kicker">{TRIAL_DURATION_DAYS} days free</span>
          <span className="hero-pricing__price">then {PRICE_LABEL}/mo</span>
        </div>
      </section>

      <section className="content-section" aria-busy={!isAuthReady} aria-label="Account">
        <div className="stack">
          {isAuthReady ? (
            <>
              <AnimatePresence initial={false} mode="wait">
                {isSignedIn && userId ? (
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
                      deleteAccountError={deleteAccountStep === "idle" ? deleteAccountError : null}
                      deleteAccountNotice={deleteAccountStep === "idle" ? deleteAccountNotice : null}
                      email={sessionEmail}
                      error={authError ?? billingError}
                      priceLabel={PRICE_LABEL}
                      subscription={subscription}
                      onDisconnectAllConnectors={disconnectAllConnectors}
                      onManageBilling={manageBilling}
                      onRevokeMemory={revokeMemory}
                      onSignOut={handleSignOut}
                      onSubscribe={openPurchase}
                      userId={userId}
                      footerAction={
                        <DeleteAccountTrigger
                          isSubmitting={isDeletingAccount}
                          onRequestCode={requestDeleteAccountCode}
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
                      prompt={loginPrompt}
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

              <PurchaseModal
                accessToken={accessToken}
                isOpen={isPurchaseOpen}
                notice={purchaseNotice}
                priceLabel={PRICE_LABEL}
                onClose={closePurchase}
                onSubscribe={confirmSubscribe}
              />

              <Modal
                isOpen={deleteAccountStep === "code"}
                onClose={cancelDeleteAccount}
                subtitle="This can't be undone."
                title="Delete account"
              >
                <DeleteAccountForm
                  code={deleteAccountCode}
                  cooldownSeconds={deleteAccountCooldown}
                  email={sessionEmail}
                  error={deleteAccountError}
                  isSubmitting={isDeletingAccount}
                  notice={deleteAccountNotice}
                  onCancel={cancelDeleteAccount}
                  onChangeCode={(value) => setDeleteAccountCode(value.slice(0, 6))}
                  onResend={resendDeleteAccountCode}
                  onSubmit={submitDeleteAccount}
                />
              </Modal>
            </>
          ) : (
            <div className="account-hydration-shell" aria-hidden="true" />
          )}
        </div>
      </section>

      <section className="below-section" aria-label="Get Blob">
        {isAuthReady ? (
          <div className="below-stack">
            <DownloadSection />
          </div>
        ) : null}
      </section>
    </main>
  );
}
