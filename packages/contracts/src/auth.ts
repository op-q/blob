export type AuthStep = "email" | "otp" | "authenticated";

export type AuthChallenge = {
  email: string;
  expiresAt: string;
  maskedDestination: string;
};

export type TrialStatus = "trialing" | "expired" | "subscribed";

export type AccountEntitlement = {
  billingPortal: "web";
  currency: "USD";
  monthlyPriceCents: 2000;
  status: TrialStatus;
  trialEndsAt?: string;
  trialStartedAt?: string;
};
