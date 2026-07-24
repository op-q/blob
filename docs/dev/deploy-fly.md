# Deploying The Blob API To Fly.io (api.blob.lifbom.com)

Last checked: 2026-07-20

The repo ships `Dockerfile`, `.dockerignore`, and `fly.toml`. The API serves
`/health` for checks, honors `ASSISTANT_API_HOST`/`ASSISTANT_API_PORT` (and
container-conventional `PORT`), stores local SQLite on the `/data` volume,
and locks CORS through `ASSISTANT_ALLOWED_ORIGINS`.

`fly.toml` explicitly sets `BLOB_MODE=hosted`. The repository default is now
`local`, so any other hosted deployment must set hosted mode deliberately to
activate Supabase authentication and entitlement checks.

This Fly API is Blob's mobile-cloud profile. The owner can use it now without
buying a subscription by keeping the owner's `public.account_access.role` set
to `admin`; the existing entitlement function intentionally treats `admin`
and `comped` as billing bypasses. Keep public signup closed operationally while
Blob is owner-only. Trial and subscription checks remain intact for a future
commercial release.

Owner-only moments are marked **(owner)** — they need the owner's accounts,
keys, or DNS and must never be done by an agent alone.

## One-Time Setup

```bash
# 1. (owner) Install flyctl and sign in
curl -L https://fly.io/install.sh | sh
fly auth login

# 2. (owner) Create the app and the data volume (pick the region you like;
#    fly.toml defaults to arn/Stockholm)
fly apps create blob-api
fly volumes create blob_data --region arn --size 1

# 3. (owner) Set secrets — never commit these, never put them in fly.toml
fly secrets set \
  BLOB_ENCRYPTION_KEY=... \
  SUPABASE_URL=... \
  SUPABASE_ANON_KEY=... \
  SUPABASE_SERVICE_ROLE_KEY=... \
  OLLAMA_MODEL=gpt-oss:120b \
  OLLAMA_BASE_URL=https://ollama.com \
  OLLAMA_API_KEY=... \
  ELEVENLABS_API_KEY=... \
  ELEVENLABS_VOICE_ID=...
```

Notes:

- `OLLAMA_*` points the brain at Ollama Cloud; there is no local Ollama in
  the container.
- `ELEVENLABS_*` is optional — without it (or without credits) mobile falls
  back to on-device speech.
- Skip any secret that is not in use yet; the server degrades truthfully.
- Hosted mode fails closed when Supabase URL/key configuration is missing.

## Deploy

```bash
fly deploy            # (owner) or CI with a deploy token later
fly status
curl -s https://blob-api.fly.dev/health
```

## Custom Domain (owner)

```bash
fly certs add api.blob.lifbom.com
```

Then at the DNS provider for lifbom.com, add the records `fly certs show
api.blob.lifbom.com` asks for (CNAME `api.blob` →
`blob-api.fly.dev`, or the A/AAAA pair it prints). Wait for the cert to issue, then:

```bash
curl -s https://api.blob.lifbom.com/health
```

## Production Client Wiring

- `apps/mobile/eas.json` already pins
  `EXPO_PUBLIC_BLOB_API_URL=https://api.blob.lifbom.com` into the `preview` and
  `production` profiles.
- If a web origin needs the API later, add it to
  `ASSISTANT_ALLOWED_ORIGINS` in `fly.toml` (comma-separated) and redeploy.

## Android Builds Against The Hosted API (owner)

```bash
cd apps/mobile

# Sideloadable demo APK (internal distribution, no Metro/dev server)
npx eas build --platform android --profile preview

# Google Play internal-testing AAB (auto-incremented version)
npx eas build --platform android --profile production
```

Both profiles bake in the hosted API URL at build time. The dev-client
profile keeps using the local `.env` / Metro flow and is unaffected.

## What Persists Where

- Supabase/Postgres: durable product state (auth, hosted DB).
- `/data` volume: the machine-local SQLite workspace. Single-machine only;
  do not scale this app to multiple machines while SQLite is the primary
  local store.
- Machine disk outside `/data`: ephemeral, wiped on deploy.

## Safety Rules

- Deploys, secrets, and DNS are on the autopilot never-touch list
  (`docs/product/autopilot.md`): agents may prepare configs and docs, only
  the owner runs `fly deploy`, `fly secrets`, and DNS changes until an
  explicit standing grant exists.
- Never commit `.env` or any real key. `.dockerignore` excludes `.env*`
  from images; keep it that way.

## Validation

- Local container dry run: `docker build -t blob-api . && docker run -p
  8080:8080 blob-api`, then `curl -s localhost:8080/health`.
- Expected safe failure: with no secrets set, the API boots in offline
  reasoning mode and `/health` still returns ok, but authenticated product
  routes return `503` until Supabase auth is configured.

## Status

- Scaffolding ready; first deploy pending **(owner)**.
