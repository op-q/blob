# Assistant Server

This is a server-first assistant operator prototype. It is not a wrapper around an AI agent. The server owns conversation state, wake/sleep behavior, face status, activity, approvals, service connections, and future tool execution. User interfaces should be thin clients that render server responses.

The first runnable surface is a terminal chat:

```bash
python3 -m server.assistant_api
```

The assistant starts asleep. Type `blob` to wake it.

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
  mobile/          Future React Native app
  web/             Future Next.js app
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

## Development

Install the package in editable mode to include the Postgres runtime dependency:

```bash
python3 -m pip install -e .
python3 -m server.assistant_api
python3 -m unittest discover -s tests
```

Initialize the local SQLite database:

```bash
python3 -m server.storage
```

Supabase migrations live in `supabase/migrations/`; use `supabase db reset`
when working with the Supabase CLI.

To push migrations to a hosted project, fill `.env.supabase` with
`SUPABASE_PROJECT_REF`, `SUPABASE_ACCESS_TOKEN`, `SUPABASE_DB_PASSWORD`, and
`DATABASE_URL`, then run:

```bash
set -a
. ./.env.supabase
set +a
supabase link --project-ref "$SUPABASE_PROJECT_REF" --password "$SUPABASE_DB_PASSWORD"
supabase db push
```

For the console command:

```bash
assistant-server
```

## Reasoning Setup

The terminal can discuss ideas in two modes:

- Offline mode: no setup required. It uses a local deterministic discussion provider.
- Local Ollama mode: set `OLLAMA_MODEL` and run the same command.
- Hosted reasoning mode: set `OPENAI_API_KEY` and run the same command.

Blob checks `OLLAMA_MODEL` first. If it is set, the server uses Ollama as
Blob's local reasoning brain. If it is not set and `OPENAI_API_KEY` is set, the
server uses the OpenAI Responses adapter. If neither is configured, Blob falls
back to the deterministic offline provider.

Ollama setup:

```bash
ollama serve
ollama pull llama3.2:3b
export OLLAMA_MODEL="llama3.2:3b"
python3 -m server.assistant_api
```

For shorter or slower local responses, tune:

```bash
export OLLAMA_NUM_PREDICT=56
export OLLAMA_TEMPERATURE=0.7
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

## Product Direction

The durable product notes live in `docs/product/`:

- `companion-thesis.md`: Blob as a mainstream working companion.
- `mobile-app.md`: the one-view mobile app and fixed Blob presence.
- `connector-ground-rules.md`: connector safety, autonomy, and approval rules.
- `projects-and-tasks.md`: projects, queued tasks, scheduled tasks, and routines.

## Terminal Commands

After waking the assistant with `blob`, try:

```text
login you@example.com
otp 123456
whoami
logout
connectors
components
connector calendar
connector files
connector github
connect app github docs=https://docs.github.com category=code auth=oauth actions=list_issues,create_issue
```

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
