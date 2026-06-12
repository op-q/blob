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
server.reasoning.models
server.connectors.services
```

The first loop is intentionally standard-library only. It proves the contract before we add a web server, database, queue, or LLM provider.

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

Do not split into microservices until a boundary is painful enough to justify it.
