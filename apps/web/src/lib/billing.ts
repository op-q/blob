export const billingPortalUrl = process.env.NEXT_PUBLIC_STRIPE_BILLING_PORTAL_URL?.trim() ?? "";

export const hasBillingPortal = Boolean(billingPortalUrl);

// Seam: today this opens a static portal link from env. Once the billing backend
// exists, swap this for a POST that mints a per-user Stripe billingPortal session
// (a real one-time magic link) and opens the URL it returns.
export function openBillingPortal(): boolean {
  if (!billingPortalUrl) {
    return false;
  }

  window.open(billingPortalUrl, "_blank", "noopener,noreferrer");
  return true;
}
