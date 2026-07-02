# Assistant Server

This is a server-first assistant operator prototype. It is not a wrapper around an AI agent. The server owns conversation state, wake/sleep behavior, face status, activity, approvals, service connections, and future tool execution. User interfaces should be thin clients that render server responses.

The first runnable surface is a terminal chat:

```bash
python3 -m server.assistant_api
```

The assistant starts asleep. Type `blob` to wake it.

The first API surface is a FastAPI live-session server:

```bash
python3 -m server.assistant_api.http
```

It exposes health, session creation, and a WebSocket stream for continuous
wake/listen/sleep conversations.

## Why Python

This project is starting in Python because the early product is mostly server orchestration:

- conversation state
- face-state decisions
- voice and text message handling
- approvals and audit trails
- reasoning adapter and tool routing
- future FastAPI endpoints
- future workers for background jobs

Rust or .NET can still be added later for narrow services if they earn their place, but the core server starts as a Python modular monolith.

## Project Shape

```text
apps/
  mobile/          React Native app
  web/             Next.js SPA account/product surface
  desktop/         Planned React/Vite/Electron local desktop shell
server/
  assistant_api/   Session, runtime, terminal, future HTTP/websocket API boundary
  reasoning/       Replaceable reasoning and speech adapter boundary
  storage/         Minimal SQLite persistence boundary
  ui/              Minimal client-renderable UI primitives
  auth/            Future user/session/device auth
  billing/         Future Stripe and entitlement logic
  connectors/      External service integration boundary
  realtime/        Future streaming and presence boundary
  workers/         Future queue consumers and background jobs
  workflows/       Future durable approval/tool workflows
docs/
  product/       Product behavior and UX notes
  architecture/  Server architecture notes
infra/           Future deployment and observability definitions
native/          Future Rust/native modules if they earn their place
tests/
  test_*.py      Backend behavior tests
```

`server/` contains the canonical server code. There is no legacy compatibility
package.

`apps/desktop/` is the local desktop shell. The direction is one React + Vite +
Electron app with OS-specific adapters, starting on Linux but keeping Windows
and macOS portable. Its default UI is a transparent always-on-top Blob face, not
a dashboard.

## Development

Install the package in editable mode to include the Postgres runtime dependency:

```bash
python3 -m pip install -e .
python3 -m server.assistant_api.doctor
python3 -m server.assistant_api
python3 -m server.assistant_api.http
python3 -m unittest discover -s tests
```

If you are using the project virtualenv:

```bash
. .venv/bin/activate
python -m server.storage
python -m server.assistant_api.doctor
python -m server.assistant_api
python -m server.assistant_api.http
```

That path runs locally without any external keys. The API listens on
`http://127.0.0.1:8000` by default.

Server env examples live at both `.env.example` and `server/.env.example`.
Copy either one to the repository root as `.env`; the server auto-loads root
`.env` on startup and does not read `server/.env`.

Root validation scripts:

```bash
npm run doctor
npm run server:test
npm run check
```

`npm run check` runs the server test suite, mobile typecheck, and web
typecheck when frontend dependencies are installed.

Mobile setup, Rive development builds, EAS, and new-computer troubleshooting
live in `docs/dev/mobile-rive-dev-build.md`.

Run the web SPA:

```bash
pnpm --dir apps/web dev
```

Build the web SPA:

```bash
pnpm --dir apps/web build
```

Run/check the desktop shell:

```bash
npm run desktop:dev
npm run desktop:typecheck
npm run desktop:build
```

The Electron shell is a transparent always-on-top Blob face overlay. It reads
the local API through `BLOB_API_URL`, defaulting to `http://127.0.0.1:8000`.
Run Electron against a started renderer with:

```bash
BLOB_DESKTOP_DEV_SERVER_URL=http://127.0.0.1:5174 npm --workspace apps/desktop run electron
```

Future public desktop install target:

```bash
curl -fsSL https://<blob-site>/install.sh | sh
```

Windows should use:

```powershell
irm https://<blob-site>/install.ps1 | iex
```

Initialize the local SQLite database:

```bash
python3 -m server.storage
```

Supabase migrations live in `supabase/migrations/`; use `supabase db reset`
when working with the Supabase CLI.

To push migrations to a hosted project, copy `.env.supabase.example` to
`.env.supabase` in the repository root. The smallest path is a real hosted
`DATABASE_URL`, then:

```bash
set -a
. ./.env.supabase
set +a
npx --yes supabase db push --db-url "$DATABASE_URL" --dry-run
npx --yes supabase db push --db-url "$DATABASE_URL"
```

The linked-project path uses the Supabase CLI profile or
`SUPABASE_ACCESS_TOKEN`, plus `SUPABASE_PROJECT_REF` and
`SUPABASE_DB_PASSWORD`:

```bash
set -a
. ./.env.supabase
set +a
npx --yes supabase link --project-ref "$SUPABASE_PROJECT_REF" --password "$SUPABASE_DB_PASSWORD"
npx --yes supabase db push
```

`supabase db push` is a hosted DB change. Run `python3 -m
server.assistant_api.doctor` first; it will report whether the Supabase CLI and
push variables are present without showing their values.

