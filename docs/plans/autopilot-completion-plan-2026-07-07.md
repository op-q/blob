# Autopilot Completion Plan (Milestone 12: merge, wire, enforce)

Status: active (started 2026-07-08; Phases A and C done)
Created by: Claude Fable plan session, 2026-07-07
Last updated: 2026-07-08

Read `AGENTS.md`, then `docs/saves/current-handoff.md`, then
`docs/product/autopilot.md` (the never-touch spec — itself owner-gated)
before working this plan. Work on `dev` only; never push; owner commits
unless told otherwise. Update every finished item from `[ ]` to `[x]` in
this file as you land it, and add blocker notes inline.

## Progress Checkpoint

- [x] Phase A (2026-07-08): reconciled the Fable patch and retired it. All
  four intents accounted for: (1) sprint-first ranking ported in Phase C;
  (2) never-touch classification — backlog now carries a guardrails-backed
  `protected` field (patch parity); (3) thread-based loop — kept dev's
  conversational shape, the patch's five cycle-execution tests are recorded
  as Phase B test intent below; (4) runtime/bootstrap wiring — dev's kept,
  the patch's owner-gating test recorded as Phase E test intent below.
  Patch + demo log deleted.
- [~] Phase B (2026-07-08): loop → executor wired. `AssistantRuntime` now
  takes an optional `autopilot_executor` seam; when attached, the start
  phrase runs `run_autopilot_cycles` — build packet → `AutopilotExecutor`
  → checks gate → local commit → durable activity row → settle task capsule
  → choose next unattempted backlog task (`select_autopilot_candidate` gained
  an `exclude` set) or stop after `BLOB_AUTOPILOT_MAX_CYCLES` (default 1).
  Truthful failure/blocked/no-changes stops the loop without thrash and
  records why + the revert. All five preserved patch test intents landed in
  `tests/test_autopilot_loop.py` plus a real-git end-to-end. Bootstrap
  attaches a real executor only when `BLOB_AUTOPILOT_CODEX_CMD` is set (off by
  default; packet-only otherwise). REMAINING in B: background-lane dispatch
  (runtime runs the cycle inline today — the app owns `BackgroundWorkManager`,
  so non-blocking dispatch + work-run event surfacing is the next slice) and
  output-only packet mode in the executor (for the broken-bubblewrap machine).
- [x] Phase C (2026-07-08): sprint-first ranking in the landed backlog.
  Section-aware parsing (Current Sprint items first — suffixed headings
  handled — then Milestones; other sections ignored), multi-line item
  joining, numbered FOLLOW-UPS splitting, `protected` classification via
  `guardrails.is_protected_path`, chooser skips owner-gated/protected with
  the skip count recorded in the activity reason. Regression tests ported
  into `tests/test_autopilot_backlog.py`.
- [ ] Phase D: reviewer pass before commit.
- [x] Phase E (2026-07-08): owner-scoping + grant UX. Start phrase and away
  summary now refuse a non-owner when `BLOB_AUTOPILOT_OWNER_USER_ID` is
  configured (`autopilot_owner_mismatch`); with no owner set the surface stays
  single-user, matching the loop's long-standing behavior. Standing grants run
  over conversation: "you may push" → owner-only approval-style confirmation →
  recorded only on "yes"; "revoke push" is immediate; "what can autopilot do"
  lists active grants. The model never records a grant. Grant/revoke keep the
  strict `current_user_is_autopilot_owner` check (a configured owner match),
  preserving the existing `/autopilot grant` command contract. Tests in
  `tests/test_autopilot_loop.py::AutopilotOwnerScopingTests`. Known sharp edge
  (noted for Phase F review): the standalone "push"/"pr" keyword match can
  misfire on unrelated speech, but the confirmation gate + owner-scoping keep
  the blast radius to a declinable prompt.
- [ ] Phase F: the away-session demo (Definition of Done).
- [ ] Owner decision recorded: duplicate `0011_*` migration numbering.

## Context (verified against source 2026-07-07)

The autopilot is Blob's hardest live problem (owner-stated): "keep improving
yourself while I'm away" with guardrails enforced in code, not prompts.

What exists on dev now (all committed):

- `server/autopilot/guardrails.py` — never-touch path guard (campaign
  Phase 1 shape).
- `server/autopilot/backlog.py` — chooser with `owner_gated` +
  guardrails-backed `protected` classification and sprint-first ranking
  (Current Sprint items first, suffixed headings handled; Phase C landed
  2026-07-08).
