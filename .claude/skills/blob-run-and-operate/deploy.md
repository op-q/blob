# Deploy detail (Fly.io + EAS + Supabase) — verified 2026-07-03

Source of truth: `docs/dev/deploy-fly.md`, `fly.toml`, `Dockerfile`,
`apps/mobile/eas.json`. **Owner-only steps are marked — agents must not run
them** (`docs/product/autopilot.md` never-touch list).

## Container facts

- `Dockerfile`: `python:3.12-slim`; copies `pyproject.toml`, `setup.cfg`,
  `server/` only (clients are built elsewhere); `pip install .`; env baked:
  host 0.0.0.0, port 8080, DB `/data/assistant.sqlite3`; CMD runs the HTTP API.
- `.dockerignore` excludes `.env*` (except .env.example), apps, docs, tests,
  data, `.claude` — secrets cannot leak into the image via context.
- `fly.toml`: app `blob-api`, region `arn`, mount `blob_data`→`/data`,
  force_https, auto stop/start (min 0 machines), health `GET /health` every
  30s, VM shared-cpu-1x/512MB, CORS `ASSISTANT_ALLOWED_ORIGINS=
  https://blob.lifbom.com,https://api.ponchii.com`.

## Agent-safe: local container dry run

```bash
docker build -t blob-api .
docker run -p 8080:8080 blob-api
curl -s localhost:8080/health   # expect ok JSON; truthful offline mode with no secrets
```

## Owner-only: first deploy (from docs/dev/deploy-fly.md)

```bash
curl -L https://fly.io/install.sh | sh          # (owner) install flyctl
fly auth login                                   # (owner)
fly apps create blob-api                         # (owner)
fly volumes create blob_data --region arn --size 1   # (owner)
fly secrets set BLOB_ENCRYPTION_KEY=... SUPABASE_URL=... SUPABASE_ANON_KEY=... \
  SUPABASE_SERVICE_ROLE_KEY=... OLLAMA_MODEL=gpt-oss:120b \
  OLLAMA_BASE_URL=https://ollama.com OLLAMA_API_KEY=... \
  ELEVENLABS_API_KEY=... ELEVENLABS_VOICE_ID=...        # (owner; names only here)
fly deploy                                       # (owner)
fly status && curl -s https://blob-api.fly.dev/health
fly certs add api.ponchii.com                    # (owner) + DNS CNAME api -> blob-api.fly.dev
curl -s https://api.ponchii.com/health
```

Status 2026-07-03: scaffolding ready, **first deploy pending (owner)** —
live state `unknown`. Checklist Current Sprint items 1b/1c track it.

## Owner-only: EAS Android builds

```bash
cd apps/mobile
npx eas build --platform android --profile preview      # sideloadable APK
npx eas build --platform android --profile production   # Play AAB, autoIncrement
```

Both profiles bake `EXPO_PUBLIC_BLOB_API_URL=https://api.ponchii.com`
(commit `4682abf`). The `development` profile stays on local `.env`/Metro.
Deploy the API before shipping these builds or the app points at a dead host.

## Hosted Supabase migrations

```bash
npx --yes supabase migration list                                  # local vs remote
npx --yes supabase db push --db-url "$DATABASE_URL" --dry-run      # expect "Remote database is up to date" when synced
npx --yes supabase db push --db-url "$DATABASE_URL"                # apply (owner-context credentials)
```

Verified-push discipline (precedent 2026-06-26): never trust a claim that a
push happened — run `migration list` + `--dry-run` yourself. Recorded state:
0001–0008 pushed; 0009–0010 `unknown`. RLS: enabled on all user-owned tables;
write policies added in 0007/0008 (ignore `docs/architecture/minimal-db.md`,
which is stale on this — see `blob-docs-and-writing`).

## Domains

`api.ponchii.com` = hosted API (target). `blob.lifbom.com` = web app origin /
mobile connect deep-link default. Desktop installer docs still use a
`<blob-site>` placeholder. No doc declares one canonical public domain —
`open` naming decision; don't hardcode new references without asking.
