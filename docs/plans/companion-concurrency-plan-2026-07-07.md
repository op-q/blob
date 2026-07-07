# Companion Concurrency Plan (talking while working, many threads, one voice)

Status: proposed
Created by: Claude Fable plan session, 2026-07-07
Last updated: 2026-07-07

Read `AGENTS.md`, `docs/saves/current-handoff.md`, and
`docs/product/companion-thesis.md` before working this plan. Work on `dev`
only; never push; owner commits. Update checkboxes as work lands.

This is frontier Track 1 ("infinite pile, tiny interface") turned into an
executable plan. The bet: many concurrent background threads behind ONE
personality-stable, truthful conversation — no dashboards, no agent panels.

## Progress Checkpoint

- [ ] Phase 1: measure, then unlock read-only concurrency.
- [ ] Phase 2: live acknowledgements with real substance (kill the canned ack).
- [ ] Phase 3: multiple named threads in one conversation.
- [ ] Phase 4: proactive completion follow-ups through the nudge path.
- [ ] Phase 5: the scripted 10-minute evidence run (blind log review).

## Context (verified against source 2026-07-07)

- `BackgroundWorkManager` (`server/assistant_api/background_work.py`) holds
  a GLOBAL `_execution_lock` (L39, used L92): all background runs serialize,
  and a foreground turn during a run waits on the same runtime. One work
  run at a time is the current ceiling.
- The immediate ack for backgrounded turns is canned; mobile polls
  `GET /v1/work/{id}` and shows a status line (landed); the final response
  is spoken when polling sees completion.
- Failure marking is honest now (error-face/needs_connect final responses
  finish `failed` — landed 2026-07-07).
- Assets that protect the feel: `speech`/`content` split (personality never
  garbles data), post-model truthfulness guards, `response_source`
  observability, chat logs, task capsules, `turns.py` floor-control
  primitives (built for voice, reusable for "should Blob interject?").

