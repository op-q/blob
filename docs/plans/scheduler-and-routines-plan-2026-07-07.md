# Scheduler And Routines Plan (reminders that actually fire)

Status: active — scoped subset (Phases 1–4) completed locally 2026-07-13 as
work order A of the morning-briefing sprint; see that plan's "Fable
architecture decision" section for the pinned defaults (migration 0019, 30s
tick, 6h catch-up, at/daily/weekdays/weekly, every write fire asks). Phases
5–6 stay out of this sprint.
Created by: Claude Fable plan session, 2026-07-07
Last updated: 2026-07-13

Read `AGENTS.md`, then `docs/saves/current-handoff.md`, then
`docs/product/projects-and-tasks.md` before working this plan. Work on `dev`
only; never push; owner commits. Update checkboxes here as work lands.

## Progress Checkpoint

- [x] Phase 1: durable scheduled-item storage (SQLite + Supabase mirror).
- [x] Phase 2: conversational capture → confirmed spec (no fake agreement).
- [x] Phase 3: the tick engine in the API process.
- [x] Phase 4: delivery paths (nudge speech, background work, honest lateness).
- [ ] Phase 5: approval-aware scheduled connector actions.
- [ ] Phase 6: mobile surfacing + phone rehearsal.

## Fable review — work order A (2026-07-13)

Reviewer: Claude Fable. Independently re-ran the full suite (527 OK, 0
skips, matching the implementation report) and verified the claim-once SQL,
timestamp-text comparability, catch-up semantics, entitlement coverage of
`/v1/deliveries` and the WS notification path, and that autopilot stop
phrases are NOT shadowed by the new schedule intercepts (all stop phrases
are bare; the cancel detector needs a "the "/" one"/schedule-noun marker).
The catch-up deviation (≥window misses deliver a truthful missed NOTICE
instead of a silent `missed` mark) is accepted — more honest than the
original spec. Verdict: **approve with two fixes**.

Findings, most severe first:

1. **CONFIRMED — DST-gap tick stall (fix before relying on the scheduler).**
   A recurring schedule whose local clock time falls inside a spring-forward
   gap (e.g. daily at 02:30 Europe/Stockholm; gap day 2027-03-28) makes
   `next_occurrence` raise `ScheduleParseError` from `valid_local_datetime`
   INSIDE `Scheduler.tick` (reproduced with a direct call). The raise aborts
   the whole tick; the poisoned item has the oldest `next_fire_at` so
   `due()` returns it first, and every subsequent tick dies at the same item
   — a total scheduling stall for all users lasting ~2 days, twice a year.
   `latest_occurrence_at_or_before` can raise the same way while scanning
   across a gap day. Fix shape: (a) wrap the per-item body of `tick` in
   try/except — write a truthful `last_result` and skip or pause the item,
   never abort the loop; (b) for recurrence candidates, treat a nonexistent
   local time as "no occurrence this day" (continue to the next day) instead
   of raising; keep the raise only for one-shot capture.
2. **CONFIRMED — cancel-detector overreach at the head of the pipeline.**
   `respond_to_schedule_intent` runs before every other intercept, and
   `is_schedule_cancel_request` matches on `startswith(cancel/delete/
   remove/stop) + contains("the "/" one"/…)`, so "delete the note about
   milk", "cancel the codex task", "stop the current task", and "remove the
   github connector" all get the canned "couldn't match that to an active
   reminder" reply instead of their real paths (probe-verified). Fix shape:
   require an explicit schedule noun (reminder/routine/scheduled) or a
   time-ish token in the cancel phrase; drop the bare "the "/" one" markers.
3. **PLAUSIBLE — WS client-event loss race (low).** When the delivery
   notification wins the `asyncio.wait`, the pending
   `websocket.receive_json()` task is cancelled; a client event that arrived
   in the same instant can be consumed by the cancelled task and lost. Fix
   later with one persistent reader task feeding a queue; not urgent at
   current traffic.
4. **PLAUSIBLE — RLS write policies are a Phase 5 precondition (owner
   decision).** `scheduled_items`/`pending_deliveries` grant authenticated
   users direct insert/update (the 0008 projects pattern this plan cited),
   but these rows will eventually carry connector `action` payloads, and a
   client can forge `pending_deliveries` rows. Contained today (the server
   refuses non-`speak` actions at fire time; server writes bypass RLS), but
   before Phase 5 lands either tighten to read-only-for-users (the 0014
   `account_access` pattern) or validate action provenance at fire time.
5. **Note — at-most-once delivery accepted.** The HTTP drain marks rows
   delivered before the response reaches the client, so a dropped connection
   loses that delivery. Chosen deliberately over double-speak; recorded here
   so nobody rediscovers it as a bug.