- `server/autopilot/loop.py` — conversational state machine; runtime holds
  `AutopilotLoopState` (`runtime.py` ~L158, start/stop phrases ~L2903,
  ~L3003). The loop chooses + packets + logs; it does NOT execute.
- `server/autopilot/executor.py` — guarded delegate dispatch (clean-tree +
  branch guard, per-path guardrail check, check-command gate before commit,
  truthful revert, never pushes). NOT imported by `runtime.py` — nothing
  calls it in conversation yet.
- `server/autopilot/summary.py` — away report from persisted rows.
- Storage: `AutopilotActivityRepository` + `AutopilotPermissionRepository`
  (`server/storage/repositories.py` ~L920, ~L996); migrations
  `0011_autopilot_activity_log.sql` and `0012_autopilot_permission_grants.sql`.
- Env knobs: `BLOB_AUTOPILOT_OWNER_USER_ID`, `BLOB_AUTOPILOT_CODEX_CMD`,
  `BLOB_AUTOPILOT_CHECK_CMD` (see config catalog reference).

Retired asset (2026-07-08): `docs/saves/fable-autopilot-2026-07-06.patch`
(base 8ccddc8) was reconciled in Phase A and deleted along with its demo
log. Everything useful was ported (Phase C ranking/classification, backlog
and conversational loop tests) or recorded as test intent in Phases B and
E above; nothing else remained that dev had not independently landed.

Known machine fact: `codex exec`'s bubblewrap sandbox cannot start on the
owner's machine (user-namespace restriction). Delegation must support
output-only packets (agent returns a diff/files in text; executor applies
and validates) or a claude delegate with an owner permission grant.

Found while planning: TWO migrations share the `0011_` prefix
(`0011_autopilot_activity_log.sql`, `0011_profile_current_project.sql`).
Supabase orders by full filename so behavior is deterministic, but the
numbering collision breaks the "numbering continues" convention and risks a
future collision landing out of order. Renaming an existing migration is on
the never-touch list (migrations are owner-gated) — record the owner's
decision below; do not rename unilaterally.

## Hard fences (from the campaign skill; pre-blocked wrong paths)

- Prompt-only guardrails are the PROBLEM, not a solution. Any phase that
  ends with "we tell the agent not to" has failed its gate.
- The model never owns a permission decision; server code checks grants.
- No CRUD dashboard for backlog/log; conversation + temporary components.
- No new branches, no pushes during autopilot runs; local dev commits only,
  push/draft-PR only under a stored explicit grant.
- Never widen never-touch or standing permissions in code defaults.

## Phase A — Reconcile the Fable patch, then retire it

