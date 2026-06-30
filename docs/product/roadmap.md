# Blob Roadmap

Blob is moving toward a server-first helper with presence, memory, routines,
connectors, approvals, and thin clients.

This roadmap is the narrative plan. `docs/checklist.md` is the tactical
checkpoint list. Keep both aligned when priorities change.

## North Star

Blob V1 should feel like a small, trustworthy operator:

- It knows what state it is in.
- It knows what it is allowed to access.
- It remembers compact useful context.
- It can hold work over time.
- It asks before acting as the user.
- It can explain what happened, what failed, and what it is waiting on.

The server owns continuity. The model only reasons inside the current policy,
state, and permission boundaries.

## Phase 1: Operator Spine

Goal: make Blob's server-owned state honest enough that clients and future
workers can trust it.

Must land:

- DB-backed connector connection status.
- Explicit connect and disconnect handlers.
- Activity events for connector reads and writes.
- Approval request records for writes and public/destructive actions.
- API serialization tests for assistant responses, connector status, and live
  events.
- Friendly timeout and provider-failure behavior.

Definition of done:

- A connector cannot execute unless the server has a stored connection or the
  connector is explicitly internal.
- The user can ask what is connected and get a server-backed answer.
- Failed connector/provider work returns a Blob-shaped response instead of a
  stack trace or fake success.

## Phase 2: Live Presence

Goal: make Blob feel continuous without letting speech accidents control the
session.

Must land:

- Server-owned knockout presence events.
- Guarded sleep transitions.
- Mobile rendering of server-owned face state, caption, speech, transcript, and
  mic state.
- Speech/reasoning progress events.
- STT adapter boundary for live audio chunks.

Definition of done:

- Mobile and API agree about whether Blob is awake, listening, speaking,
  knocked out, or asleep.
- One accidental transcript word cannot end a session.
- Blob can be interrupted without losing the visible work state.

## Phase 3: Work Holding

Goal: make Blob useful beyond one conversation turn.

Must land:

- Queued task records.
- Scheduled routine records.
- Compact task capsules with objective, state, context pointers, run log, next
  action, and token budget.
- Project records only when durable structure helps.
- Handoff summaries for long-running work.

Definition of done:

- A future agent can resume a task without replaying a huge chat.
- Blob can say what work is active, blocked, waiting, or scheduled.
- Scheduled work starts from stored state, not from conversation memory.

## Phase 4: Useful Connectors

Goal: give Blob senses and hands without making connectors the product.

Must land:

- Calendar connector, starting with read and draft actions.
- GitHub connector, starting read-only.
- Connector permission levels and approval requirements.
- Web account connector status wired to DB-backed state.
- Disconnect-all escape hatch independent of model latency.

Definition of done:

- Every connector action has visible activity.
- Writes create approval requests before execution.
- Blob can draft useful work before it can act.

## Phase 5: V1 Hardening

Goal: make the first real version stable, honest, and recoverable.

Must land:

- Hosted DB migration push and production setup notes.
- Account deletion cleanup policy.
- Memory sync consent language.
- Production Blob `.riv` face.
- Basic observability and audit trails.
- End-to-end validation for terminal, API, mobile, and web surfaces.

Definition of done:

- A new developer or agent can run the project, understand the architecture,
  and continue from the save file.
- A user can see what Blob knows, what it can access, and what it did.
- Blob can fail gracefully without pretending it succeeded.

## Phase 6: Real Doer Loop

Goal: make Blob actually *do* work from plain conversation while keeping its own
local brain. This is the current headline.

Must land:

- Codex do-loop: natural language -> real Codex execution (landed).
- Connector grounding so Blob never invents or denies a connector (landed).
- Speech/content split across all result types and clients.
- Name on first meeting and greet-by-name personalization.
- Project-scoped vs global connectors.
- GitHub connector: a Blob/Codex diff becomes a branch + PR.
- The full pipeline: talk -> Codex -> PR -> CI -> staging -> manual prod.

Definition of done:

- A user can describe a code change in plain words and get a real PR back.
- Blob remembers who it is talking to and renders data (not just voice) on
  every client.
- Non-Codex intents route to real backends instead of being narrated.

## Current Focus

Phase 1 (Operator Spine) has largely landed: DB-backed connector status,
connect/disconnect, activity events, and approval records all exist. The focus
has moved to **Phase 6: Real Doer Loop**.

Immediate sequence:

1. Ask and store the user's name on first meeting, then greet by name.
2. Extend the Codex do-loop into a GitHub connector that opens a branch + PR.
3. Finish the speech/content split (notes, calendar, memory) and render
   `content` in mobile, desktop, and web.
4. Add project-scoped vs global connector selection.

Phase 1 loose ends to mop up alongside: persist activity events and approval
requests to SQLite/Postgres, wire the web connector status row to DB-backed
state, and add friendly timeout + API serialization tests.
