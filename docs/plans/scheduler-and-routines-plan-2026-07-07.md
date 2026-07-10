# Scheduler And Routines Plan (reminders that actually fire)

Status: proposed
Created by: Claude Fable plan session, 2026-07-07
Last updated: 2026-07-07

Read `AGENTS.md`, then `docs/saves/current-handoff.md`, then
`docs/product/projects-and-tasks.md` before working this plan. Work on `dev`
only; never push; owner commits. Update checkboxes here as work lands.

## Progress Checkpoint

- [ ] Phase 1: durable scheduled-item storage (SQLite + Supabase mirror).
- [ ] Phase 2: conversational capture → confirmed spec (no fake agreement).
- [ ] Phase 3: the tick engine in the API process.
- [ ] Phase 4: delivery paths (nudge speech, background work, honest lateness).
- [ ] Phase 5: approval-aware scheduled connector actions.
- [ ] Phase 6: mobile surfacing + phone rehearsal.

## Context (verified against source 2026-07-07)

This is Blob's most user-visible honesty gap. Today:

- "remind me at 6pm" → truthful refusal; temporal `remember` notes append
  "No reminder will fire yet; scheduler work is still not built"
  (landed 2026-07-07). Honest, but the product promise is unmet.
- The generic routine reflex offers "a note or a routine spec" and a pending
  routine state machine exists in runtime reflex state (GLOBAL_ROUTINE), but
  nothing persists a firing schedule and nothing ticks.
- There is NO storage substrate: `grep -rn routine server/storage/database.py`
  → no hits. Task capsules (`task_capsules`, `task_run_entries`) exist and
  are the pattern to follow, not the thing to reuse (capsules hold working
  state, not schedules).
- Delivery assets that DO exist: `/v1/nudge` + `respond_to_idle_nudge()`
  (server-initiated speech, voice-safe), `BackgroundWorkManager` (two-lane
  work with `work_run` polling from mobile), per-user runtime cache
  (`runtime_cache.py`), `time_context_lines()` (real server clock),
  chat logs.
- `docs/product/projects-and-tasks.md` defines the model: queued tasks,
  scheduled tasks, and standalone routines. Milestone 10 covers durable
  queued/multi-step work; Small Goal 4 wants compact task/routine records.

Why this is hard: firing while nobody is connected (mobile polls; there is
no push channel), approval-gated actions that must not silently execute,
restart/catch-up semantics, timezones, and doing all of it without a CRUD
surface — capture, edit, and cancel happen in conversation only.

## Product rules (fixed by existing docs)

- Blob is the only writer: users never manage schedules through forms. The
  narrow exception stays credentials/auth/approvals.
- Truthful or silent: a reminder that cannot be delivered on time is
  delivered late WITH the lateness named, or marked missed — never
  back-dated, never claimed.
- Scheduled connector actions obey the same `ConnectorExecutor` approval
  gates as live conversation. A schedule is not an approval.

## Phase 1 — Durable scheduled-item storage

- [ ] New table `scheduled_items` (SQLite `server/storage/database.py` via
  `ensure_column`-safe create + repository in
  `server/storage/repositories.py`; Supabase migration with the NEXT free
  number — check `ls supabase/migrations/` and the duplicate-0011 note in
  the autopilot plan first):
  - `id`, `user_id`, `kind` (`reminder` | `routine` | `scheduled_task`),
    `spec_text` (what the user asked, verbatim), `schedule` (structured:
    one-shot ISO datetime OR recurrence rule — start with `at`, `daily`,
    `weekdays`, `weekly`; no cron strings in v1), `timezone`,
    `next_fire_at` (UTC, indexed), `action` (JSON: `speak` payload or
    connector action request), `status`
    (`active` | `paused` | `done` | `cancelled`), `last_fired_at`,
    `last_result`, `created_at`.
- [ ] Repository: create/list/cancel/pause/due-query (`due(now)` returns
  active items with `next_fire_at <= now`), advance (`mark_fired` computes
  the next occurrence or completes one-shots).
