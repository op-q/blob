# Onboarding And Billing

## Authentication

The assistant uses email-only authentication.

Flow:

1. User enters an email address.
2. The backend sends a one-time passcode to that email.
3. User enters the passcode.
4. If the email is new, the account is created.
5. If the email already exists, the user is signed in.

There are no passwords.

## Trial

Every new account gets 24 hours of full access.

The trial starts after the first successful passcode verification. During the trial, the user can try every feature that is available in the current product.

## Subscription

After the 24-hour trial expires:

- The backend sends the user an email explaining that a subscription is required to continue.
- The subscription price is USD 20 per month.
- Subscription checkout and account billing are handled on the website.
- Future clients should reflect account status, but should avoid unsupported in-app purchase bypass language or flows.

## Store Compliance

Website billing must be implemented with current Apple App Store and Google Play rules in mind.

If mobile apps are distributed through app stores later, subscription prompts, external links, calls to action, and account-management flows must be reviewed for the current storefront, region, and entitlement requirements before release.
