# Web App

The web app should consume the same server-owned assistant response contract as
mobile and terminal clients.

The web surface is not the first assistant loop. Mobile/terminal prove the live
conversation first; web should stay thin and mostly account/product surface until
there is a reason to add richer browser interaction.

The web app is also the canonical public surface for privacy, terms, help,
downloads, billing, and account-management pages. The signed-in Blob app should
not carry permanent links to those pages. When a user asks Blob about privacy,
terms, help, or account details, Blob may pull up a temporary read-only
component backed by the same canonical web content.

## First Shape

- One landing/account app
- No duplicate assistant brain in the browser
- Render server-owned response fields when assistant UI appears:
  - `face_state`
  - `caption`
  - `speech`
  - future activity/approval metadata

## Download

- Linux
- Windows
- MacOS
- Android
- IOS

## Billing

- EUR 20/month

## Account

- Login/register
- Connectors
- Subscriptions + invoices
- Delete account

## Public Reference

- Privacy policy
- Terms
- Help/support
- Account deletion instructions
- Download pages