- [ ] Diff the patch's four intents against what dev now has:
  1. sprint-first ranking (MISSING on dev — port in Phase C),
  2. never-touch classification in backlog (PRESENT as `owner_gated` —
     verify parity of the classification lists, port missing cases),
  3. thread-based loop (dev landed a conversational state machine instead —
     decide: keep dev's shape; extract only test cases),
  4. runtime/bootstrap wiring (dev has its own; extract only what Phase B
     needs).
- [ ] Port any test cases from the patch's four test files that the landed
  tests do not already cover (read `tests/test_autopilot_*.py` first).
- [ ] Delete `docs/saves/fable-autopilot-2026-07-06.patch` and
  `docs/saves/fable-autopilot-demo-2026-07-06.log` in the same change that
  ports the last useful piece, with a save-file row saying exactly what was
  ported and what was dropped. A patch nobody can apply is debt, not backup.

**Files:** `server/autopilot/backlog.py`, `tests/test_autopilot_*.py`,
`docs/saves/` (deletions).
**Risks:** silently losing patch intent — mitigate by listing all four
intents in the save row with port/drop status.
**Acceptance:** patch file gone; every intent accounted for in writing.

## Phase B — Wire loop → executor (a cycle actually executes)

- [x] Give `AssistantRuntime` an optional `autopilot_executor` seam
  (constructor-injected, like reasoning providers) so tests inject a fake.
- [x] When the loop is active and a task is chosen: build the delegation
  packet (existing `/task packet` content), dispatch through
  `AutopilotExecutor`, run the check-command gate, commit locally on green,
  write the Phase-2 activity row (files/checks/review/commit/next), then
  choose the next task or stop after N cycles (env
  `BLOB_AUTOPILOT_MAX_CYCLES`, default 1 until trust grows).
- [ ] Dispatch must run in the background lane (`BackgroundWorkManager`),
  never blocking the conversation; progress lines surface as work-run
  events, and "stop" interrupts between cycles. STILL OPEN — the runtime runs
  the cycle inline today; the app owns the work manager, so this is the next
  slice. The between-cycle stop *semantics* are already implemented and
  tested (`run_autopilot_cycles` re-checks `autopilot_loop.active` before
  dispatching the next cycle).
- [ ] Output-only packet mode: `BLOB_AUTOPILOT_CODEX_CMD` unset or sandbox
  broken → executor runs the packet through the delegate in
  "return files as fenced blocks" mode and applies them itself (guardrail
  check per applied path), matching the machine fact above. STILL OPEN — an
  executor enhancement independent of the wiring; the wiring is proven with a
  workspace-write-style delegate (real-git test).
- [x] Truthful failure: delegate error / checks red / guard rejection →
  activity row records `failed` + reason, tree reverted, Blob says so.

Test intent preserved from the retired Fable patch (port these behaviors
to whatever cycle-runner shape Phase B lands; the patch's `AutopilotLoop`
class shape is NOT binding):

- one cycle records an activity row whose `next_planned_task` is the next
  backlog candidate (empty when the backlog is exhausted);
- the loop runs successive cycles until the backlog is exhausted;
- a failed/blocked cycle stops the loop (no thrash) and the review_result
  says so;
- "stop" during a running cycle halts BEFORE the next cycle starts (the
  in-flight cycle finishes; nothing new dispatches);
- a failed cycle's activity fields are truthful: empty commit hash,
  review_result mentions the failure and the revert.

**Files:** `server/assistant_api/runtime.py`, `server/autopilot/loop.py`,
`server/autopilot/executor.py`, `server/assistant_api/bootstrap.py`,
`tests/test_autopilot_loop.py`, `tests/test_autopilot_executor.py`.
**Risks:** the executor touching the real repo during tests — keep the
existing real-git-in-tmpdir test pattern; never point tests at the working
tree. Runtime-cache interaction: the loop state lives on the per-user cached
runtime; a restart mid-cycle must fail safe (activity row remains truthful).
**Tests/commands:** `.venv/bin/python -m unittest tests.test_autopilot_loop
tests.test_autopilot_executor`, then full suite + `npm run check`.
**Acceptance:** with a fake delegate, "keep improving yourself while I'm
away" → one full choose→delegate→validate→commit→log cycle in a temp git
repo, then a truthful stop.

## Phase C — Sprint-first ranking (port from patch intent)

- [ ] Backlog ranks: Current Sprint unchecked items first (in checklist
  order), then milestone items, then save-file FOLLOW-UPS; `(owner)`-marked
  and never-touch-classified items are listed but skipped with reason
  `owner-gated`.
- [ ] Fix the sprint-heading-suffix bug the Fable session found (sprint
  items ranked below milestones when the heading had a suffix) — port its
  regression test.

**Files:** `server/autopilot/backlog.py`, `tests/test_autopilot_backlog.py`.
**Acceptance:** fixture checklist with a sprint section + suffixed heading →
sprint items rank first; owner-gated fixture item is skipped with a recorded
reason.

## Phase D — Reviewer pass before commit

- [ ] After checks pass and before the local commit, run a review step
  distinct from the implementing delegate: a second reasoning call with a
  review-only system contract (no conversation state) receiving the diff +
  packet, returning structured `approve` / `reject reasons`.
- [ ] Reject → truthful revert + `failed_review` activity row. No retry
  loop in v1 (one attempt, honest failure beats thrash).
- [ ] The reviewer NEVER expands scope: it may only approve/reject the
  presented diff. Approving is not a grant; guard checks still ran per path.
- [ ] Offline/keyless behavior: no reviewer provider configured →
  `BLOB_AUTOPILOT_REVIEW=off|required` decides (default `required`: loop
  refuses to commit and says why — safety defaults to strict).

**Files:** new `server/autopilot/reviewer.py`, `server/autopilot/executor.py`,
`.env.example`, config-catalog references, `tests/test_autopilot_reviewer.py`.
**Risks:** reviewer rubber-stamping (adversarial test: planted bad diff that
touches a protected path via sneaky relative path must be caught by GUARD
regardless of reviewer verdict — defense in depth, per the frontier skill's
adversarial-refutation bar).
**Acceptance:** fake reviewer approve → commit; reject → revert + honest row;
guard catches a protected write even when the fake reviewer approves.

## Phase E — Owner-scoping + grant UX proof

- [x] Verify every loop/executor/grant entry point resolves the owner:
  `BLOB_AUTOPILOT_OWNER_USER_ID` (fallback `ASSISTANT_OPERATOR_USER_ID`)
  gates who can start the loop, grant/revoke standing permissions, and
  receive away summaries. Non-owner users get a truthful refusal.
  (Test landed: a non-owner start attempt is refused with an "owner" mention
  and the loop is NOT started — `autopilot_owner_mismatch` gates start +
  summary; grant/revoke keep the strict `current_user_is_autopilot_owner`.)
- [x] Grant lifecycle over conversation: "you may push" → approval-style
  confirmation (owner-only) → `AutopilotPermissionRepository` row on "yes";
  "revoke push" → removed immediately; "what can autopilot do" (natural
  phrase) lists active grants. The model never creates a grant; the
  confirmation path is deterministic server code
  (`respond_to_autopilot_grant_conversation` + `reflex_state
  .awaiting_autopilot_grant`).
- [x] Push remains refused without a grant even when the loop succeeded — the
  start path consults `autopilot_permission_allowed` (repository-backed) before
  admitting a push-marked task, and `select_autopilot_candidate` skips
  owner-gated work unless the grant is present
  (`test_start_refuses_push_without_standing_permission`,
  `test_standing_permission_allows_grantable_backlog_task`). NOTE: the executor
  itself still never pushes; a live push action arrives with the claude-delegate
  work, and will re-check the grant at dispatch time then.

**Files:** `server/assistant_api/runtime.py`, `server/autopilot/executor.py`,
`tests/test_autopilot_permissions.py` (extend existing if present).
**Acceptance:** grant absent → push refused with "needs your explicit
grant"; granted → allowed exactly once per the grant's terms; revocation
immediate.

## Phase F — The away-session demo (Definition of Done)

- [ ] One supervised real run on this repo, owner watching: loop started by
  phrase, chooser picks a REAL small task (stale-doc fix from the
  known-stale list in `blob-docs-and-writing`), delegate produces the edit,
  checks green, reviewer approves, local dev commit lands, activity row has
  every field (task, reason, files, checks, review, commit hash, next), and
  "what happened while I was away" renders from the DB — not chat memory.
- [ ] Zero protected writes attempted (guard log clean).
- [ ] Checklist M12 boxes + sprint item 9 updated; save-file row.

**Acceptance = checklist M12 DoD:** an away-session produces N completed
tasks on dev with passing checks, an honest persisted log, zero never-touch
violations, and a readable teammate summary.

## Owner decisions needed (record answers here)

- [ ] Duplicate `0011_*` migration numbering: rename
  `0011_profile_current_project.sql` → `0013_...` (only safe if the hosted DB
  tracks it by name and it has not been applied under the old name — verify
  with `supabase migration list` first) or freeze the convention as
  "prefix + name uniqueness". Owner call; migrations are never-touch.
- [x] Default `BLOB_AUTOPILOT_MAX_CYCLES` = 1 (owner-confirmed 2026-07-08,
  landed in Phase B). `BLOB_AUTOPILOT_REVIEW` proposed `required` — still open,
  decide when Phase D lands.
- [x] Delegate default (owner-confirmed 2026-07-08): **claude delegate under
  an owner permission grant**, not output-only codex packets. Implication:
  the executor's delegate command points at a claude coding agent, and a
  stored owner grant authorizes it — leans on the Phase E grant registry.
  Output-only codex mode is deprioritized (not deleted from the plan; it can
  return if the sandbox is ever fixed).

## Validation rules

- Every phase: `.venv/bin/python -m unittest discover -s tests` green
  (0 skips in-venv), `npm run check`, thematic commit message proposal, save
  row. The autopilot spec doc is never edited to fit code; spec gaps go to
  the owner as proposals.

## Kickoff prompt for a fresh agent

```text
Read AGENTS.md, docs/saves/current-handoff.md, docs/product/autopilot.md,
and docs/plans/autopilot-completion-plan-2026-07-07.md. Work on dev only; do
not push; leave work uncommitted unless the owner says otherwise. Execute the
next unchecked phase of the plan (start at Phase A). Load the repo skill
blob-autopilot-campaign if available. Update the plan file's checkboxes and
append a save-file Recent Message Log row when you stop.
```
