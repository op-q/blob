# Project Checklist

This is the living checklist for Blob. It is intentionally not a sprint board,
kanban board, roadmap ceremony, or ticket system.

Use it like this:

- Add new checkpoints anywhere they fit.
- Check items off with `[x]` when done.
- Add short notes under an item when useful.
- Prefer small, concrete checkpoints over vague ambitions.
- Keep the newest thinking here even if implementation waits.

## Now

- [x] Keep the project server-first, not an AI-agent wrapper.
- [x] Move canonical code into `server/`.
- [x] Add durable agent context in `AGENTS.md`.
- [x] Add Claude Code pointer in `CLAUDE.md`.
- [x] Add a structured personality source in `docs/personality/`.
- [x] Add a reasoning adapter boundary in `server/reasoning/`.
- [ ] Decide the first real hosted reasoning model and default `ASSISTANT_MODEL`.
- [ ] Add a clear error response when hosted reasoning fails.
- [ ] Add a terminal command that prints current runtime mode: offline or hosted.
- [ ] Add a simple transcript/history view command for local testing.
- [x] Write down the first real discussion behaviors Blob should support.

## Personality

- [ ] Work through `docs/personality/workshop.md`.
- [ ] Decide Blob's warmth level in stressful moments.
- [ ] Decide how direct Blob should be when disagreeing.
- [ ] Decide when Blob should ask questions versus make a recommendation.
- [ ] Decide recurring phrases that are allowed.
- [ ] Decide phrases Blob should never use.
- [ ] Update `docs/personality/blob.md` with the decisions.
- [ ] Mirror stable personality decisions into `server/assistant_api/personality.py`.
- [ ] Add tests for personality prompt sections that must not disappear.

## Server Core

- [ ] Add explicit conversation/session IDs.
- [ ] Separate terminal input commands from normal user messages more cleanly.
- [ ] Add structured response metadata beyond `face_state`, `caption`, and `speech`.
- [x] Add server-owned intent classification before connector/tool routing.
- [x] Make every normal message produce a best-effort answer instead of echoing input.
- [ ] Add approval request objects for risky actions.
- [ ] Add activity event objects for meaningful actions.
- [ ] Add audit log objects for future security-sensitive behavior.
- [ ] Add typed errors for reasoning, connectors, policy, and runtime failures.
- [ ] Decide how much conversation history to keep in memory locally.

## Reasoning

- [ ] Make hosted reasoning failures fall back to offline mode when appropriate.
- [ ] Add request timeout handling with a friendly server-owned response.
- [ ] Add tests for OpenAI provider HTTP failure handling.
- [ ] Add a reasoning provider selection test for `OPENAI_API_KEY`.
- [ ] Decide whether reasoning responses should be allowed to suggest face states.
- [ ] Add a structured reasoning output format if free text becomes too loose.
- [ ] Make it impossible for reasoning output to directly trigger connector execution.

## Connectors And Tools

- [ ] Define connector permission levels.
- [ ] Define connector approval requirements.
- [ ] Add connector execution result types.
- [ ] Add a fake connector execution path for local development.
- [ ] Add a policy gate before every connector action.
- [ ] Add activity events for connector reads and writes.
- [ ] Add approval flow for connector writes.
- [ ] Decide the first real connector to build.

## Product Interaction

- [ ] Expand `docs/product/interaction-model.md` with concrete flows.
- [ ] Define how temporary components appear and disappear.
- [ ] Define activity card behavior.
- [ ] Define approval card behavior.
- [ ] Define connected app card behavior.
- [ ] Define billing card behavior.
- [ ] Define what the terminal can and cannot simulate.
- [ ] Keep clients thin: they render server state and send user input.

## API And Realtime

- [ ] Decide when to add FastAPI.
- [ ] Add HTTP health endpoint.
- [ ] Add HTTP message endpoint.
- [ ] Add websocket or SSE streaming endpoint.
- [ ] Add API serialization tests for assistant responses.
- [ ] Add server-owned client session lifecycle.
- [ ] Add realtime events for face-state changes.
- [ ] Add realtime events for streamed speech/reasoning progress.

## Data

- [x] Decide when to add Postgres.
- [x] Draft initial schema for users/profiles, connector definitions, connector connections, workers, and jobs.
- [x] Add initial Supabase migration and seed data.
- [ ] Decide what stays ephemeral versus durable.
- [ ] Add Redis only when presence, rate limits, locks, cache, or realtime state need it.

## Apps

- [ ] Decide when to start the web app.
- [ ] Decide when to start the mobile app.
- [ ] Keep web and mobile as thin clients.
- [ ] Define the shared client rendering contract.
- [ ] Decide whether the first visual surface is web, mobile, or terminal-plus-docs.

## Infrastructure

- [ ] Add local development environment notes.
- [ ] Add environment variable documentation.
- [ ] Add `.env.example` when there are enough env vars to justify it.
- [ ] Add Docker only when it improves local or deployment workflow.
- [ ] Add observability once there is a long-running server process.

## Minimal UI And DB

- [x] Add minimal SQLite schema for users, connector definitions, connections, workers, and jobs.
- [x] Add a local database initialization command.
- [x] Add minimal pill-button UI primitives.
- [x] Document the minimal database shape.
- [x] Add `.env.example` for local and Supabase config names.
- [ ] Connect runtime connector prompts to UI primitives.
- [ ] Store connector connection status in the DB during terminal/API flows.
- [ ] Add a small command to list DB connector definitions.

## Documentation Hygiene

- [ ] Keep `AGENTS.md` updated when architecture or commands change.
- [ ] Keep `README.md` focused on running and understanding the project.
- [ ] Keep `docs/checklist.md` as the practical next-step list.
- [ ] Keep personality decisions in `docs/personality/blob.md`.
- [ ] Keep architecture decisions in `docs/architecture/server-first.md`.
