# Token-Aware Delegation Plan (banked work, dispatched on resets)

Status: proposed
Created by: Claude Fable plan session, 2026-07-07
Last updated: 2026-07-07

Read `AGENTS.md`, `docs/saves/blob-version-history.md`, and the owning spec
`docs/product/token-aware-delegation.md` (owner durable decision,
2026-07-04) before working this plan. Work on `dev` only; never push; owner
commits. Update checkboxes as work lands.

Dependency note: Phases 3–4 want the scheduler from
`docs/plans/scheduler-and-routines-plan-2026-07-07.md` (dispatch-on-reset is
a scheduled fire). Phases 1–2 are independent and can land first.

## Progress Checkpoint

- [ ] Phase 1: budget-signal capture (429s, headers, user statements).
- [ ] Phase 2: banked work orders (durable, conversational).
- [ ] Phase 3: dispatch-on-reset engine.
- [ ] Phase 4: reporting + away summary integration.

## Context (verified against source 2026-07-07)

The owner's stated model: the user banks work ("when Codex tokens reset,
have it refactor X"), Blob LEARNS each connector's token window from real
signals (429 responses, rate-limit headers, user-stated plans — "my Codex
resets at midnight"), and dispatches banked orders as capacity arrives.
Hard rules from the spec: no speculative spending, approvals are NOT
weakened at dispatch time, one activity row per dispatch.

What exists: `ConnectorExecutor` (all real calls flow through it),
`ServiceResult` statuses, the autopilot activity log (migration 0011) as
the dispatch-record pattern, task capsules for work state,
`BackgroundWorkManager` for async execution. What does NOT exist: any
rate-limit/budget signal capture, any banked-order store, any reset clock.

Why this is hard: token windows are OBSERVED, not documented — providers
change them; signals are sparse (a 429 tells you "now is bad", not "when is
good"); user statements are authoritative but informal; and dispatching
someone's paid credits while they sleep is the highest-trust action Blob
has — it must be conservative, auditable, and easy to halt.

## Trust rules (fixed)

- A banked order stores WHAT and UNDER WHICH approval terms at banking
  time; write-class actions still create approval requests at dispatch
  unless a standing grant explicitly covers them (reuse the autopilot
  permission registry — one grant system, not two).
- No speculative spending: Blob never "tries a call to see if tokens are
  back" on paid connectors; it acts on window knowledge or explicit user
  go-ahead.
- Every dispatch writes one activity row (task, connector, trigger reason,
  result) — the away summary must be able to say "I spent your Codex reset
  on X because you banked it".

## Phase 1 — Budget-signal capture

- [ ] Teach `ConnectorExecutor` (or a thin wrapper it calls) to record
  budget signals per (user, connector): HTTP 429 / `rate_limit` style
  failures with their `Retry-After`/reset headers when present; provider
  error strings that clearly mean quota (Codex/OpenAI "insufficient_quota");
  timestamps.
- [ ] New table `connector_budget_signals` (SQLite + Supabase migration,
  next free number — see the numbering note in the autopilot plan):
  `user_id`, `connector`, `signal_kind` (`throttled` | `quota_exhausted` |
  `reset_hint` | `user_stated`), `observed_at`, `reset_at` (nullable),
  `raw_detail`.
- [ ] Conversational capture of user statements ("my codex resets at
  midnight") → `user_stated` signal with a confirmed spec (same
  confirm-before-persist pattern as the scheduler plan) — user statements
  OUTRANK inferred signals.
- [ ] A derived, queryable view: `current_window(user, connector)` →
  `open` | `closed_until <ts>` | `unknown`, deterministic from signals
  (latest authoritative wins: user_stated > reset header > quota error
  heuristic > nothing).

**Files:** `server/connectors/execution.py`, `server/storage/database.py` +
`repositories.py`, `supabase/migrations/`, `server/assistant_api/runtime.py`
(capture intent), `tests/test_budget_signals.py`.
**Risks:** over-inferring from one 429 (a throttle is not a day-quota) —
signal kinds stay distinct and `unknown` is an honest, common answer.
**Acceptance:** fake-connector tests produce signals for each kind;
`current_window` returns the documented precedence; "when do my Codex
tokens reset?" answers from real signals or says it does not know.

## Phase 2 — Banked work orders

- [ ] New table `banked_work_orders`: `user_id`, `connector`, `order_text`
  (verbatim ask), `packet` (JSON: the same delegation-packet shape the
  autopilot uses), `approval_terms` (`ask_at_dispatch` | grant reference),
  `status` (`banked` | `dispatched` | `done` | `failed` | `cancelled`),
  `created_at`, `dispatched_at`, `result_summary`.
- [ ] Conversational banking: "when codex resets, have it <task>" →
  confirm-back → persist; list/cancel by conversation ("what's banked?",
  "cancel the refactor one"); results in `content`.
- [ ] Banking is NOT execution: nothing runs at banking time; the order
  stores enough context (project, task capsule reference) to survive days.

**Files:** storage pair + migration, `runtime.py` intent routing,
`tests/test_banked_orders.py`.
**Risks:** stale context at dispatch (project moved on) — the packet
snapshot plus a dispatch-time freshness line ("banked 3 days ago") keeps it
honest.
**Acceptance:** bank → list → cancel round-trip by phrases; suite green.

## Phase 3 — Dispatch-on-reset engine

- [ ] A scheduler-fired check (reuse `scheduled_items` with kind
  `budget_dispatch`, or a dedicated tick inside the scheduler loop): when
  `current_window(user, connector)` transitions to `open` and banked orders
  exist → dispatch the OLDEST order through the existing execution path
  (`ConnectorExecutor` / codex do-loop / autopilot executor for repo work),
  one at a time per connector (no burst), honoring approval terms at
  dispatch time.
- [ ] A dispatch that hits `throttled`/`quota` immediately re-banks the
  order (status back to `banked`, signal recorded, no retry storm —
  next window attempt).
- [ ] Kill switch: "stop banked work" / env `BLOB_BANKED_DISPATCH=off`
  halts dispatching without deleting orders.

**Files:** `server/assistant_api/scheduler.py` (from the scheduler plan),
`server/autopilot/executor.py` seam reuse, `tests/test_banked_dispatch.py`.
**Risks:** double-dispatch across restarts — claim-once semantics on the
order row (same UPDATE-claim pattern as scheduled items); paid-spend bugs
are trust-fatal, so fake connectors only in tests and a live proof gated on
the owner watching.
**Acceptance:** fake-clock + fake-connector test: window closed → nothing;
window opens → exactly one dispatch, one activity row; quota hit → re-bank;
kill switch halts.

## Phase 4 — Reporting + away summary

- [ ] Dispatch rows feed the same away-summary path as autopilot activity
  ("while you were away: dispatched your banked Codex refactor at 00:04,
  checks green, committed locally").
- [ ] "What did you spend my tokens on?" answers deterministically from
  activity rows in `content`.
- [ ] Update `docs/product/token-aware-delegation.md` boxes + checklist
  M10 mirror + save row per landed phase.

**Acceptance:** the M10 checklist line for banked dispatch checks off with
a live-verified (owner-watched) first real dispatch.

## Owner decisions needed

- [ ] Which connector proves it first (proposed: `codex_cloud` — the signal
  vocabulary is known and the do-loop exists).
- [ ] Whether any standing grant may cover write-class banked work in v1
  (proposed: no — every write dispatch asks, matching the scheduler plan).
- [ ] Default `BLOB_BANKED_DISPATCH` (proposed: off until the first
  owner-watched live proof passes).

## Kickoff prompt for a fresh agent

```text
Read AGENTS.md, docs/saves/blob-version-history.md,
docs/product/token-aware-delegation.md, and
docs/plans/token-aware-delegation-plan-2026-07-07.md. Work on dev only; do
not push; leave work uncommitted unless the owner says otherwise. Execute
the next unchecked phase (Phase 1 and 2 do not need the scheduler; check
the scheduler plan's progress before starting Phase 3). Update this plan's
checkboxes and append a save-file Message Log row when you stop.
```
