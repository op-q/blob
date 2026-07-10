# Server-First Architecture

The assistant starts as a Python modular monolith.

The server owns the product brain:

- wake/sleep state
- conversation sessions
- face-state transitions
- message interpretation
- approval gates
- activity logging
- future tool routing
- future voice sessions
- future billing and auth state

The product is not a wrapper around an AI agent. The server is the assistant operator: it owns state, identity, permissions, memory, approvals, connectors, and policy.

A language model is a dependency, not the architecture. Any hosted or local model must fit behind the same reasoning port and only influence the parts the server allows.

Clients should stay thin. A terminal, mobile app, web app, or voice surface should send input to the server and render the returned response.

## Current Runtime

```text
server.assistant_api.session
server.assistant_api.terminal
server.assistant_api.runtime
server.assistant_api.live
server.assistant_api.turns
server.assistant_api.http
server.reasoning.models
server.connectors.services
```

The terminal loop stays small and mostly standard-library. The live API uses
FastAPI and WebSockets as a thin transport boundary around the same server-owned
session/runtime contract.

The API boundary installs a small security gate: request ids, security headers,
an in-memory rate-limit fallback, optional origin allowlists, and optional
internal-header enforcement. Redis or platform rate limits can replace the
in-memory limiter once traffic or multi-worker deployment requires it.

Production live surfaces need a second hardening layer before they scale:
signed session/join tokens or a verified bearer session, exact WebSocket origin
allow-lists, connection-attempt and active-connection caps, per-user work/thread
caps, heartbeat pings, idle timeouts, bounded history replay, and stable error
codes. Live fanout may use Redis, but durable state should be stored before
broadcast; Redis Pub/Sub is not the source of truth for messages, work results,
approvals, or presence recovery.

The mobile direction is a continuous live session. While Blob is awake, the
client keeps the mic open and the WebSocket connected. When Blob sleeps, the
server emits a stopped-listening event and the client closes the mic.

Blob also has a planned knockout state. Knockout is a server-owned quiet pause:
the client closes the mic and stops streaming audio, but keeps the current
assistant surface visible. This is distinct from sleep, which is the deeper
inactive state. Runtime and live-session code should model this as presence and
mic state, not as client-local UI decoration.

Sleep is a protected lifecycle transition, not the main user-facing pause. The
client should close the mic immediately when the app is backgrounded or no
longer visible. If a mobile session remains backgrounded for about 15 minutes,
the server should mark Blob asleep. Foreground idle should usually enter
knockout before any deeper sleep. A single live transcript match for "sleep"
must not end the session; production voice paths should require stronger intent
or treat the utterance as knockout.

Turn-taking is server-owned. The live stream allows overlap while Blob speaks:
backchannels keep the assistant floor, possible interruptions can duck speech,
and confirmed barge-ins cancel speech before a final user turn reaches runtime.

Live sessions are still process-local in the prototype, but they are bounded by
TTL and max-session pruning. Before a multi-worker deployment, presence/session
state should move to Redis or Postgres.

Caching rules follow the same server-owned boundary. Private account,
connector, approval, signed-URL, and user-state responses should be `no-store`
or short-lived private cache only. Public immutable assets may use long cache
lifetimes only when the URL is versioned or content-addressed. Signed URL
client caches must expire before the signed URL itself, include the user/scope
target in the cache key, and update or invalidate on every mutation.

Memory is also server-owned. Blob should not dump raw transcripts into model
context. The server stores distilled memory items such as preferences, routines,
decisions, connector facts, and notes, then retrieves a small relevant brief for
the model when useful.

Notes are the first executable local connector. In the prototype they are backed
by `memory_items` rather than a separate notes schema, which proves the connector
flow while keeping the first durable memory surface small.

## Platform Layout

The runnable Python prototype lives in `server/`:

```text
apps/
  mobile/          React Native app when mobile work starts
  web/             Next.js app when browser/account surfaces start
server/
  assistant_api/   FastAPI routes, websocket handlers, API composition root
  reasoning/       hosted/local reasoning and speech adapter boundaries
  auth/            users, sessions, devices, provider identities
  billing/         Stripe, entitlements, invoices, usage limits
  connectors/      external service integrations
  realtime/        websocket/SSE sessions, presence, streaming progress
  workers/         queue consumers, scheduled jobs, connector syncs
  workflows/       durable approvals and multi-step tool execution
infra/
  docker/
  terraform/
  observability/
native/
  audio_engine/    Rust only for proven local audio/DSP needs
  tool_runner/     Rust only for proven isolation/performance needs
```

The `server/*` packages are the canonical server import paths.

## Likely Stack

- API: FastAPI
- Database: Postgres
- Realtime: WebSockets or Server-Sent Events
- Workers: Dramatiq, Celery, or Temporal
- Cache/queue: Redis
- Billing: Stripe
- Auth: email OTP, either custom or provider-backed
- Reasoning: provider abstraction around hosted/local model calls
- Voice: provider abstraction for speech-to-text and text-to-speech

## Connector Rule

External services must be integrated through server connectors. The model may request or suggest an action, but server code decides whether the connector exists, whether the action is allowed, whether approval is needed, and what result is returned.

External service connection requires explicit user action. Conversation can
request or discuss a connector, but the connector must not execute until the
user clicks Connect and the server records the service as connected. Blob-owned
features such as memory and notes can run without external connection.

Executed connector actions should go through the central connector executor and
policy gate. Runtime code should not call real connector actions directly.

Every real connector or external service needs a compact service doc under
`docs/services/` before production auth or execution is enabled.

## Key Rule

Blob's local server path should stay zero-key by default. External keys belong
to optional adapters or connectors, not to the core assistant runtime:

- SQLite memory and notes require no external keys.
- Offline reasoning requires no model key.
- Ollama requires only a local/cloud model name.
- OpenAI, Supabase, Brave Search, calendar, and future services are opt-in
  connectors or hosted adapters.

Adding a connector should not make the base server harder to run.

Default credentials policy (owner-stated 2026-07-04): the product itself
holds as few provider credentials as possible — Supabase (auth/hosted DB)
and an Ollama model are the only intended product-level defaults. Everything
else rides on the user's own connected credentials or on keyless local
infrastructure:

- Voice input (STT) defaults to Blob's own server-local transcription
  (`server/reasoning/local_stt.py`, faster-whisper, no external key). A
  user's connected OpenAI key or a self-host `OPENAI_API_KEY` may be used
  when present, but the product must never REQUIRE an OpenAI key for the
  mic to work.
- Voice output prefers server-owned ElevenLabs when configured, with the
  client device voice as the always-working keyless fallback.
- New capabilities should be designed keyless-local first, user-connected
  second, and product-keyed only as a last resort with an owner decision.

Do not split into microservices until a boundary is painful enough to justify it.
