# Local Development

Last checked: 2026-07-20

The full "run Blob on your machine, tune its brain, and talk to the live API"
guide. This is the deep companion to the root `README.md` quick start. For the
canonical agent rules and the repository map, read `AGENTS.md` first; for
one-line command recipes, see `docs/CODEX_COMMANDS.md`.

## Prerequisites

- Python 3.12+
- Node 22 (only for the mobile, desktop, and web clients)
- SQLite (bundled with Python)
- Optional brain: Ollama, an OpenAI key, or an Anthropic key.
- Optional workers: authenticated Codex CLI, Claude Code CLI, or a local
  Ollama coding model. The local path runs without any of them.
- Optional hosted/services: ElevenLabs or Supabase.

## Choose A Deployment Profile

The same server supports three explicit profiles:

- `local`: this computer, one SQLite user, loopback-first and zero-key.
- `hosted`: the Supabase/Postgres cloud API used by the mobile app.
- `self_hosted`: an owner server using SQLite and a required bearer token.

See `docs/architecture/deployment-profiles.md` for exact configuration,
security posture, owner billing bypass, and the current no-sync limitation.

## Install And Run

```bash
python3 -m pip install -e .          # editable install (adds the Postgres runtime dep)
python3 -m server.assistant_api.doctor   # report posture without printing secrets
python3 -m server.storage            # initialize the local SQLite database
python3 -m server.assistant_api      # terminal chat — type `blob` to wake it
python3 -m server.assistant_api.http # FastAPI live-session API on 127.0.0.1:8000
python3 -m unittest discover -s tests    # backend test suite
```

Using the project virtualenv:

```bash
. .venv/bin/activate
python -m server.assistant_api.doctor
python -m server.assistant_api
```

Console scripts after the editable install: `assistant-doctor`,
`assistant-server`, `assistant-api`.

Root validation scripts (`npm run doctor`, `npm run server:test`,
`npm run check`) are in `AGENTS.md` and `docs/CODEX_COMMANDS.md`.

### Key policy (zero-key by default)

The local server path stays zero-key:

- Terminal/API server: no external key required.
- Local memory and notes: SQLite only.
- Offline reasoning: no key, intentionally limited.
- Ollama: set `OLLAMA_MODEL`; no app API key required.
- OpenAI: set `OPENAI_API_KEY` only for hosted reasoning.
- Anthropic: set `ANTHROPIC_API_KEY` only for hosted reasoning.
- Supabase: only for email OTP, hosted sessions, and hosted migrations.
- Brave Search: only when the `web_search` connector should actually search.

Copy `.env.example` (or `server/.env.example`) to the repository root as `.env`;
the server auto-loads root `.env` on startup and does not read `server/.env`.
Full variable reference lives in `.env.example`.

For the private posture, keep these fundamentals:

```bash
export BLOB_MODE=local
export ASSISTANT_API_HOST=127.0.0.1
export ASSISTANT_DB_PATH=data/assistant.sqlite3
export BLOB_ALLOWED_ROOTS=/home/you/code
```

For a remote owner server, use `BLOB_MODE=self_hosted`, configure a random
`BLOB_SELF_HOSTED_TOKEN` of at least 32 characters, and put the API behind TLS.
Do not expose unauthenticated `local` mode to a network.

`BLOB_ALLOWED_ROOTS` must contain deliberate absolute project roots. Empty
fails closed. Blob rejects `/`, the entire home directory, broad system roots,
and credential/config trees. Comma-separate multiple roots.

## Reasoning Providers (Blob's brain)

Blob's brain is a replaceable reasoning adapter. Prefer explicit selection:

```bash
export BLOB_BRAIN_PROVIDER=ollama # offline, ollama, openai, or anthropic
```

An explicitly selected provider must have its required configuration. Blob
fails clearly instead of silently switching to another paid provider. When
`BLOB_BRAIN_PROVIDER` is empty, the compatible selection order is:

1. **Local Ollama** (preferred default): set `OLLAMA_MODEL` (e.g. `qwen3:4b`,
   `llama3.2:3b`).
2. **Hosted OpenAI**: set `OPENAI_API_KEY`; optional `ASSISTANT_MODEL`.
3. **Hosted Anthropic**: set `ANTHROPIC_API_KEY`; optional `ANTHROPIC_MODEL`.
4. **Offline**: deterministic local adapter when nothing else is configured.

Inside the terminal, `/brain` and `/brain status` report the active and
configured provider. `/brain anthropic` gives the required env change and says
restart is required; it does not fake a runtime hot-swap. `/status` shows the
brain and face state; `/mode` prints the longer routing summary.

### Ollama

```bash
ollama serve
ollama pull llama3.2:3b
export OLLAMA_MODEL="llama3.2:3b"
python3 -m server.assistant_api
```

On a machine where the GPU driver path is not ready, run Ollama on CPU:

```bash
CUDA_VISIBLE_DEVICES=-1 OLLAMA_LLM_LIBRARY=cpu \
  OLLAMA_HOST=127.0.0.1:11434 \
  OLLAMA_MODELS="$HOME/.ollama/models" \
  ollama serve
```

Tune local response speed and variety:

```bash
export OLLAMA_NUM_PREDICT=120
export OLLAMA_TEMPERATURE=0.9
export OLLAMA_REPEAT_PENALTY=1.3
export OLLAMA_TOP_P=0.92
```

Direct Ollama Cloud reasoning models (e.g. `gpt-oss:120b`) need a larger output
budget because they may spend tokens thinking before final speech:

```bash
export OLLAMA_MODEL="gpt-oss:120b"
export OLLAMA_BASE_URL="https://ollama.com"
export OLLAMA_API_KEY="..."
export OLLAMA_NUM_PREDICT=512
```

Point at a non-default Ollama host with `OLLAMA_BASE_URL`.

### Hosted OpenAI

```bash
export OPENAI_API_KEY="..."
export ASSISTANT_MODEL="gpt-5.4-mini"
python3 -m server.assistant_api
```

The personality prompt is built from
`server/assistant_api/personality.py`, with design notes in
`docs/personality/`. The model is only a reasoning adapter; Blob still owns
identity, policy, connectors, approvals, and final response shape.

### Hosted Anthropic

```bash
export BLOB_BRAIN_PROVIDER=anthropic
export ANTHROPIC_API_KEY="..."
export ANTHROPIC_MODEL="claude-sonnet-5" # optional code default
python3 -m server.assistant_api
```

The adapter uses Anthropic's Messages API, puts Blob's complete system
instructions in the top-level `system` field, and converts conversation roles.
Personality, memory, policy, permissions, connectors, workers, and the final
response remain server-owned.

## Local CLI Workers

Workers receive one bounded task and return process evidence. They are not the
brain and are not connectors. Full boundaries and failure modes are in
`docs/architecture/local-operator.md` and `docs/services/cli-workers.md`.

### Install And Authenticate Codex

Current official Linux/macOS install and login:

```bash
curl -fsSL https://chatgpt.com/codex/install.sh | sh
codex login
codex login status
```

Blob inherits Codex's normal machine login for the subprocess. It never copies
Codex authentication files, access tokens, or API keys into SQLite. Use
`codex login`; worker subprocesses deliberately strip API-key environment
variables and rely on the CLI's normal stored login.

### Install And Authenticate Claude Code

Current official Linux/macOS/WSL install and login:

```bash
curl -fsSL https://claude.ai/install.sh | bash
claude auth login
claude auth status --text
```

Running `claude` and following the browser prompt is also supported. Blob
discards auth-status output and stores only readiness, never the account
identity or credentials. Worker subprocesses rely on the stored CLI login and
do not inherit Anthropic API-key variables.

### Optional Ollama Coding Worker

This is separate from `OLLAMA_MODEL`, which selects Blob's brain:

```bash
ollama pull your-coding-model
export BLOB_OLLAMA_WORKER_MODEL=your-coding-model
```

The Ollama worker is inspect-only. Plain model output is never reported as a
file edit. A trusted wrapper can instead be configured through
`BLOB_OLLAMA_WORKER_COMMAND`; arguments are still executed without a shell.

### Configure And Use Workers

```bash
export BLOB_MODE=local
export BLOB_ALLOWED_ROOTS=/home/you/code,/home/you/job
export BLOB_DEFAULT_WORKER=codex
export BLOB_REQUIRE_APPROVAL_FOR_WRITES=1
export BLOB_REQUIRE_APPROVAL_FOR_EXECUTION=1
export BLOB_WORKER_TIMEOUT_SECONDS=1800
export BLOB_WORKER_OUTPUT_LIMIT=50000
```

Wake Blob, then use:

```text
/workers
/worker status
/worker codex inspect /home/you/code/project explain the architecture
/worker claude inspect /home/you/code/project review the design
/worker codex edit /home/you/code/project implement the approved task
/worker runs
/worker run <id>
```

Inspect starts immediately under read-only/plan restrictions. Edit returns a
pending approval that names the worker, mode, path, task, and timeout; the CLI
does not start until `/approve <id>`. Edit also requires a clean Git working
tree whose root is the exact approved directory. Workspaces with symlinks that
escape that directory are blocked. Execute requests are approval-gated but then blocked in this first slice
because no generic natural-language command allowlist is safe enough yet.

Every attempted run records status, timestamps, safe command display, exit
code, summary, changed files, bounded/redacted output, and error evidence in
SQLite. Missing executables, missing authentication, timeouts, and non-zero
exits are never reported as completed.

### Diagnose Workers

```bash
python3 -m server.assistant_api.doctor
codex login status
claude auth status --text
ollama list
```

`/workers` distinguishes installed/authenticated, installed/not authenticated,
missing executables, and optional Ollama configuration. If roots are empty or
invalid, it says all worker requests fail closed.

## Voice

Blob's mobile/API voice uses server-owned ElevenLabs when configured (full
reference: `docs/services/elevenlabs.md`):

