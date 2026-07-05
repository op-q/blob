# Token-Aware Delegation (Spend Every Reset)

Stated by the owner on 2026-07-04. This is the product plan for making Blob's
background workers spend external-service token budgets as they refill, so a
user can bank a pile of wanted work and Blob drains it across Codex, Claude,
and future services without the user babysitting resets.

Status: planned. Nothing in this doc is built yet unless a checklist box under
Milestone 10 says so. Related docs: `projects-and-tasks.md` (task kinds),
`autopilot.md` (delegation loop + guardrails), `roadmap.md` Phase 8 /
`checklist.md` Milestone 10 (background operator).

## The Promise

The user sets up a lot of stuff they want done — big or small, coding or not —
and walks away. Blob holds it all as durable records, watches each connected
service's token/quota window, and dispatches work to whichever service has
budget the moment new tokens arrive. One conversation in, maximum use of every
reset out.

## Core Concepts

- **Work orders**: durable queued tasks the user banked ("refactor X", "draft
  the release notes", "review that PR"). Grown from the existing task-capsule
  and background-work-lane substrate; they survive restarts and never live
  only in chat history.
- **Scheduled jobs**: time-triggered records (routines) that fire without a
  user message. Same records, a schedule instead of a queue position.
- **Service budgets**: a per-connector record of the token/quota window —
  window kind (rolling or fixed reset), an estimated `reset_at`, and how the
  estimate was learned. Budgets are learned conservatively from real signals:
  429/limit errors, rate-limit headers where a service provides them, and the
  user telling Blob their plan ("my Codex resets at midnight").
- **Dispatch loop**: a background worker tick that matches ready work orders
  against services with available budget, hands each one to the right
  delegation adapter, and records the result. Multiple workers can run at
  once; the user still has one conversation and workers never talk to the
  user directly.
- **Delegation adapters**: how work actually reaches a service — the
  `codex_cloud` connector, a `codex exec` / Claude CLI worker on the owner's
  machine, or a future API connector. All of them route through
  `ConnectorExecutor` policy or the autopilot executor guardrails; the
  dispatcher never gets a private side door.

## Hard Rules

- Blob spends a user's tokens only on work that user queued or scheduled.
  No speculative spending, ever.
- Approval semantics do not weaken because work is deferred: draft-vs-act,
  per-call approvals, and the autopilot never-touch list apply at dispatch
  time exactly as they would in live conversation.
- Budget estimates are honest: when Blob does not know a reset time it says
  so and probes gently (one cheap call after a suspected reset), rather than
  hammering a limited service.
- Every dispatch writes an activity record (task, service, reason chosen,
  result, next) so "what did you do while I was away" is answerable from
  server state, and a failed or skipped dispatch is reported truthfully.
- Stop/pause by conversation halts the loop immediately, same as autopilot.

## First Slice (when this gets built)

1. Durable work-order records (extend task capsules with queue position,
   wanted-service hint, and status) — checklist M10 already wants this.
2. A `connector_budgets` record: connector name, window kind, `reset_at`
   estimate, learned-from, last-429 timestamp.
3. A dispatcher tick in the background work manager: ready order × available
   budget → existing Codex do-loop path; activity row per dispatch.
4. Proving case: the owner banks two coding tasks in the evening; Blob runs
   them through Codex when the window resets overnight and has a truthful
   morning summary.

## Non-Goals (for now)

- No cross-user token pooling; budgets are per user, per connector.
- No scraping of provider billing pages; only real API signals and
  user-stated facts feed budget estimates.
- No always-on daemon requirement for the MVP: the dispatcher can run inside
  the live server process first; a standalone worker comes with Milestone 11
  scale work.
