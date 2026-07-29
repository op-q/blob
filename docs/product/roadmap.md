# Blob Roadmap

Blob is moving toward a server-first helper with presence, memory, routines,
connectors, approvals, and thin clients.

This roadmap is the narrative plan. `docs/checklist.md` is the tactical
checkpoint list. Keep both aligned when priorities change.

## End Goal

Blob's end goal is simple to say and long to build: **Blob can use anything
and help with anything.**

- **Use anything.** Any tool or service the user grants — code hosts,
  calendars, email, files, search, home devices, media, arbitrary MCP/OpenAPI
  surfaces — becomes usable through one conversation, admitted and executed
  under server-owned policy, approvals, and audit. Adding a new service should
  not require shipping bespoke Blob code for it.
- **Help with anything.** Any kind of work — coding, writing, research,
  scheduling, buying, organizing, monitoring — can be handed to Blob in plain
  words. Blob decomposes it, uses the tools it has, works in the background,
  and comes back with results. When it lacks a tool, it says so truthfully and
  proposes the connect instead of narrating fake help.
- **One companion.** Through all of that, the interface stays one
  conversation with one character. Capability grows behind Blob, never as
  dashboards in front of the user.

The end state is measured, not vibed:

1. A brand-new service can go from "connect this" to an approved first action
   in one conversation, with no new server code.
2. A goal in any connected domain can go from one spoken sentence to finished
   background work with an honest report of what happened.
3. A missing capability always produces a truthful "I can't yet — connect X?"
   rather than an invention.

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

## Phase 7: Use Anything (Universal Connector Fabric)

Goal: make adding a capability a conversation, not a code change. This is the
"use anything" half of the end goal.

Must land:

- Dynamic MCP execution reachable from real surfaces (terminal, API, mobile),
  not just tests.
- Remote MCP transports (HTTP/SSE) with authenticated admission.
- OpenAPI/discovery-doc ingestion as a second dynamic source.
- An OAuth broker (Google first) with stored grants, refresh, and revoke.
- Encrypted tokens at rest and scoped, per-connector grants.
- Project-scoped vs global connector selection.
- Sandboxing and prompt-injection defense for connector/tool output.
- Provenance on results so Blob can cite which connector produced what.
- Per-connector budgets and rate limits.
- The connector-gap flow: when Blob lacks a tool it names the gap and offers
  the real connect step.

The self-building pipeline (owner direction, 2026-07-02): the connector
fabric should grow itself from demand. When a user wants a service Blob does
not have, Blob *researches* it (finds real API/MCP/OpenAPI docs) and drafts a
candidate into the global catalog; a **reviewer AI — separate from Blob's
brain — audits the candidate** (docs realness, action sanity, risk tier) and
approves or rejects it; approved connectors become available to all users.
Usage results feed back into definitions over time. The reviewer AI is one
gate layered on top of the deterministic admission checks, never a
replacement for them, and high-risk actions still require human approval.

Definition of done:

- A brand-new MCP or OpenAPI service goes from URL to an approved first action
  in one conversation, with no bespoke server code.
- One user's connector request, once approved, grows the catalog for
  everyone.
- No connector output can trigger execution without passing policy, approval,
  and audit.

## Phase 8: Help With Anything (Goal Router + Background Operator)

Goal: any plain-language goal either gets real work done or a truthful gap
report. This is the "help with anything" half of the end goal.

Must land:

- A universal goal router: every intent maps to a real backend, a clarifying
  question, or an honest "can't yet — connect X".
- Multi-step plans across connectors (read -> draft -> approve -> write).
- Durable queued tasks grown out of the background work lane, resumable from
  stored state.
- Scheduled routines that run from records, not chat history.
- Token-aware delegation: per-connector budget records with reset estimates,
  and a dispatcher that spends Codex/Claude/service token windows as they
  refill on banked work orders (`docs/product/token-aware-delegation.md`).
- Proactive follow-ups when watched work changes state ("your PR is green").
- Mainstream approval UX: voice-friendly yes/no moments, not `/approve <id>`.
- Always-available "what are you doing / waiting on" activity summaries.

Definition of done:

- A user can hand Blob a goal in any connected domain and get finished
  background work plus an honest report.
- Blob never silently drops a goal and never pretends to have done one.

## Phase 9: Anywhere (Surfaces + Scale)

Goal: the same companion, everywhere the user is, for many users.

Must land:

- Postgres as the primary store; live presence in Redis/Postgres for
  multi-worker deploys.
- Mobile, desktop, web, and terminal all render the full response contract
  (content, work runs, approvals) — one Blob across every surface.
- Production Blob `.riv` character and voice polish.
- Hosted deployment, billing, and account lifecycle.

Definition of done:

- One account, one Blob, continuous across phone, desktop, terminal, and web.
- A stranger can sign up, connect a service, and get real help the same day.

## Phase 10: Autopilot (Blob Builds Blob)

Goal: supervised autonomy — the owner gives broad direction and leaves; Blob
chooses tasks, delegates to coding agents, tests, reviews, commits, logs, and
reports like a teammate. `docs/product/autopilot.md` is the source of truth
for the loop, the ownership model, and the hard safety boundaries.

Must land:

- Never-touch guardrails enforced in code (protected paths, no authority
  expansion, no rule changes without the owner).
- Standing-permission registry (push/draft-PR grants are stored, never
  assumed).
- Backlog derivation and task choice with recorded reasons.
- Delegation to Claude/Codex-style agents with bounded task packets.
- Validation and review gates before every commit; low-risk auto-fixes.
- Persistent per-task activity log and the "what happened while I was away"
  summary.

Definition of done:

- "Blob, keep improving yourself while I'm away" produces real committed
  work on `dev` with passing checks, an honest log, zero never-touch
  violations, and a readable report on return.

## Current Focus

The current sprint is the **next-week showable MVP**
(`docs/product/mvp-demo.md`, target ~2026-07-09): hosted API on Fly.io at
api.blob.lifbom.com, a real Android build, Supabase auth in the real app,
reliable text/voice turns, projects surfaced in conversation, the
GitHub/Codex/Claude demo path, and the autopilot foundation (activity log,
task chooser, delegation packet, never-touch rules).

The GitHub doer loop landed (natural-language "open a PR" → branch + PR
under approval). Longer-term sequencing continues per Phases 6–10 after the
demo: speech/content split across all clients, project-scoped connectors,
persisted activity/approvals, and the full autopilot loop.
