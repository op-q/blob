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
- Desktop split layout: fixed Blob face on the left, account/product content on
  the right
- Mobile stacked layout: Blob face above content, no fixed face while scrolling
- Email-code login/register matching the mobile flow
- One pricing box at EUR 20/month
- Subscription state reads `active` when signed in
- Invoices appear below pricing
- Collapsed privacy, terms, and help components on the same SPA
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
settings here and explicitly allows Next's `sharp` install script.

Run the web app:

```bash
pnpm --dir apps/web dev
```

The dev script uses Webpack because the current Next 16.2/Turbopack dev path can
hang on local requests in this app. Production builds still use the normal Next
build path.

Build:

```bash
pnpm --dir apps/web build
```

Create `apps/web/.env.local` from `.env.example`:

```text
NEXT_PUBLIC_SUPABASE_URL=
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=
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

## Public Reference Components

Privacy, terms, help, downloads, account deletion, and billing support belong on
the web surface. They may be collapsed or component-based inside the SPA, but
they should stay directly discoverable on the web. Do not require a user to ask
Blob to reveal legally or account-important material.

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
