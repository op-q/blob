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

- One SPA landing/account app
- No duplicate assistant brain in the browser
- Tiny upper-left Blob logo
- Top idle Blob Rive face, non-interactive
- Desktop split layout: two equal centered columns, with the Blob face aligned
  to the right edge of the left column and account content aligned to the left
  edge of the right column
- Mobile stacked layout: Blob face above content, no fixed face while scrolling
- Email-code login/register matching the mobile flow
- Auth-dependent surfaces wait for session hydration before rendering login or
  account state, so signed-in users do not see a logged-out flash on reload
- Login/account messages stay as inline text only and clear after about 5
  seconds
- Logged-in account view replaces the login form with a flat account surface,
  click-to-upload avatar, account email, and one connector status row.
- The connector status row owns the web `disconnect all` action. Individual
  connect/disconnect flows belong in the Blob apps through conversation.
- One pricing box (price set in `apps/web/src/config/billing.ts`)
- The pricing card owns subscription management:
  - signed out: the card shows `inactive` and prompts login
  - signed in: the card shows `active` and opens Stripe billing when configured
- Download chooser is collapsed behind one account-view button and stays a
  plain app list.
- Privacy, terms, and help use a clearly visible collapsed policy row on the
  same SPA
- Download and policies behave as one small accordion group: opening one closes
  the other
- Render server-owned response fields when assistant UI appears:
  - `face_state`
  - `caption`
  - `speech`
  - future activity/approval metadata

## Development

Install web dependencies with pnpm:

```bash
corepack prepare pnpm@11.7.0 --activate
pnpm --dir apps/web install
```

`pnpm-workspace.yaml` is intentionally scoped to this app. It keeps pnpm v11
settings here and explicitly allows the `sharp` (Next image optimization) and
`unrs-resolver` (Jest's native module resolver) install scripts.

Run the web app:

```bash
pnpm --dir apps/web dev
```

The dev script uses Webpack because the current Next 16.2/Turbopack dev path can
hang on local requests in this app. Production builds still use the normal Next
build path.

Test:

```bash
pnpm --dir apps/web test
pnpm --dir apps/web test:watch
```

Jest via `next/jest` (`apps/web/jest.config.js`), for pure logic (`*.test.ts`
co-located with the file it tests) — no component/DOM testing set up yet. Pin
`jest` to an exact version in `package.json` (currently `30.2.0`): 30.4.1 and
30.4.2 both ship a real upstream bug (`jest-runtime` calls
`this._moduleMocker.clearMocksOnScope`, which the paired `jest-mock` release
doesn't implement, so every suite fails at startup) — check before bumping.
New test files need `/// <reference types="jest" />` at the top; pnpm's
node_modules layout does not make tsc pick up `@types/jest` globals
automatically the way a flat `node_modules` would.

Build:

```bash
pnpm --dir apps/web build
```

Create `apps/web/.env.local` from `.env.example`:

```text
NEXT_PUBLIC_SUPABASE_URL=
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=
SUPABASE_SERVICE_ROLE_KEY=
NEXT_PUBLIC_STRIPE_BILLING_PORTAL_URL=
NEXT_PUBLIC_BLOB_RIVE_URL=
NEXT_PUBLIC_BLOB_RIVE_ARTBOARD=Blob
NEXT_PUBLIC_BLOB_RIVE_STATE_MACHINE=BlobFace
```

For a local bundled Rive file, place it at `apps/web/public/blob.riv` and set:

```text
NEXT_PUBLIC_BLOB_RIVE_URL=/blob.riv
```

## Styling

The web app should share Blob's visual direction with mobile, but not share
React Native components. Keep the style language copied intentionally for now:
white background, muted text, one dark card/action color, one border color, and
danger red. Extract shared design tokens later only when both apps have enough
real surface area to justify it.

Typography is Space Grotesk. Web uses the five static `.woff2` files under
`public/fonts/space-grotesk/` and loads them from `src/app/globals.css`.

## Caching

Account, connector, billing, approval, and private assistant responses should
default to `no-store`. If a response contains user-owned state, credentials,
signed URLs, approval state, or connector results, do not let framework caching
make it stale or visible across users.

Public immutable assets may be cached for a long time only when the URL is
versioned or content-addressed. Signed URLs should be cached only on the client,
with a TTL shorter than the server-issued expiry, and the cache key must include
the user/account/scope that authorized the URL.

## Profile Images

The current profile image upload happens by clicking the avatar and is
browser-local. It gives the account view the right shape without adding a
premature storage bucket or putting large image data inside auth metadata. Move
this to a server-backed profile/avatar endpoint when account storage and billing
are wired.

The account signal row currently shows a placeholder connector count and the
only web connector action: `disconnect all`.
Subscription active/inactive status belongs on the EUR 20 pricing card until
real entitlement data is wired. Wire the connector count to server-owned
connector status once that state is available to the web account surface.

## Public Reference Components

Privacy, terms, help, downloads, account deletion, and billing support belong on
the web surface. They may be collapsed or component-based inside the SPA, but
they should stay directly discoverable on the web. Do not require a user to ask
Blob to reveal legally or account-important material.

## Connectors

The web account surface should show connected external services in the account
status row once the server exposes account connector state. Individual connector
management stays in Blob apps where the user can talk through connect,
disconnect, permissions, and approval context. The web surface should keep only
disconnect-all as an account escape hatch.

## Download

Use one download chooser in the account view. Keep it as a plain list. The
browser may detect the visitor's OS and place the matching build first.

- macOS: ship one universal app if possible.
- macOS: also show a terminal install command for developer/power users.
- Windows: start with one x64 installer, add ARM64 only when needed.
- Linux: show the terminal install command first, then add package formats after
  demand.
- Android: use a private/internal test build first, then Play Store tracks.
- iOS: use TestFlight first, then App Store distribution.

## Billing

- Price and trial length live in one place: `apps/web/src/config/billing.ts`.
- Real Stripe wiring: embedded SetupIntent + PaymentElement checkout, a
  webhook that keeps `profiles.subscription_status` in sync, and a
  server-created Customer Portal session for the signed-in user's real Stripe
  customer (the "manage" link). See `docs/services/stripe.md` for the full
  flow, required env vars, and security rules.
- Billing state renders from `profiles.subscription_status`, written
  server-side only (webhook + `/api/billing/subscribe`) — never from client
  assumptions or cached account UI.

## Account

- Login/register
- Connectors
- Subscription management
- Delete account

Account deletion is a small signed-in text action. It requests a fresh
email-code with `create_user: false`, verifies the code through
`/api/account/delete`, checks that the code belongs to the signed-in email, and
then deletes the Supabase Auth user through the server-only
`SUPABASE_SERVICE_ROLE_KEY`. Keep that key out of client env vars.

This is the auth-account delete path. Before production, define the wider data
cleanup policy for billing records, connector grants, memory, notes, and any
audit records that must be retained.

Account deletion and other account-lifecycle flows should be request-driven,
retryable, and reversible within the stated grace window: mark pending first,
disable new risky activity, wait for billing/connector obligations to settle,
then purge through a logged background job.

## Public Reference

- Privacy policy
- Terms
- Help/support
- Account deletion instructions
- Download pages