- [ ] RLS on the Supabase table per the 0007/0008 pattern.

**Files:** `server/storage/database.py`, `server/storage/repositories.py`,
`supabase/migrations/00XX_scheduled_items.sql`, `tests/test_storage.py`
(expected-table drift test WILL need updating — same trap as `local_tts`).
**Risks:** schema churn later; keep `schedule` JSON so new recurrence kinds
don't need migrations. Keep SQLite and Supabase conceptually aligned.
**Acceptance:** round-trip + due-query + advance tests green; restart
survival proven by reopen-DB test.

## Phase 2 — Conversational capture → confirmed spec

- [ ] Extend the existing routine/reminder intent paths: temporal "remind
  me ..." phrases parse into a DRAFT spec (time, recurrence, what to say);
  Blob repeats the spec back ("6pm today: 'call mom'. Lock it in?") and
  persists only on explicit confirmation — reusing the pending-confirmation
  reflex-state pattern (like pending connector/routine flows).
- [ ] Time parsing is server-owned and deterministic for v1 phrases
  ("at 6pm", "tomorrow at 9", "every morning", "every weekday at 8:30");
  anything unparseable gets a truthful "give me a concrete time" — the
  MODEL never invents a schedule (extends the never-invent-time rule).
- [ ] Replace the "No reminder will fire yet" disclaimer with the real flow
  in the same change (grep for the string; it must not survive).
- [ ] Cancel/list in conversation: "what's scheduled?", "cancel the 6pm one"
  → deterministic routing, results in `content`, speech stays personality.

**Files:** `server/assistant_api/runtime.py` (+ its reflex-state dataclass),
new `server/assistant_api/schedule_intent.py` if parsing outgrows runtime,
`tests/test_schedule_intent.py`, `tests/test_runtime.py`.
**Risks:** intent collision with notes/memory/routine reflexes — add
regression tests for the exact phrases from the shakeout probe lanes;
pending-name-style interruption rules apply (real questions interrupt
capture).
**Acceptance:** the shakeout phrase "remember my meeting at 2 tomorrow" ends
with a persisted item and truthful confirmation; garbage times refused.

## Phase 3 — The tick engine

