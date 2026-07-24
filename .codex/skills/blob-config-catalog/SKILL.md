---
name: blob-config-catalog
description: >
  Load to answer "what does env var X do / where is it read / what's the
  default", to add a new configuration variable, or to audit .env.example
  drift. Covers all server vars (OLLAMA_*, OPENAI_*, ASSISTANT_*, BLOB_*,
  ELEVENLABS_*, SUPABASE_*, DATABASE_URL, BRAVE_SEARCH_API_KEY,
  GOOGLE_CALENDAR_ACCESS_TOKEN) and client vars (EXPO_PUBLIC_*, NEXT_PUBLIC_*,
  VITE_*, BLOB_API_URL). Triggers: "env var", ".env.example", "config",
  "default value", "which knobs are production vs experimental".
---

# Blob Config Catalog

Every configuration axis: name → default → where read → class. SKILL.md holds
the most-touched vars and the checklists; the FULL table is in `reference.md`
(open it for anything not listed here). Verified 2026-07-20 by grepping the
live tree — regenerate with the Provenance commands when in doubt.

**Never write secret values anywhere.** `.env*` is gitignored; production
secrets go through `fly secrets set` (owner-only).

## When NOT to use this skill

- What VALUE to tune a brain knob to → `blob-reasoning-brains`
- Setting up `.env` on a fresh machine → `blob-build-and-env`
- Deploy-time env (fly.toml/Dockerfile) mechanics → `blob-run-and-operate`

## The vars you'll touch most

| Var | Default | Read at | Notes |
|---|---|---|---|
| `BLOB_MODE` | `local` | `server/deployment.py`, `server/assistant_api/http.py`, `server/assistant_api/bootstrap.py` | `local` = keyless SQLite; `hosted` = Supabase/Postgres entitlement; `self_hosted` = SQLite + owner bearer |
| `BLOB_SELF_HOSTED_TOKEN` | "" (invalid) | `server/deployment.py`, `server/assistant_api/http.py` | Required in `self_hosted`; at least 32 characters; protects HTTP and WebSocket callers |
| `BLOB_BRAIN_PROVIDER` | "" (compatibility chain) | `server/assistant_api/bootstrap.py` | Explicit `offline`, `ollama`, `openai`, or `anthropic`; selected paid providers fail closed when unconfigured |
| `OLLAMA_MODEL` | "" (Ollama off) | `server/reasoning/ollama_provider.py` | Preferred local brain selector |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | same | `https://ollama.com` = direct cloud (needs `OLLAMA_API_KEY`; num_predict floor 512 kicks in) |
| `OLLAMA_NUM_PREDICT` | 120 (cloud min 512 ENFORCED) | `:193` | See incident #3, `blob-debugging-playbook` |
| `OPENAI_API_KEY` | "" | openai_provider, http.py (Whisper) | Hosted reasoning + audio transcription fallback |
| `ASSISTANT_MODEL` | `gpt-5.4-mini` | `openai_provider.py` | OpenAI model override |
| `ANTHROPIC_API_KEY` | "" | `server/reasoning/anthropic_provider.py` | Anthropic Messages API brain credential |
| `ANTHROPIC_MODEL` | `claude-sonnet-5` | same | Anthropic brain model override |
| `BLOB_ALLOWED_ROOTS` | "" (workers disabled) | `server/workers/config.py` | Comma/newline-separated absolute roots; broad and sensitive roots are rejected |
| `BLOB_DEFAULT_WORKER` / `BLOB_DEFAULT_WORKER_MODE` | `codex` / `inspect` | same | Explicit local-worker defaults; command syntax still names worker and access mode |
| `BLOB_REQUIRE_APPROVAL_FOR_WRITES` / `BLOB_REQUIRE_APPROVAL_FOR_EXECUTION` | true / true | same | Independent edit and execute approval gates |
| `BLOB_WORKER_TIMEOUT_SECONDS` / `BLOB_WORKER_OUTPUT_LIMIT` | 1800 / 50000 | same | Subprocess timeout and persisted-output bound |
| `ASSISTANT_API_HOST` / `ASSISTANT_API_PORT` | `127.0.0.1` / 8000 (`PORT` fallback) | `http.py:711-717` | LAN phone: host `0.0.0.0`; Fly: 0.0.0.0:8080 |
| `ASSISTANT_DB_PATH` | `data/assistant.sqlite3` | `server/storage/database.py` | `/data/assistant.sqlite3` in the container |
| `BLOB_SCHEDULER_TICK_SECONDS` | 30 | `server/assistant_api/scheduler.py` | API scheduler poll interval; invalid/non-positive values fall back |
| `BLOB_SCHEDULER_CATCHUP_MAX` | 6h | same | Maximum catch-up lateness; accepts seconds or s/m/h suffixes |
| `BLOB_AUTOPILOT_REVIEW` | `required` | `server/autopilot/executor.py` | `off` skips review explicitly; unknown values stay strict and require an online reviewer |
| `BLOB_ENCRYPTION_KEY` | "" — required for credential storage | `server/auth/encryption.py` | Fernet master key; missing → loud failure on connect (by design) |
| `BLOB_DEV` | "" | `runtime.py` | `1` = show `[brain unavailable — …]` in-reply; UNDOCUMENTED in .env.example |
| `ASSISTANT_ALLOWED_ORIGINS` | `*` | `server/assistant_api/security.py` | CORS + WS origin list; prod locked in fly.toml |
| `ELEVENLABS_API_KEY` / `ELEVENLABS_VOICE_ID` | "" | `server/connectors/elevenlabs.py`, http.py | Server-owned TTS; users never connect this |
| `EXPO_PUBLIC_BLOB_API_URL` | `http://127.0.0.1:8000` (mobile .env.example) | `apps/mobile/src/features/live/useBlobLiveSession.ts` | BAKED to `https://api.blob.lifbom.com` in eas.json preview/production |
| `DATABASE_URL` | none | `server/storage/postgres.py`, bootstrap | Server-only Postgres DSN (Supabase) |
| `SUPABASE_URL` / `SUPABASE_PUBLISHABLE_KEY` (`SUPABASE_ANON_KEY` legacy) | none | bootstrap, http.py | Enables auth gate on connector connect |