For the console command:

```bash
assistant-doctor
assistant-server
assistant-api
```

## Key Policy

The local server path should stay zero-key by default:

- Terminal/API server: no external key required.
- Local memory and notes: SQLite only, no external key required.
- Offline reasoning: no model key required, but it is intentionally limited.
- Ollama reasoning: set `OLLAMA_MODEL`; no app API key required.
- OpenAI reasoning: set `OPENAI_API_KEY` only if you want hosted reasoning.
- Supabase auth/hosted DB: only needed for email OTP, hosted sessions, and hosted migrations.
- Brave Search: only needed when the `web_search` connector should actually search.

Use the doctor command to see the current server posture without printing secret
values:

```bash
python3 -m server.assistant_api.doctor
```

## Live API

The mobile direction is a continuous live session, not one-message chat.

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

Create a session, then connect the WebSocket and send events:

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
`listening.started`. When Blob sleeps, the server emits `listening.stopped` with
`mic_open: false`. Audio chunks are accepted by the stream, but speech-to-text is
not configured yet.

The stream supports natural overlap while Blob speaks. Backchannels like
`yeah` keep Blob talking, possible interruptions emit `assistant.speech.duck`,
and clear interruptions emit `assistant.speech.cancel`. Only real final user
turns are routed into the reasoning runtime.

The current task capsule is available at `GET /v1/task`. Temporary
client-renderable components, including `task.current` when a task exists, are
available at `GET /v1/components`.

For the two-lane MVP loop, work-shaped chat turns can start a background run.
The chat route immediately returns Blob's quick acknowledgement plus `work_run`,
then the client polls `GET /v1/work/{run_id}` for queued/running/succeeded
events and the final assistant response. The mobile app uses that to let Blob
speak while the real work continues.

## Reasoning Setup

The terminal can discuss ideas in two modes:

- Offline mode: no setup required. It uses a local deterministic discussion provider.
- Local Ollama mode: set `OLLAMA_MODEL` and run the same command.
- Hosted reasoning mode: set `OPENAI_API_KEY` and run the same command.

Blob checks `OLLAMA_MODEL` first. If it is set, the server uses Ollama as
Blob's local reasoning brain. If it is not set and `OPENAI_API_KEY` is set, the
server uses the OpenAI Responses adapter. If neither is configured, Blob falls
back to the deterministic offline provider.

Inside the terminal, `/status` shows the current face state and active brain.
`/mode` prints the longer routing summary, including whether memory is durable
for the local runtime or only in-process.

The terminal renders one Blob reply at a time: pixel face above, latest Blob
speech/content centered, and the input prompt below. Sent user text is cleared
from the screen after submit, and the view uses a locked alternate terminal
screen while Blob runs. While Blob is awake, it can also speak first after quiet
time; sleeping and knocked-out Blob stay quiet. Tune that with:

```bash
export ASSISTANT_TERMINAL_IDLE_NUDGE_SECONDS=45
```

Terminal runs and the HTTP chat routes (`/v1/message`, `/v1/audio/message`,
`/v1/nudge`) write local JSONL debug transcripts to `logs/chats/`. The folder is
gitignored. Disable logging with:

```bash
export ASSISTANT_CHAT_LOG=0
```

Ollama setup:

```bash
ollama serve
ollama pull llama3.2:3b
export OLLAMA_MODEL="llama3.2:3b"
python3 -m server.assistant_api
```

On this Ubuntu dev machine, Ollama is currently installed user-local and should
run on CPU until the NVIDIA driver path is fixed:

```bash
CUDA_VISIBLE_DEVICES=-1 OLLAMA_LLM_LIBRARY=cpu \
  OLLAMA_HOST=127.0.0.1:11434 \
  OLLAMA_MODELS=/home/user/.ollama/models \
  ollama serve
```

For local response speed/variety, tune:

```bash
export OLLAMA_NUM_PREDICT=120
export OLLAMA_TEMPERATURE=0.9
export OLLAMA_REPEAT_PENALTY=1.3
export OLLAMA_TOP_P=0.92
```

Direct Ollama Cloud models such as `gpt-oss:120b` need a larger output budget
because reasoning models may spend tokens before producing final speech:

```bash
export OLLAMA_MODEL="gpt-oss:120b"
export OLLAMA_BASE_URL="https://ollama.com"
export OLLAMA_API_KEY="..."
export OLLAMA_NUM_PREDICT=512
```

If Ollama runs somewhere else:

```bash
export OLLAMA_BASE_URL="http://localhost:11434"
```

```bash
export OPENAI_API_KEY="..."
export ASSISTANT_MODEL="gpt-5.4-mini"
python3 -m server.assistant_api
```

Blob's mobile/API voice uses server-owned ElevenLabs when configured:

```bash
export ELEVENLABS_API_KEY="..."
export ELEVENLABS_VOICE_ID="..."
```

For a more roboty Blob, install `ffmpeg` on the server and enable optional
post-TTS filtering:

```bash
export ELEVENLABS_ROBOT_FILTER=1
```