- [ ] A single scheduler loop owned by `ApiApplication` (asyncio task in
  `http.py` startup, mirroring `BackgroundWorkManager`'s lifecycle): every
  tick (env `BLOB_SCHEDULER_TICK_SECONDS`, default 30) query due items
  across users, claim each atomically (UPDATE ... WHERE status='active' AND
  next_fire_at <= now — no double-fire when a future second process exists),
  fire, advance.
- [ ] Catch-up policy on startup: items missed while the server was down
  fire once with lateness named if < `BLOB_SCHEDULER_CATCHUP_MAX` (default
  6h) old, else mark `missed` with `last_result` — never a silent skip,
  never a burst replay of every missed recurrence (fire the latest missed
  occurrence only).
- [ ] Every fire is a retryable job transition, not an in-memory hope:
  `pending -> processing -> done|failed|waiting`, with `attempts`,
  `run_after`, and `last_error`. A failed fire schedules a later retry or
  marks the item failed with a user-visible delivery; no silent drops.
- [ ] Terminal process: no tick engine in v1 (API-only); the terminal reads
  the same table so "what's scheduled" agrees everywhere.

**Files:** new `server/assistant_api/scheduler.py`, `server/assistant_api/
http.py`, `.env.example`, config-catalog references,
`tests/test_scheduler.py` (fake clock injected — no sleeps in tests).
**Risks:** event-loop starvation (keep DB work off the loop via
`asyncio.to_thread` like the work manager's worker); the per-user runtime
cache must be reused (`cached_runtime_provider`), not rebuilt per fire.
**Acceptance:** fake-clock tests prove on-time fire, recurrence advance,
catch-up-with-lateness, missed-marking, and claim-once semantics.

## Phase 4 — Delivery paths

- [ ] `speak` items route through the runtime's nudge-shaped path so the
  response contract (face_state/speech/caption) and personality guards
  apply; the chat log records the fire.
- [ ] Delivery reality: mobile has no push channel — a fire lands in a
  per-user `pending_deliveries` queue; the live WebSocket (if connected)
  gets it immediately as an event; otherwise the next `/v1/message`,
  `/v1/nudge`, or new lightweight `GET /v1/deliveries` poll drains it with
  lateness named when material ("this was for 6pm — you're seeing it at
  6:40 because the app was closed").
- [ ] OS push notifications are explicitly OUT of v1 scope (needs Expo push
  infra + owner accounts); note it as the known gap in
  `docs/product/projects-and-tasks.md`.

**Files:** `server/assistant_api/scheduler.py`, `http.py`, `live.py`,
mobile `useBlobSession.ts` (drain on foreground + poll piggyback),
`blobApi.ts`, `tests/test_http_api.py`.
**Risks:** double-speak if both WS and poll deliver — delivery queue rows
are claimed once; the WS path marks them drained.
**Acceptance:** with no client connected, a fired reminder is waiting on the
next poll with truthful lateness; with WS connected, it arrives as an event.

## Phase 5 — Approval-aware scheduled connector actions

- [ ] A scheduled item whose `action` is a connector call executes through
  `ConnectorExecutor` under the user's stored credentials and CURRENT
  policy. Read-safe actions run and report. Approval-required actions do
  NOT run: the fire creates the approval request + a delivery ("your 9am
  repo check needs a yes") — approval at schedule-creation time is only
  valid if the owner explicitly granted "standing approval" (reuse the
  autopilot standing-permission registry shape; do not invent a second
  grant system).
- [ ] Failures write `last_result` truthfully and deliver the failure; a
  connector that got disconnected since scheduling refuses with the real
  connect step.

**Files:** `server/assistant_api/scheduler.py`,
`server/connectors/execution.py` (only if a scheduled-context flag is
needed), `tests/test_scheduler_actions.py`.
**Risks:** background credential use must never widen scope — the executor
path already enforces connection + policy; tests must prove a revoked
connection blocks a scheduled fire.
**Acceptance:** fake connector tests: read action fires and reports;
write action queues approval instead of executing; disconnected connector
refuses truthfully.

## Phase 6 — Mobile surfacing + phone rehearsal

- [ ] Deliveries render as normal turns (speech + content); nothing new
  visually beyond the lateness sentence. "What's scheduled" renders the
  list in `content`.
- [ ] Physical-phone LAN rehearsal: set a 2-minute reminder by voice, lock
  the phone, reopen after fire → delivery with lateness; keep app open →
  on-time spoken delivery through the normal voice path.

**Acceptance:** demo script passes on a physical phone; checklist +
`docs/product/mvp-demo.md` gain the scheduled-reminder step; save-file row.

## Owner decisions needed

- [ ] Default tick (30s?) and catch-up window (6h?).
- [ ] v1 recurrence vocabulary cap (proposed: at/daily/weekdays/weekly).
- [ ] Whether "standing approval for a scheduled write action" is allowed
  at all in v1, or every write fire asks (proposed: every fire asks).

## Validation rules

Full suite + `npm run check` per phase; scheduler tests use injected fake
clocks (no real sleeps); update `docs/checklist.md` (Small Goal 4, M10) and
the save file per landed phase; keep `docs/product/projects-and-tasks.md`
in sync in the same change that ships behavior.

## Kickoff prompt for a fresh agent

```text
Read AGENTS.md, docs/saves/current-handoff.md,
docs/product/projects-and-tasks.md, and
docs/plans/scheduler-and-routines-plan-2026-07-07.md. Work on dev only; do
not push; leave work uncommitted unless the owner says otherwise. Execute
the next unchecked phase in plan order (storage first). Check the autopilot
plan's migration-numbering note before creating the Supabase migration.
Update this plan's checkboxes and append a save-file Recent Message Log row when
you stop.
```
