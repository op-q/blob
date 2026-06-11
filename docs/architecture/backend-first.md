# Backend-First Architecture

The assistant starts as a Python modular monolith.

The backend owns the product brain:

- wake/sleep state
- conversation sessions
- face-state transitions
- message interpretation
- approval gates
- activity logging
- future tool routing
- future voice sessions
- future billing and auth state

The language model is a dependency, not the architecture. Any provider should fit behind the same backend port: hosted models, local models, fine-tuned models, or a deterministic offline provider for development.

Clients should stay thin. A terminal, mobile app, web app, or voice surface should send input to the backend and render the returned response.

## Current Runtime

```text
assistant_backend.assistant
assistant_backend.terminal
assistant_backend.runtime
assistant_backend.models
assistant_backend.services
```

The first loop is intentionally standard-library only. It proves the contract before we add a web server, database, queue, or LLM provider.

## Future Backend Modules

```text
assistant_backend/
  auth/
  billing/
  conversations/
  face_state/
  approvals/
  activity/
  tools/
  integrations/
  voice/
  workers/
```

## Likely Stack

- API: FastAPI
- Database: Postgres
- Realtime: WebSockets or Server-Sent Events
- Workers: Dramatiq, Celery, or Temporal
- Cache/queue: Redis
- Billing: Stripe
- Auth: email OTP, either custom or provider-backed
- AI: provider abstraction around LLM calls
- Voice: provider abstraction for speech-to-text and text-to-speech

## Connector Rule

External services must be integrated through backend connectors. The model may request or suggest an action, but backend code decides whether the connector exists, whether the action is allowed, whether approval is needed, and what result is returned.

Do not split into microservices until a boundary is painful enough to justify it.
