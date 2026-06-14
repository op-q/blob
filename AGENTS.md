# Repository Agent Guide

This file is the durable context for coding agents working in this repo. Read it
before making changes, then use the linked docs for deeper product context.

## Product Thesis

This is a server-first assistant operator prototype named Blob.

The product is not a wrapper around an AI agent. The server is the assistant
operator: it owns state, identity, wake/sleep behavior, face-state transitions,
conversation policy, approvals, connectors, execution, activity, audit trails,
and future memory. A hosted or local model is only a replaceable reasoning
adapter behind server policy.

Clients should stay thin. Terminal, mobile, web, and future voice clients should
send input to the server and render the returned response contract.

## Current Stack

- Language: Python 3.12+
- Runtime shape: modular monolith
- Dependencies: standard library only for the current prototype
- Entry point: `python3 -m server.assistant_api`
- Tests: `python3 -m unittest discover -s tests`
- Editable install command: `python3 -m pip install -e .`
- Console script after install: `assistant-server`

Reasoning can run in two modes:

- Offline mode: default deterministic local reasoning adapter.
- Hosted mode: set `OPENAI_API_KEY`; optional `ASSISTANT_MODEL`.

## Repository Map

```text
apps/
  mobile/          Future React Native app
  web/             Future Next.js app
server/
  assistant_api/   Session, runtime, terminal, API composition boundary
  reasoning/       Hosted/local reasoning and speech adapter boundary
  storage/         Minimal SQLite persistence boundary
  ui/              Minimal client-renderable UI primitives
  connectors/      External service connector contracts and defaults
  auth/            Future users, sessions, devices, identities
  billing/         Future Stripe, entitlements, subscriptions
  realtime/        Future websocket/SSE streaming and presence
  workers/         Future queue consumers and background jobs
  workflows/       Future durable approvals and tool workflows
docs/
  architecture/    Server-first architecture notes
  personality/     Blob personality design source of truth
  product/         Product behavior and UX notes
infra/             Future deployment and observability
native/            Future Rust/native modules only when justified
tests/             Unit tests for current behavior
supabase/          Supabase config, migrations, and seed data
```

There is no legacy `assistant_backend/` package. `server/` is the canonical code
home.

## Important Files

- `README.md`: run commands, stack, and high-level project contract.
- `docs/checklist.md`: living checklist of next checkpoints; update it when
  adding, finishing, or changing planned work.
- `docs/architecture/server-first.md`: architecture rules and future stack.
- `docs/architecture/minimal-db.md`: current minimal DB schema and local setup.
- `docs/personality/blob.md`: Blob personality design.
- `docs/personality/workshop.md`: questions for evolving personality.
- `docs/product/companion-thesis.md`: mainstream working companion product
  direction.
- `docs/product/mobile-app.md`: one-view mobile app rules and Blob presence.
- `docs/product/connector-ground-rules.md`: connector safety, autonomy, and
  approval rules.
- `docs/product/projects-and-tasks.md`: projects, queued tasks, scheduled tasks,
  and standalone routines.
- `docs/product/discussion-behavior.md`: rules for always answering, connector
  awareness, and personality talk.
- `server/assistant_api/session.py`: wake/sleep state and terminal message parsing.
- `server/assistant_api/runtime.py`: server-owned response orchestration.
- `server/assistant_api/personality.py`: structured personality prompt and voice shaping.
- `server/auth/supabase.py`: Supabase email OTP adapter and terminal auth service.
- `server/reasoning/models.py`: reasoning adapter contracts.
- `server/reasoning/openai_provider.py`: optional OpenAI Responses API adapter.
- `server/storage/database.py`: SQLite schema and connection helpers.
- `server/storage/postgres.py`: Supabase/Postgres connection helper and assistant
  session repository.
- `server/ui/primitives.py`: minimal UI blocks and pill button primitives.
- `server/connectors/services.py`: connector protocol and registry.
- `server/connectors/builtin.py`: default static connector definitions.
- `supabase/migrations/`: source of truth for Postgres schema migrations.
- `supabase/seed.sql`: seed data for global connector definitions/actions.

## Architecture Rules

- Keep the product brain in `server/`.
- Do not turn this into a generic model wrapper.
- Do not let the reasoning adapter own identity, memory, permissions, tools,
  billing, connectors, approvals, or execution.
- The model may suggest speech, analysis, and possible service intent.
- The server decides allowed face states, connector availability, approval needs,
  policy, and final response shape.
- Do not split into microservices until a boundary has a measured reason.
- Prefer a modular monolith with explicit package boundaries.
- Add Rust/native code only for proven performance, safety, audio, or sandboxing
  needs.

## Response Contract

Every assistant response currently includes:

- `face_state`
- `caption`
- `speech`
- optional `user_id`
- optional `session_id`

Future clients should consume this server-owned contract rather than inventing
their own assistant state.

## Personality Rules

Blob should feel like a calm, capable assistant operator with a warm inner
presence. It should be thoughtful, practical, emotionally nuanced, and lightly
playful when appropriate.

Keep personality grounded:

- Do not make Blob sound like a support bot.
- Do not make Blob a fake therapist.
- Do not claim memories, abilities, tool use, or permissions the server does not
  actually have.
- Do not overexplain the personality in normal user-facing responses.
- When changing tone or behavior, update `docs/personality/blob.md` and
  `server/assistant_api/personality.py` together.

## Coding Rules

- Follow existing Python standard-library style.
- Keep new code small and explicit.
- Add abstractions only when they protect a real boundary.
- Add tests for behavior changes.
- Keep docs in sync with architecture changes.
- Update `docs/checklist.md` when work adds or completes a checkpoint.
- Keep Supabase migrations and local storage schema conceptually aligned until
  SQLite is removed.
- Avoid generated files, caches, and unrelated formatting churn.
- Use `server.reasoning` naming, not `server.ai`.
- Use `reasoning_provider`, `ReasoningProvider`, `ReasoningRequest`, and
  `ReasoningResponse`, not model-provider names.

## Commands

Run the terminal prototype:

```bash
python3 -m server.assistant_api
```

Run tests:

```bash
python3 -m unittest discover -s tests
```

Run with hosted reasoning:

```bash
export OPENAI_API_KEY="..."
export ASSISTANT_MODEL="gpt-5.4-mini"
python3 -m server.assistant_api
```

Useful terminal commands after waking with `blob`:

```text
connectors
components
connector calendar
connector files
connector github
status
sleep
quit
```

## Future Direction

Likely scaled stack:

- API: FastAPI
- Database: Postgres
- Cache/presence: Redis
- Realtime: WebSockets or SSE
- Workers/workflows: Dramatiq, Celery, or Temporal
- Billing: Stripe
- Mobile: React Native
- Web: Next.js
- Native/Rust: only for proven local audio, sandboxing, or performance needs