**Codex verification before review fixes (2026-07-13):** both confirmed
findings still reproduce in the current local worktree. `Scheduler.tick`
has no per-item exception boundary, and both recurrence helpers pass every
candidate through the raising `valid_local_datetime`; the cancel matcher still
accepts the bare `"the "` / `" one"` markers before the rest of runtime
routing. The one-shot parser uses that same validator and must keep rejecting a
nonexistent requested wall time. Findings 3–5 were also checked against the
current paths and remain deliberately unchanged: no WebSocket reader rewrite,
no migration/RLS edits, and no delivery acknowledgement redesign are part of
this fix.

**Review-fix resolution (2026-07-13):**

- [x] Recurrence scans skip nonexistent DST-gap wall times, while one-shot
  capture still rejects them; `Scheduler.tick` pauses a genuinely poisoned row
  with a truthful `last_result` and continues processing later due rows.
- [x] Schedule cancellation now requires a schedule noun or concrete clock
  token. Note/task/connector delete or stop phrases are left for their real
  routes.
- [x] Fake-clock regression coverage crosses Stockholm's 2027-03-28 gap,
  processes another due item, and proves the daily recurrence resumes on
  2027-03-29. No sleeps were added.

**Fable re-verification (2026-07-13):** both original repros re-run against
the fixed code. `next_occurrence` for daily 02:30 Europe/Stockholm across
the 2027-03-28 gap now returns the 03-29 occurrence instead of raising, and
all four overreach probe phrases ("delete the note about milk", "cancel the
codex task", "stop the current task", "remove the github connector") are no
longer intercepted while "cancel the 6pm reminder" / "cancel my daily
reminder" / "cancel the 6pm one" still are. Findings 1–2 are CLOSED;
findings 3–5 remain open as recorded above.

## Work order A verification (2026-07-13)

Codex Sol verified the Fable pins against the current `dev` worktree before
implementation:

- `0019` is the next free Supabase migration after
  `0018_dormancy_warning.sql`; the old duplicate-`0011` concern is gone.
- SQLite has no schedule or delivery tables/repositories yet, and the two
  scheduler env vars do not exist. `test_storage.py` also has no generic
  expected-table pin to update, contrary to the Fable anchor; work order A
  adds explicit scheduled-table and repository tests instead.
- The only current user time context is server-local
  `datetime.now().astimezone()` in `time_context_lines()`; there is no stored
  per-user timezone. V1 therefore uses the pinned server-local timezone default
  and confirms the fully resolved absolute time before persistence.
- `BackgroundWorkManager` has no API startup loop to mirror; it starts one
  daemon thread per requested run. The scheduler instead gets the pinned
  API-owned asyncio lifecycle task, with blocking SQLite work moved through
  `asyncio.to_thread`.
- The live WebSocket currently sends only in response to client events. Honest
  immediate delivery therefore needs a notifier/wait seam in the HTTP stream;
  disconnected clients use the durable `pending_deliveries` drain.
- Phase 5 remains out of scope. Phases 1-4 fire `speak` actions only and refuse
  unsupported scheduled action kinds, so no scheduled connector write can
  auto-run. The pinned per-fire approval rule remains the Phase 5 contract.
- The adopted Phase 1 schema is user-owned and has no `project_id`, despite the
  morning plan's broader user/project-set trigger wording. Project association
  remains part of the briefing/task integration work; this slice does not fake
  project scope.
- The API scheduler query/tick stays off the event loop with
  `asyncio.to_thread`. The WebSocket's short claim-and-drain transaction stays
  synchronous before it emits events; moving that claim into a worker thread
  caused the fake-WebSocket shutdown path to hang. The durable claim remains
  atomic, and no real-time sleeps were added.

## Context (verified against source 2026-07-07)

This was Blob's most user-visible honesty gap at plan creation:

- "remind me at 6pm" previously refused truthfully; temporal `remember` notes
  previously carried a no-scheduler disclaimer (landed 2026-07-07). Honest,
  but the product promise was unmet.
- The generic routine reflex offered "a note or a routine spec" and a pending
  routine state machine existed in runtime reflex state (GLOBAL_ROUTINE), but
  nothing persisted a firing schedule and nothing ticked.
- There was no storage substrate: `grep -rn routine server/storage/database.py`
  returned no hits. Task capsules (`task_capsules`, `task_run_entries`) were
  the pattern to follow, not the thing to reuse (capsules hold working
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

- [x] New table `scheduled_items` (SQLite `server/storage/database.py` via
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
- [x] Repository: create/list/cancel/pause/due-query (`due(now)` returns
  active items with `next_fire_at <= now`), advance (`mark_fired` computes
  the next occurrence or completes one-shots).
- [x] RLS on the Supabase table per the 0007/0008 pattern.

**Files:** `server/storage/database.py`, `server/storage/repositories.py`,
`supabase/migrations/00XX_scheduled_items.sql`, `tests/test_storage.py`
(expected-table drift test WILL need updating — same trap as `local_tts`).
**Risks:** schema churn later; keep `schedule` JSON so new recurrence kinds
don't need migrations. Keep SQLite and Supabase conceptually aligned.
**Acceptance:** round-trip + due-query + advance tests green; restart
survival proven by reopen-DB test.

## Phase 2 — Conversational capture → confirmed spec

- [x] Extend the existing routine/reminder intent paths: temporal "remind
  me ..." phrases parse into a DRAFT spec (time, recurrence, what to say);
  Blob repeats the spec back ("6pm today: 'call mom'. Lock it in?") and
  persists only on explicit confirmation — reusing the pending-confirmation
  reflex-state pattern (like pending connector/routine flows).
- [x] Time parsing is server-owned and deterministic for v1 phrases
  ("at 6pm", "tomorrow at 9", "every morning", "every weekday at 8:30");
  anything unparseable gets a truthful "give me a concrete time" — the
  MODEL never invents a schedule (extends the never-invent-time rule).
- [x] Replace the former no-scheduler disclaimer with the real flow
  in the same change (grep for the string; it must not survive).
- [x] Cancel/list in conversation: "what's scheduled?", "cancel the 6pm one"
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

- [x] A single scheduler loop owned by `ApiApplication` (asyncio task in
  `http.py` startup, mirroring `BackgroundWorkManager`'s lifecycle): every
  tick (env `BLOB_SCHEDULER_TICK_SECONDS`, default 30) query due items
  across users, claim each atomically (UPDATE ... WHERE status='active' AND
  next_fire_at <= now — no double-fire when a future second process exists),
  fire, advance.
- [x] Catch-up policy on startup: items missed while the server was down
  fire once with lateness named if < `BLOB_SCHEDULER_CATCHUP_MAX` (default
  6h) old, else mark `missed` with `last_result` — never a silent skip,
  never a burst replay of every missed recurrence (fire the latest missed
  occurrence only).
- [x] Every fire is a retryable job transition, not an in-memory hope:
  `pending -> processing -> done|failed|waiting`, with `attempts`,
  `run_after`, and `last_error`. A failed fire schedules a later retry or
  marks the item failed with a user-visible delivery; no silent drops.
- [x] Terminal process: no tick engine in v1 (API-only); the terminal reads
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

- [x] `speak` items route through the runtime's nudge-shaped path so the
  response contract (face_state/speech/caption) and personality guards
  apply; the chat log records the fire.
- [x] Delivery reality: mobile has no push channel — a fire lands in a
  per-user `pending_deliveries` queue; the live WebSocket (if connected)
  gets it immediately as an event; otherwise the next `/v1/message`,
  `/v1/nudge`, or new lightweight `GET /v1/deliveries` poll drains it with
  lateness named when material ("this was for 6pm — you're seeing it at
  6:40 because the app was closed").
- [x] OS push notifications are explicitly OUT of v1 scope (needs Expo push
  infra + owner accounts); note it as the known gap in
  `docs/product/projects-and-tasks.md`.

**Files:** `server/assistant_api/scheduler.py`, `http.py`, `live.py`,
mobile `useBlobSession.ts` (drain on foreground + poll piggyback),
`blobApi.ts`, `tests/test_http_api.py`.
**Implementation note:** no mobile source changed in work order A. The existing
client already consumes normal WebSocket response events and the normal nudge
response shape, so immediate and reconnect delivery use those seams. Explicit
foreground polling and phone rehearsal remain Phase 6.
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

- [x] Default tick = 30s and catch-up window = 6h.
- [x] v1 recurrence vocabulary = at/daily/weekdays/weekly.
- [x] No standing approval for a scheduled write action in v1; every fire
  asks once Phase 5 enables connector actions.

## Validation rules

Full suite + `npm run check` per phase; scheduler tests use injected fake
clocks (no real sleeps); update `docs/checklist.md` (Small Goal 4, M10) and
the save file per landed phase; keep `docs/product/projects-and-tasks.md`
in sync in the same change that ships behavior.

## Kickoff prompt for a fresh agent

```text
Read AGENTS.md, docs/saves/current-handoff.md,
docs/product/projects-and-tasks.md,
docs/plans/scheduler-and-routines-plan-2026-07-07.md, and the "Fable
architecture decision" section of
docs/plans/morning-briefing-plan-2026-07-08.md (work order A pins the
defaults: Supabase migration 0019 + SQLite mirror, 30s tick / 6h catch-up
envs, at/daily/weekdays/weekly recurrence JSON, no default time anywhere,
claim-once fires, pending_deliveries with lateness named, every scheduled
write fire asks). Verify each pinned claim against the current repo before
building; record material deviations in the plan. Execute Phases 1-4 in
order (storage -> capture -> tick -> delivery); Phases 5-6 are out of
scope this sprint. Scheduler tests use injected fake clocks, no sleeps.
Work stays local on dev or a topic branch; never push; owner commits. Run
.venv/bin/python scripts/agent_preflight.py before finishing, update both
plans' checkboxes, and append a save-file Recent Message Log row.
```