The personality prompt is built from `server/assistant_api/personality.py`, with
design notes in `docs/personality/`. The model is a replaceable reasoning
adapter; Blob still owns identity, policy, connectors, approvals, and final
response shape.

## Current Contract

Every assistant response includes:

- `face_state`: what face a UI should render
- `caption`: a short status label
- `speech`: the assistant response text
- `user_id`: optional authenticated user id
- `session_id`: optional assistant session id

The terminal is only the first client. Future mobile, web, or voice clients should consume the same server-owned response contract.

## Interaction Rule

Blob is conversation-first. Components mostly show read-only information:
status, results, drafts, notes, activity, or connector state. The user edits or
acts by talking or typing to Blob.

The main button exception is external service connection. Blob must not use a
user-owned external service until the user clicks that service's Connect button
and the server records it as connected. Blob-owned features such as local memory
and notes can work through conversation without a connector button.

## Memory

Blob memory is distilled server state, not a raw transcript dump. The first
memory slice stores compact preferences, routines, decisions, connector facts,
and notes, then retrieves only relevant lines into the model prompt.

Terminal commands:

```text
remember preference: User dislikes repeated wording.
remember note: Notes should be the first connector after calendar.
memory
memory search wording
forget memory wording
```

The terminal runtime uses the local SQLite `memory_items` table by default under
`ASSISTANT_DB_PATH`, with `local-terminal` as the default local user id. Set
`ASSISTANT_DISABLE_MEMORY=1` to force in-process memory only, or
`ASSISTANT_LOCAL_USER_ID` to use a different local memory owner.

## Notes Connector

Notes are the first concrete low-risk connector. They are backed by Blob memory
inside the runtime, so quick notes can be captured and retrieved through the
same small memory brief instead of becoming raw transcript history.

Terminal commands:

```text
notes
notes create roadmap: memory first, mobile second
notes search roadmap
notes append roadmap: calendar after notes
notes update roadmap: memory and notes first
/connector notes
```

## Task Capsules

Task capsules are the first local operator/autonomy surface. They hold one
current objective with scope, status, next action, blocker, budget, and a short
run log so Blob or a future coding worker can resume without rebuilding the
whole conversation.

Terminal commands:

```text
/task
/task start Build the operator loop.
/task scope server task capsule and terminal commands
/task next add API task status after terminal works
/task budget one hour
/task blocker needs product decision
/task unblock
/task log Added storage and tests.
/task packet
/task pause
/task resume
/task stop
/task done
```

## Product Direction

The durable product notes live in `docs/product/`:

- `companion-thesis.md`: Blob as a mainstream working companion.
- `attention-operator.md`: Blob as a general attention-preserving operator.
- `mobile-app.md`: the one-view mobile app and fixed Blob presence.
- `connector-ground-rules.md`: connector safety, autonomy, and approval rules.
- `projects-and-tasks.md`: projects, queued tasks, scheduled tasks, and routines.

Connector/service docs live in `docs/services/`, with the reusable rule in
`docs/rules/SERVICE_DOCS.md`. Real connectors should have a service doc before
production auth or execution is enabled.

## Terminal Commands

After waking the assistant with `blob`, try:

```text
login you@example.com
otp 123456
whoami
logout
/mode
/status
/connectors
/components
/connector calendar
/connector files
/connector github
/connector notes
/connector status
/connect connector web_search
/disconnect connector web_search
/task
/task start <objective>
/task next <next action>
/task packet
connect app github docs=https://docs.github.com category=code auth=oauth actions=list_issues,create_issue
```

Slash commands are terminal controls. Plain words stay available for normal
conversation so phrases like "are you using a model" do not hijack the chat into
diagnostics.

Connector components are declarative server definitions. They describe available connector actions in a way the terminal can print now and a future UI can render later.

`connect app ...` is a connector admission check, not real OAuth yet. It
greenlights, blocks, or asks for more detail using the connector rules in
`docs/product/connector-ground-rules.md`.

Email OTP auth uses Supabase when `SUPABASE_URL`,
`SUPABASE_PUBLISHABLE_KEY`, and the server-only `DATABASE_URL` are set. Legacy
`SUPABASE_ANON_KEY` also works. If those variables are missing, the terminal
still runs unauthenticated.

## Personality Without An LLM

The terminal currently uses a deterministic `VoiceProfile`. Server logic decides the result first, then the voice profile shapes the speech line.

That means personality can change without letting a model invent behavior:

```python
VoiceProfile(
    acknowledgement="Got it.",
    uncertainty_prefix="I cannot see that yet.",
    wake_line="Back with you.",
)
```

This is the right place for early personality: short wake lines, acknowledgements, uncertainty language, and status-specific phrasing. A future LLM can reuse the same personality direction, but it does not need to exist for the assistant to have a voice.

## Not A Model Wrapper

The assistant is the server-owned product system. A language model is only a replaceable reasoning adapter behind `ReasoningProvider`, and the server decides what it may influence.

The server owns:

- wake and sleep behavior
- allowed face states
- service connector registry
- approval rules
- activity and audit events
- which reasoning adapter is active

The model can suggest speech, analysis, and possible service intent. It does not own identity, memory, permissions, tool execution, billing, connectors, or policy.