Why this is hard: concurrency here is a CHARACTER problem wearing an
engineering costume. A runtime is per-user cached and stateful
(history/pending flows); parallel runs race on that state, SQLite writes
race on one connection, and two finished runs both want the floor at once.
Solving it with queues is easy — solving it while Blob stays one coherent
creature ("your PR check finished — also, still digging on the notes
thing") is the product.

## Concurrency rules (fixed)

- The SERVER decides who has the floor; finished work never interrupts
  mid-speech (extend `turns.py` decisions, not client heuristics).
- Read-only work parallelizes first; anything write-classed or
  approval-gated keeps serializing until proven safe.
- Every concurrent thread is user-visible ON REQUEST ("what are you working
  on?") but never as a permanent panel — conversation only.
- Truthfulness guards run on every lane; a background result is never
  summarized beyond what the `ServiceResult`/response actually says.

## Phase 1 — Measure, then unlock read-only concurrency

- [ ] Instrument first (evidence bar: numbers before changes): timestamp
  turn latency while a background run is active vs idle; log to chat logs;
  record baseline in this plan.
  - Baseline (fill in): foreground turn during active run: ____ ms;
    idle: ____ ms.
- [ ] Classify runs at creation: `read_only` (conversation, list/show,
  search, STT, ask_code) vs `stateful` (anything routing to connector
  writes, approvals, project/task mutation).
- [ ] Replace the global lock: `read_only` runs execute on a snapshot
  (runtime method that does not mutate shared reflex state) and run
  concurrently (bounded pool, env `BLOB_WORK_MAX_PARALLEL`, default 3);
  `stateful` runs keep the serial lock.
- [ ] SQLite safety: confirm every repository write in the read-only lane
  really is absent; add an assertion seam in dev mode
  (`BLOB_DEV=1` raises on write from a read-only run).
- [ ] Live-session safety before scaling the pile: signed session/user binding
  for joins, exact origin allow-listing, connection-attempt and active-WS caps,
  per-user thread caps, heartbeat/idle timeouts, bounded recent work replay,
  and stable error codes. Redis fanout is allowed later, but store the work
  result/event before broadcasting so reconnects can recover.

**Files:** `server/assistant_api/background_work.py`,
`server/assistant_api/runtime.py` (snapshot seam),
`server/assistant_api/live.py`, `server/assistant_api/http.py`,
`tests/test_background_work.py`, `.env.example`, config-catalog references.
**Risks:** hidden state mutation in "read" paths (history append IS a
mutation — decide: read-only runs append their turn to history only at
completion, under the lock, in arrival order). Model provider concurrency
(Ollama single-GPU serializes anyway — the pool must not assume provider
parallelism; it bounds queueing, not model speed).
**Acceptance:** with a slow fake provider, two read-only runs overlap
(wall-clock proof in test), a stateful run still serializes, and the
foreground turn latency during a background run drops to idle levels.

## Phase 2 — Live acknowledgements with substance

- [ ] Kill the canned ack: the immediate response for a backgrounded turn
  is generated from real state — what was understood, which thread it
  joined, what else is in flight ("on it — that's the third thing in the
  pile; the repo check should land first").
- [ ] Keep it cheap: template + real fields (thread names, counts), NOT a
  model round-trip (latency budget: the ack must beat the model to the
  phone).
- [ ] `response_source` marks these `server` honestly.

**Files:** `background_work.py`, `runtime.py`, `tests/test_background_work.py`.
**Acceptance:** two queued runs produce two DIFFERENT truthful acks naming
real thread state; shakeout probe lane added.

## Phase 3 — Multiple named threads in one conversation

- [ ] Work runs get short server-owned names at creation (derived from the
  ask: "repo check", "notes sweep") stored on the run; "what are you
  working on?" answers deterministically from live runs + task capsules in
  `content` (voice stays character).
- [ ] Addressing by name: "drop the notes sweep", "how's the repo check?"
  → deterministic routing to cancel/status of that run (cancel =
  cooperative flag the worker checks between steps; no thread kill).
- [ ] Thread count cap surfaces truthfully ("pile's full — three things
  running; want me to queue this behind them?").

**Files:** `background_work.py`, `runtime.py` intent routing,
`apps/mobile` turn panel shows the active-thread count line (small),
`tests/test_background_work.py`, `tests/test_runtime.py`.
**Risks:** name collisions (suffix -2); intent collision with project/task
phrases (regression probes).
**Acceptance:** 3 concurrent fake runs, each nameable, queryable, and
cancellable by phrase; mobile shows the count.

## Phase 4 — Proactive completion follow-ups

- [ ] A finished background run may claim the floor when the user is idle:
  route through the EXISTING nudge/delivery machinery (scheduler plan
  Phase 4 pending-deliveries queue if landed; else the idle-nudge path) so
  voice-safety and mic rules hold.
- [ ] Floor rules: never mid-user-speech, never mid-Blob-speech, at most
  one follow-up per idle window; the rest wait to be drained ("also, two
  more things finished — want them?").
- [ ] Failures follow up too, honestly ("the repo check died: bad PAT").

**Files:** `background_work.py`, `http.py`/`live.py` event plumbing,
`useBlobSession.ts` (an unsolicited work-complete event speaks like a
nudge), tests.
**Acceptance:** phone-visible: ask for slow work, chat about something
else, get the spoken follow-up at the next natural gap — no interruption
mid-sentence.

## Phase 5 — The evidence run (result bar from the frontier track)

- [ ] Script a 10-minute session: ≥3 concurrent background threads
  (fake-slow where needed) while holding continuous conversation, on a
  physical phone over LAN.
- [ ] Blind review: someone (or a fresh agent with no session context)
  reads the chat log and hunts for ONE untruthful or out-of-character
  turn. Zero found = result; any found = failure-log entry + fix before
  claiming.
- [ ] Record the run + verdict in `docs/validation/` and mirror to
  checklist/save file.

**Owner decisions needed**

- [ ] `BLOB_WORK_MAX_PARALLEL` default (proposed: 3).
- [ ] Whether proactive follow-ups may speak while the mic is closed
  (knocked out) or only queue (proposed: queue only — knockout means quiet).

## Kickoff prompt for a fresh agent

```text
Read AGENTS.md, docs/saves/current-handoff.md,
docs/product/companion-thesis.md, and
docs/plans/companion-concurrency-plan-2026-07-07.md. Work on dev only; do
not push; leave work uncommitted unless the owner says otherwise. Execute
the next unchecked phase — Phase 1 starts with MEASUREMENT; record the
baseline numbers into the plan before changing the lock. Update this plan's
checkboxes and append a save-file Recent Message Log row when you stop.
```
