# Local Development

Last checked: 2026-07-10

The full "run Blob on your machine, tune its brain, and talk to the live API"
guide. This is the deep companion to the root `README.md` quick start. For the
canonical agent rules and the repository map, read `AGENTS.md` first; for
one-line command recipes, see `docs/CODEX_COMMANDS.md`.

## Prerequisites

- Python 3.12+
- Node 22 (only for the mobile, desktop, and web clients)
- SQLite (bundled with Python)
- Optional: Ollama, an OpenAI key, ElevenLabs, or Supabase — all optional; the
  local path runs with zero external keys.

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
- Supabase: only for email OTP, hosted sessions, and hosted migrations.
- Brave Search: only when the `web_search` connector should actually search.

Copy `.env.example` (or `server/.env.example`) to the repository root as `.env`;
the server auto-loads root `.env` on startup and does not read `server/.env`.
Full variable reference lives in `.env.example`.

## Reasoning Providers (Blob's brain)

Blob's brain is a replaceable reasoning adapter. Selection order:

1. **Local Ollama** (preferred default): set `OLLAMA_MODEL` (e.g. `qwen3:4b`,
   `llama3.2:3b`).
2. **Hosted OpenAI**: set `OPENAI_API_KEY`; optional `ASSISTANT_MODEL`.
3. **Offline**: deterministic local adapter when nothing else is configured.

Inside the terminal, `/status` shows the active brain and face state; `/mode`
prints the longer routing summary.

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

- **Deploy the API to Fly.io** (`api.ponchii.com`): `docs/dev/deploy-fly.md`.
- **Supabase config and hosted migration push**: `docs/services/supabase.md`
  and the DB Push recipe in `docs/CODEX_COMMANDS.md`. Copy
  `.env.supabase.example` to `.env.supabase` (uncommitted). Hosted DB push is a
  deliberate operation — run `python3 -m server.assistant_api.doctor` first.
</content>
</invoke>