## Class definitions

- **production** — documented, used in the hosted/real path.
- **dev** — local development convenience.
- **experimental** — temporary or feature-flag-ish; expect replacement.
- **ops-only** — consumed by CLI/doctor/scripts, not the server process.

## Undocumented-but-live knobs (as of 2026-07-20)

Missing from `.env.example` but read by code — the drift list:
`CODEX_MODEL` (default `gpt-4o-mini`, `server/connectors/codex_cloud.py:16`),
`BLOB_DEV`, `ASSISTANT_CHAT_LOG` (default on) + `ASSISTANT_CHAT_LOG_DIR`,
`ASSISTANT_TERMINAL_IDLE_NUDGE_SECONDS` (default 45),
`GOOGLE_CALENDAR_ACCESS_TOKEN` (experimental — checklist wants it replaced),
`VITE_BLOB_RIVE_URL` + `BLOB_API_URL` + `BLOB_DESKTOP_DEV_SERVER_URL`
(desktop). `SUPABASE_SERVICE_ROLE_KEY` is in
`.env.example` but its only reader is the web app's account-delete API route
(`apps/web/src/app/api/account/delete/route.ts`) — no Python server read
found; treat as web-server-only.

## Checklist: ADD a new env var

1. Read via `os.environ.get("NAME", explicit_default)` (or the provider's
   env-reader pattern) — never a bare `[]` access.
2. Add to `.env.example` with a one-line comment (names/placeholders only).
3. Setup-critical? Add a check to `server/assistant_api/doctor.py`.
4. User-facing? Document in README's config section.
5. Enforced minimums/coercions for values that can silently break output
   (precedent: the num_predict cloud floor).
6. Add to `reference.md` in this skill; if brain-related, note it in
   `blob-reasoning-brains`.
7. Test env parsing (pattern: `tests/test_reasoning_ollama_provider.py`).

## Checklist: AUDIT drift

Run the greps in Provenance; diff against `reference.md` and `.env.example`.
Historic lesson: a stale local `.env` value (num_predict 56) reintroduced a
fixed bug — the catalog tells you what SHOULD be set, never what IS set on a
machine.

## Provenance and maintenance

Regenerate the raw inventory (run from repo root; excludes worktrees):
- Server: `grep -rn "os.environ" server/ scripts/ | grep -v __pycache__`
- Mobile: `grep -rn "process.env.EXPO_PUBLIC" apps/mobile/src/ | cut -d: -f1,2,3 | sort -u` and `cat apps/mobile/src/types/env.d.ts`
- Web: `grep -rn "process.env.NEXT_PUBLIC\|process.env.SUPABASE" apps/web/src/`
- Desktop: `grep -rn "process.env\|import.meta.env" apps/desktop/{electron,src}/`
- Example files: `cat .env.example .env.supabase.example apps/mobile/.env.example apps/web/.env.example`
- EAS-baked values: `grep -n "EXPO_PUBLIC" apps/mobile/eas.json`
