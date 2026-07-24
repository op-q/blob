# Full configuration table (verified 2026-07-20)

Anchors are approximate where the file churns; regenerate with the Provenance
greps in SKILL.md. "Example?" = present in the relevant `.env.example`.

## Server — reasoning

| Var | Default | Read at | Purpose | Class | Example? |
|---|---|---|---|---|---|
| BLOB_BRAIN_PROVIDER | "" (compatibility chain) | server/assistant_api/bootstrap.py | Explicit `offline`, `ollama`, `openai`, or `anthropic`; configured selections fail closed instead of crossing paid providers | production | yes |
| OLLAMA_MODEL | "" (disables Ollama) | server/reasoning/ollama_provider.py:52 | Select local/cloud Ollama brain | production | yes |
| OLLAMA_BASE_URL | http://localhost:11434 | ollama_provider.py:58 | Endpoint; https://ollama.com = direct cloud | production | yes |
| OLLAMA_API_KEY | "" | ollama_provider.py:60 | Bearer for direct Ollama Cloud | production | yes |
| OLLAMA_NUM_PREDICT | 120; cloud floor 512 enforced | ollama_provider.py:193 | Output token budget | production | yes |
| OLLAMA_TEMPERATURE | 0.9 | ollama_provider.py:64 | Sampling | production | yes |
| OLLAMA_REPEAT_PENALTY | 1.3 | ollama_provider.py:68 | Anti-parroting | production | yes |
| OLLAMA_TOP_P | 0.92 | ollama_provider.py:72 | Sampling | production | yes |
| OPENAI_API_KEY | "" | openai_provider.py:33; http.py:260 (Whisper) | Hosted reasoning + STT | production | yes |
| ASSISTANT_MODEL | gpt-5.4-mini | openai_provider.py:39 | OpenAI model | production | yes |
| ANTHROPIC_API_KEY | "" | server/reasoning/anthropic_provider.py | Anthropic Messages API brain credential | production | yes |
| ANTHROPIC_MODEL | claude-sonnet-5 | same | Anthropic brain model | production | yes |
| CODEX_MODEL | gpt-4o-mini | server/connectors/codex_cloud.py:16 | Codex connector model (was codex-mini-latest → 404 fix 2026-06-30) | production | **no** |

## Server — local operator and CLI workers

| Var | Default | Read at | Purpose | Class | Example? |
|---|---|---|---|---|---|
| BLOB_MODE | local | server/deployment.py; server/assistant_api/bootstrap.py; server/assistant_api/http.py | `local` = keyless SQLite; `hosted` = Supabase/Postgres auth + entitlement; `self_hosted` = owner-token SQLite | production | yes |
| BLOB_SELF_HOSTED_TOKEN | "" (invalid) | server/deployment.py; server/assistant_api/http.py | Required secret in `self_hosted`; minimum 32 characters; bearer for HTTP/WebSocket callers | production | yes |
| BLOB_ALLOWED_ROOTS | "" (fail closed) | server/workers/config.py | Comma/newline-separated absolute worker roots; broad and credential/config trees rejected | production | yes |
| BLOB_DEFAULT_WORKER | codex | same | Default worker shown by status/config | production | yes |
| BLOB_DEFAULT_WORKER_MODE | inspect | same | Default parsed access mode | production | yes |
| BLOB_REQUIRE_APPROVAL_FOR_WRITES | true | same | Require explicit edit approval | production | yes |
| BLOB_REQUIRE_APPROVAL_FOR_EXECUTION | true | same | Require distinct execute approval | production | yes |
| BLOB_WORKER_TIMEOUT_SECONDS | 1800 | same | Per-process timeout | production | yes |
| BLOB_WORKER_OUTPUT_LIMIT | 50000 | same | Redacted stdout/stderr persistence limit | production | yes |
| BLOB_CODEX_COMMAND | codex | same | Codex CLI executable/prefix parsed with `shlex`, launched without a shell | production | yes |
| BLOB_CLAUDE_COMMAND | claude | same | Claude CLI executable/prefix parsed with `shlex`, launched without a shell | production | yes |
| BLOB_CLAUDE_MAX_TURNS | 12 | same | Headless Claude turn bound | production | yes |
| BLOB_OLLAMA_WORKER_COMMAND | "" | same | Optional explicit Ollama worker wrapper; otherwise `ollama run` is used | experimental | yes |
| BLOB_OLLAMA_WORKER_MODEL | "" | same | Ollama CLI inspect-worker model; empty means unavailable | experimental | yes |

## Server — API surface

