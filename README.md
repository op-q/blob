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

No external runtime dependencies are required for the current prototype.

```bash
python3 -m server.assistant_api
python3 -m unittest discover -s tests
```

Initialize the local SQLite database:

```bash
python3 -m server.storage
```

Supabase migrations live in `supabase/migrations/`; use `supabase db reset`
when working with the Supabase CLI.

For editable installs and the console command:

```bash
python3 -m pip install -e .
assistant-server
```

## Reasoning Setup

The terminal can discuss ideas in two modes:

- Offline mode: no setup required. It uses a local deterministic discussion provider.
- Hosted reasoning mode: set `OPENAI_API_KEY` and run the same command.

```bash
export OPENAI_API_KEY="..."
export ASSISTANT_MODEL="gpt-5.4-mini"
python3 -m server.assistant_api
```

If `OPENAI_API_KEY` is not set, the server automatically falls back to offline
mode. The personality prompt is built from
`server/assistant_api/personality.py`, with design notes in `docs/personality/`.

## Current Contract

Every assistant response includes:

- `face_state`: what face a UI should render
- `caption`: a short status label
- `speech`: the assistant response text

The terminal is only the first client. Future mobile, web, or voice clients should consume the same server-owned response contract.

## Terminal Commands

After waking the assistant with `blob`, try:

```text
connectors
components
connector calendar
connector files
connector github
```

Connector components are declarative server definitions. They describe available connector actions in a way the terminal can print now and a future UI can render later.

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