```bash
export ELEVENLABS_API_KEY="..."
export ELEVENLABS_VOICE_ID="..."
```

For a more roboty Blob, install `ffmpeg` on the server and enable the optional
post-TTS filter:

```bash
export ELEVENLABS_ROBOT_FILTER=1
```

A keyless local TTS path (piper) is also available; see `BLOB_TTS_PROVIDER` and
`BLOB_LOCAL_TTS_MODEL` in `.env.example` and `docs/services/local-tts.md`.

## Terminal Behavior

The terminal renders one Blob reply at a time: pixel face above, latest Blob
speech centered, input prompt below. Sent user text is cleared after submit, and
the view uses a locked alternate terminal screen while Blob runs. While awake,
Blob can speak first after quiet time; sleeping and knocked-out Blob stay quiet.

```bash
export ASSISTANT_TERMINAL_IDLE_NUDGE_SECONDS=45   # tune the quiet-time nudge
export ASSISTANT_CHAT_LOG=0                        # disable JSONL debug transcripts
```

Terminal runs and the HTTP chat routes write local JSONL debug transcripts to
`logs/chats/` (gitignored).

Full terminal command list (wake with `blob`, then `/status`, `/connectors`,
`/task ...`, `/codex ...`, `memory`, `notes ...`, and more) lives in
`AGENTS.md`.

## Memory

Blob memory is distilled server state, not a raw transcript dump. The terminal
runtime uses the local SQLite `memory_items` table by default under
`ASSISTANT_DB_PATH`, with `local-terminal` as the default user id.

```bash
export ASSISTANT_DISABLE_MEMORY=1              # force in-process memory only
export ASSISTANT_LOCAL_USER_ID=someone-else    # use a different memory owner
```

## Live API

The mobile direction is a continuous live session, not one-message chat. The
FastAPI server (`server/assistant_api/http.py`) exposes:

```text
GET  /health
POST /v1/sessions
GET  /v1/components
GET  /v1/task
GET  /v1/connectors
POST /v1/message
POST /v1/audio/message
GET  /v1/work/{run_id}
WS   /v1/sessions/{session_id}/stream
```

Run the API for a physical phone on the same Wi-Fi:

```bash
ASSISTANT_API_HOST=0.0.0.0 python3 -m server.assistant_api.http
```

### WebSocket events

Create a session, connect the WebSocket, and send events:

```json
{ "type": "session.wake" }
{ "type": "assistant.speech.started" }
{ "type": "audio.chunk", "payload": { "pcm": "..." } }
{ "type": "transcript.partial", "payload": { "text": "yeah", "duration_ms": 300 } }
{ "type": "transcript.final", "payload": { "text": "help me plan today" } }
{ "type": "assistant.speech.ended" }
{ "type": "session.sleep" }
```

While Blob is awake, the server reports `mic_open: true` and emits
`listening.started`. When Blob sleeps, it emits `listening.stopped` with
`mic_open: false`. The stream supports natural overlap while Blob speaks:
backchannels like `yeah` keep Blob talking, possible interruptions emit
`assistant.speech.duck`, and clear interruptions emit `assistant.speech.cancel`.
Only real final user turns are routed into the reasoning runtime. Audio chunks
are accepted, but speech-to-text is optional (`BLOB_LOCAL_STT_MODEL`).

The response contract every route returns (`face_state`, `caption`, `speech`,
optional `content`/`blocks`/Rive controls) is documented in `AGENTS.md`.

### Background work runs

For the two-lane loop, work-shaped chat turns can start a background run. The
chat route returns Blob's quick acknowledgement plus `work_run`, then the client
polls `GET /v1/work/{run_id}` for queued/running/succeeded events and the final
assistant response. Mobile uses that to let Blob speak while the real work
continues.

## Clients

- **Mobile** (`apps/mobile`, Expo/React Native): setup, Rive dev builds, and EAS
  in `docs/dev/mobile-rive-dev-build.md`.
- **Web** (`apps/web`, Next.js SPA, pnpm): `pnpm --dir apps/web dev` /
  `build`; account/product surface rules in `apps/web/README.md`.
- **Desktop** (`apps/desktop`, Electron/Vite overlay): `npm run desktop:dev` /
  `desktop:typecheck` / `desktop:build`; direction in `apps/desktop/README.md`
  and `docs/dev/desktop-install.md`. Runs against `BLOB_API_URL`
  (default `http://127.0.0.1:8000`).

## Hosted And Migrations

- **Deploy the API to Fly.io** (`api.blob.lifbom.com`): `docs/dev/deploy-fly.md`.
- **Supabase config and hosted migration push**: `docs/services/supabase.md`
  and the DB Push recipe in `docs/CODEX_COMMANDS.md`. Copy
  `.env.supabase.example` to `.env.supabase` (uncommitted). Hosted DB push is a
  deliberate operation — run `python3 -m server.assistant_api.doctor` first.
</content>
</invoke>