| Var | Default | Read at | Purpose | Class | Example? |
|---|---|---|---|---|---|
| ASSISTANT_API_HOST | 127.0.0.1 | http.py:711 | Bind host | production | yes |
| ASSISTANT_API_PORT | 8000 | http.py:714 | Bind port | production | yes |
| PORT | (fallback for above) | http.py:715 | Container port (Fly 8080) | production | n/a |
| ASSISTANT_ALLOWED_ORIGINS | * | server/assistant_api/security.py:57 | CORS + WS origins; fly.toml locks to blob.lifbom.com, api.ponchii.com | production | yes |
| ASSISTANT_RATE_LIMIT_PER_MINUTE | 120 | security.py:43 | Per-client rate limit | production | yes |
| ASSISTANT_REQUIRE_INTERNAL_API_HEADER | false | security.py:48 | Require header on non-public paths (/health and /v1/sessions stay public) | production | yes |
| ASSISTANT_INTERNAL_API_HEADER | x-blob-internal | security.py:52 | Header name | production | yes |
| ASSISTANT_INTERNAL_API_TOKEN | "" | security.py:56 | Header value | production | yes |

## Server — storage, identity, logging

| Var | Default | Read at | Purpose | Class | Example? |
|---|---|---|---|---|---|
| ASSISTANT_DB_PATH | data/assistant.sqlite3 | server/storage/database.py:240 | SQLite file | production | yes |
| ASSISTANT_DISABLE_MEMORY | "" | bootstrap.py:126 | Skip local repositories | dev | yes |
| ASSISTANT_LOCAL_USER_ID | local-terminal | bootstrap.py:131 | Local single-user id | dev | yes |
| ASSISTANT_LOCAL_DISPLAY_NAME | Local Terminal | bootstrap.py:135 | Display name | dev | yes |
| ASSISTANT_CHAT_LOG | 1 | server/assistant_api/chat_logs.py:21 | JSONL chat logging toggle | dev | **no** |
| ASSISTANT_CHAT_LOG_DIR | logs/chats | chat_logs.py:26 | Log dir | dev | **no** |
| ASSISTANT_TERMINAL_IDLE_NUDGE_SECONDS | 45 (min 10) | server/assistant_api/terminal.py:312 | Terminal idle nudges | dev | **no** |
| BLOB_ENCRYPTION_KEY | "" (loud failure if needed) | server/auth/encryption.py:38 | Fernet master key for connector credentials (PBKDF2 + per-credential salt) | production | yes |
| BLOB_DEV | "" | runtime.py (~:4031) | In-reply brain-failure surfacing | dev | **no** |
| BLOB_SCHEDULER_TICK_SECONDS | 30 (non-positive/unparseable → 30) | server/assistant_api/scheduler.py | API scheduler poll interval in seconds | production | yes |
| BLOB_SCHEDULER_CATCHUP_MAX | 6h (accepts numeric seconds or s/m/h suffix) | server/assistant_api/scheduler.py | Maximum lateness that still fires; older occurrences become missed notices | production | yes |

## Server — autopilot

| Var | Default | Read at | Purpose | Class | Example? |
|---|---|---|---|---|---|
| BLOB_AUTOPILOT_OWNER_USER_ID | "" (`ASSISTANT_OPERATOR_USER_ID` fallback) | runtime.py:5447 | User id allowed to grant/revoke standing autopilot permissions | experimental | yes |
| BLOB_AUTOPILOT_CODEX_CMD | `codex exec --sandbox workspace-write` | server/autopilot/executor.py:86 | Delegate command for guarded autopilot execution | experimental | yes |
| BLOB_AUTOPILOT_CHECK_CMD | repo `.venv/bin/python -m unittest discover -s tests`, else `python3 -m unittest discover -s tests` | server/autopilot/executor.py:93 | Validation command that must pass before autopilot commits | experimental | yes |
| BLOB_AUTOPILOT_REVIEW | required (`off` disables; unknown values → required) | server/autopilot/executor.py | Require an online reviewer before autopilot commits, or explicitly disable the pass | experimental | yes |
| BLOB_AUTOPILOT_MAX_CYCLES | 1 (non-positive/unparseable → 1) | runtime.py `autopilot_max_cycles` | How many task cycles one autopilot session runs before stopping; loop→executor wiring means each cycle actually delegates→validates→commits. Only takes effect when `BLOB_AUTOPILOT_CODEX_CMD` is set (executor attached). | experimental | no |

## Server — connectors / auth / hosted

