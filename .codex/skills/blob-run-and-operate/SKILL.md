---
name: blob-run-and-operate
description: >
  Load to run or operate any Blob surface: terminal prototype, HTTP/WebSocket
  API (incl. LAN phone testing), web/desktop/mobile dev loops, Fly.io deploy,
  Supabase migration push, EAS Android builds, chat logs, SQLite location,
  background work runs. Triggers: "run the server/app", "start Blob", "test
  from my phone", "deploy", "fly.io", "supabase db push", "EAS build",
  "where are the logs / the database", "/v1/message", "work_run".
---

# Blob Run and Operate

Command anatomy for every surface, data conventions, and deploy. Verified
2026-07-20. Full terminal command list: `commands.md`. Deploy detail:
`deploy.md`. All commands run from the repo root unless stated.

## When NOT to use this skill

- Environment doesn't exist yet → `blob-build-and-env`
- Deciding IF you may deploy/push (you may not — owner-gated) → `blob-change-control`
- Interpreting weird runtime behavior → `blob-debugging-playbook`

**Standing rule:** do NOT auto-start localhost/dev servers to validate changes
— validate with typecheck/build; run servers only for explicit live testing
the user asked for (`AGENTS.md` Architecture Rules).

## Server surfaces

Choose identity/storage posture separately from the server surface:

| Profile | Minimum configuration | Caller posture |
|---|---|---|
| Local computer | `BLOB_MODE=local` (default), loopback bind | One local user, no token; never expose publicly |
| Mobile cloud | `BLOB_MODE=hosted`, Supabase URL/key, `DATABASE_URL` | Supabase bearer + database entitlement; owner `admin` bypasses billing |
| Owner server | `BLOB_MODE=self_hosted`, `BLOB_SELF_HOSTED_TOKEN` (32+ chars) | Owner bearer on HTTP and WebSocket; SQLite, no Supabase/billing; use TLS remotely |

See `docs/architecture/deployment-profiles.md`. The installations do not yet
synchronize state, and workers see only files on their server machine.

| Surface | Command | Notes |
|---|---|---|
| Doctor (always first) | `python3 -m server.assistant_api.doctor` | Setup/keys/DB/push-readiness report; aliases: `npm run doctor`, `assistant-doctor` |
| Terminal | `python3 -m server.assistant_api` | Wake with `blob`; alternate-screen TUI; idle nudges after 45s (`ASSISTANT_TERMINAL_IDLE_NUDGE_SECONDS`); `quit` exits. Aliases: `npm run server:terminal`, `assistant-server` |
| HTTP API | `python3 -m server.assistant_api.http` | Binds 127.0.0.1:8000 (`ASSISTANT_API_HOST`/`ASSISTANT_API_PORT`/`PORT`). Success: `curl -s localhost:8000/health` → ok JSON. Aliases: `npm run server:api`, `assistant-api` |
| LAN phone testing | `ASSISTANT_API_HOST=0.0.0.0 python3 -m server.assistant_api.http` | Point mobile `EXPO_PUBLIC_BLOB_API_URL` at `http://<machine-ip>:8000` |

Route map (details in `blob-architecture-contract`): `GET /health`,
`POST /v1/sessions` (both public even with the internal-header gate on);
`POST /v1/message`, `POST /v1/audio/message` (multipart → Whisper),
`POST /v1/nudge`, `GET /v1/work/{run_id}`, `GET /v1/audio/replies/{id}`,
`GET/POST /v1/connectors...`, `GET /v1/task`, `GET /v1/components`,
`WS /v1/sessions/{id}/stream`.

## Background work lane

`/v1/message` may return an immediate WORKING ack + a `work_run` object when
the text looks like real work ("ask codex…", "fix …", or `background: true`
in the body). Poll `GET /v1/work/{run_id}` → `queued` / `running` /
`succeeded` (final response attached) / `failed`. Constraints (as of
2026-07-03): one global execution lock — runs are SERIALIZED, and all runs are
lost on server restart (`server/assistant_api/background_work.py`).

## Client dev loops

| Client | Commands | Rules |
|---|---|---|
| Web | `pnpm --dir apps/web dev` (= `next dev --webpack`); validate with `pnpm --dir apps/web typecheck && pnpm --dir apps/web build` | Webpack is FORCED — Next 16.2 Turbopack hangs locally (`apps/web/README.md`). Don't "fix" the dev script |
| Desktop | `npm run desktop:dev` then in a 2nd terminal `BLOB_DESKTOP_DEV_SERVER_URL=http://127.0.0.1:5174 npm --workspace apps/desktop run electron` | Server URL via `BLOB_API_URL` (default 127.0.0.1:8000). Desktop is NOT in CI — typecheck/build manually |
| Mobile | `cd apps/mobile && npx expo start --dev-client` | Needs an EAS **development build** installed on the phone (Rive = native code; Expo Go won't work). Metro reload suffices for TS/React/layout/API changes; REBUILD only for native deps, config plugins, permissions, or Expo/RN/Rive upgrades (`AGENTS.md`; `docs/dev/mobile-rive-dev-build.md`) |

## Data and artifact conventions

| Artifact | Location | Notes |
|---|---|---|
| SQLite workspace | `data/assistant.sqlite3` | `ASSISTANT_DB_PATH` overrides; `/data` volume in prod |
| Chat transcripts | `logs/chats/*.jsonl` | Gitignored; on by default; `ASSISTANT_CHAT_LOG=0` disables; auth codes redacted |
| egg-info | `.build/` | via setup.cfg |
| Rive faces | NOT committed | All surfaces render blank without a configured `.riv` URL — by design, never re-add a code-drawn fallback |

## Deploy and hosted ops — summary (detail: `deploy.md`)

- **Fly.io:** app `blob-api`, region `arn`, volume `blob_data`→`/data`,
  health `GET /health`, CORS locked to `https://blob.lifbom.com` +
  `https://api.ponchii.com`, and `BLOB_MODE=hosted` (fly.toml).
  **`fly deploy`/secrets/DNS are
  OWNER-ONLY** (never-touch list). Agent-safe dry run:
  `docker build -t blob-api . && docker run -p 8080:8080 blob-api` then
  `curl -s localhost:8080/health`. Live deploy state as of 2026-07-03:
  first deploy pending (owner) — `unknown` beyond that.
- **EAS Android:** `preview` (sideload APK) and `production` (Play AAB)
  profiles bake `EXPO_PUBLIC_BLOB_API_URL=https://api.ponchii.com`
  (`apps/mobile/eas.json`; commit `4682abf` — note: on dev, NOT pushed to
  origin as of 2026-07-03). Builds are owner-run (EAS account).
- **Supabase migrations:** dry-run then push:
  `npx --yes supabase db push --db-url "$DATABASE_URL" --dry-run` (expect
  "Remote database is up to date" when synced). Save file records 0001–0008
  pushed (2026-06-26); 0009–0010 hosted status `unknown` — verify with
  `npx --yes supabase migration list`, never assume.

## Provenance and maintenance

- Script aliases: `grep -n '"server:\|"desktop:\|"mobile:\|"web:' package.json`
- Route list: `grep -n '@app\.\(get\|post\|websocket\)' server/assistant_api/http.py`
- Background markers: `grep -n "BACKGROUND_WORK_MARKERS" server/assistant_api/http.py`
- fly.toml facts: `cat fly.toml`
- EAS profiles: `cat apps/mobile/eas.json`
- Unpushed commits: `git log origin/dev..dev --oneline`
