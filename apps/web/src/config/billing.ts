// Single source of truth for Blob's subscription price and trial length.
//
// The Stripe side is not driven by this file: `STRIPE_PRICE_ID` (server env)
// points at whatever Price object actually exists in the Stripe dashboard, and
// that Price's amount is what gets charged. If you change SUBSCRIPTION_PRICE
// here, update the Stripe Price (and STRIPE_PRICE_ID) to match, or the
// displayed price and the charged price will drift apart.

export const CURRENCY_SYMBOL = "€";
export const SUBSCRIPTION_PRICE = 15;
export const PRICE_LABEL = `${CURRENCY_SYMBOL}${SUBSCRIPTION_PRICE}`;

export const TRIAL_DURATION_DAYS = 3;
export const TRIAL_DURATION_MS = TRIAL_DURATION_DAYS * 24 * 60 * 60 * 1000;