| Var | Default | Read at | Purpose | Class | Example? |
|---|---|---|---|---|---|
| ELEVENLABS_API_KEY | "" | server/connectors/elevenlabs.py:51 | Server-owned TTS | production | yes |
| ELEVENLABS_VOICE_ID | "" | elevenlabs.py:56 | Blob voice | production | yes |
| ELEVENLABS_MODEL_ID | eleven_multilingual_v2 | elevenlabs.py:64 | TTS model | production | yes |
| ELEVENLABS_OUTPUT_FORMAT | mp3_44100_128 | elevenlabs.py:74 | Audio format | production | yes |
| ELEVENLABS_ROBOT_FILTER | "" | server/connectors/audio_effects.py:27 | Optional ffmpeg robot filter (graceful fallback) | experimental | yes |
| ELEVENLABS_ROBOT_FILTER_CHAIN | built-in chain | audio_effects.py:56 | Filter override | experimental | yes |
| BRAVE_SEARCH_API_KEY | "" | server/connectors/web_search.py:57 | web_search connector | production | yes |
| GOOGLE_CALENDAR_ACCESS_TOKEN | "" | server/connectors/calendar.py:70 | TEMP calendar auth — checklist M5 wants stored-account auth instead | experimental | no |
| SUPABASE_URL | none | bootstrap.py:157; http.py:678 | Hosted auth base | production | yes |
| SUPABASE_PUBLISHABLE_KEY | none | bootstrap.py:159 | Client key | production | yes |
| SUPABASE_ANON_KEY | none | bootstrap.py:160 | Legacy fallback key | production (legacy) | yes |
| DATABASE_URL | none | server/storage/postgres.py:14 | Postgres DSN (server-only) | production | yes |
| SUPABASE_PROJECT_REF / SUPABASE_ACCESS_TOKEN / SUPABASE_DB_PASSWORD | none | server/assistant_api/doctor.py:15-24 (checks only) | Hosted migration push readiness | ops-only | .env.supabase.example |
| SUPABASE_SERVICE_ROLE_KEY | none | apps/web/src/app/api/account/delete/route.ts ONLY | Web account-delete admin route; no Python reader | production (web) | yes |

## Scripts

| Var | Default | Read at | Purpose |
|---|---|---|---|
| OLLAMA_BIN | ~/.local/bin/ollama | scripts/ollama-cpu.sh | Ollama binary path |
| CUDA_VISIBLE_DEVICES | set to "" by the script | scripts/ollama-cpu.sh | Force CPU mode (broken-CUDA workaround) |

## Mobile (EXPO_PUBLIC_*, baked at build time for EAS profiles)

| Var | Default | Read at | Purpose | Example? |
|---|---|---|---|---|
| EXPO_PUBLIC_BLOB_API_URL | http://127.0.0.1:8000 | useBlobLiveSession.ts:34 | Server URL; eas.json preview/production bake https://api.ponchii.com | yes |
| EXPO_PUBLIC_BLOB_IDLE_NUDGE_MS | 45000 (min 10000) | useBlobSession.ts | Idle nudge timing (0/absent-safe) | yes |
| EXPO_PUBLIC_BLOB_FACE_RENDERER | rive | BlobFaceSurface/metro.config.js | `none` swaps in a Rive shim | yes |
| EXPO_PUBLIC_BLOB_FACE_FALLBACK | blank | BlobFaceSurface.tsx | `mascot` shows the one approved static image when Rive is off/missing/fails; blank until that asset is approved and checked in (added 2026-07-07) | yes |
| EXPO_PUBLIC_BLOB_RIVE_URL / _ARTBOARD / _STATE_MACHINE | "" / Blob / BlobFace | BlobRiveFace.tsx | Rive asset + contract | yes |
| EXPO_PUBLIC_SUPABASE_URL / _PUBLISHABLE_KEY / _ANON_KEY | none | lib/supabase.ts | Mobile auth | yes (not ANON) |

## Web (NEXT_PUBLIC_*) and Desktop

| Var | Default | Read at | Purpose |
|---|---|---|---|
| NEXT_PUBLIC_SUPABASE_URL / _PUBLISHABLE_KEY / _ANON_KEY | none | apps/web/src/lib/auth.ts | Web auth |
| NEXT_PUBLIC_BLOB_RIVE_URL / _ARTBOARD / _STATE_MACHINE | none/Blob/BlobFace | components/blob-face.tsx | Idle web face |
| NEXT_PUBLIC_STRIPE_BILLING_PORTAL_URL | none | components/blob-web-app.tsx | Billing link |
| VITE_BLOB_RIVE_URL | /blob.riv | apps/desktop/src/App.tsx | Desktop face asset |
| BLOB_API_URL | http://127.0.0.1:8000 | apps/desktop/electron/main.ts:6 | Desktop → server |
| BLOB_DESKTOP_DEV_SERVER_URL | none | electron/main.ts | Dev renderer URL |
