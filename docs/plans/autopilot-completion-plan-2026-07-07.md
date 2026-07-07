# Autopilot Completion Plan (Milestone 12: merge, wire, enforce)

Status: proposed (owner has not started this; supersedes nothing)
Created by: Claude Fable plan session, 2026-07-07
Last updated: 2026-07-07

Read `AGENTS.md`, then `docs/saves/blob-version-history.md`, then
`docs/product/autopilot.md` (the never-touch spec — itself owner-gated)
before working this plan. Work on `dev` only; never push; owner commits
unless told otherwise. Update every finished item from `[ ]` to `[x]` in
this file as you land it, and add blocker notes inline.

## Progress Checkpoint

- [ ] Phase A: reconcile the Fable patch and retire it.
- [ ] Phase B: wire loop → executor (a cycle actually executes).
- [ ] Phase C: sprint-first ranking in the landed backlog.
- [ ] Phase D: reviewer pass before commit.
- [ ] Phase E: owner-scoping + grant UX proof.
- [ ] Phase F: the away-session demo (Definition of Done).
- [ ] Owner decision recorded: duplicate `0011_*` migration numbering.

## Context (verified against source 2026-07-07)

The autopilot is Blob's hardest live problem (owner-stated): "keep improving
yourself while I'm away" with guardrails enforced in code, not prompts.

What exists on dev now (all committed):

- `server/autopilot/guardrails.py` — never-touch path guard (campaign
  Phase 1 shape).
- `server/autopilot/backlog.py` — chooser with `owner_gated` classification
  (`is_owner_gated`, skip logic at ~L57) but NO sprint-first ranking (no
  "sprint" heading awareness; sprint items can rank below milestones).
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

Unreconciled asset: `docs/saves/fable-autopilot-2026-07-06.patch` (base
8ccddc8, 1927 insertions: its own backlog with sprint-first ranking +
never-touch classification, thread-based loop, runtime/bootstrap wiring,
tests). Parts were re-implemented on dev independently; the patch no longer
applies cleanly and is now a MINE OF INTENT, not a mergeable diff.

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

- [ ] Give `AssistantRuntime` an optional `autopilot_executor` seam
  (constructor-injected, like reasoning providers) so tests inject a fake.
- [ ] When the loop is active and a task is chosen: build the delegation
  packet (existing `/task packet` content), dispatch through
  `AutopilotExecutor`, run the check-command gate, commit locally on green,
  write the Phase-2 activity row (files/checks/review/commit/next), then
  choose the next task or stop after N cycles (env
  `BLOB_AUTOPILOT_MAX_CYCLES`, default 1 until trust grows).
- [ ] Dispatch must run in the background lane (`BackgroundWorkManager`),
  never blocking the conversation; progress lines surface as work-run
  events, and "stop" interrupts between cycles.
- [ ] Output-only packet mode: `BLOB_AUTOPILOT_CODEX_CMD` unset or sandbox
  broken → executor runs the packet through the delegate in
  "return files as fenced blocks" mode and applies them itself (guardrail
  check per applied path), matching the machine fact above.
- [ ] Truthful failure: delegate error / checks red / guard rejection →
  activity row records `failed` + reason, tree reverted, Blob says so.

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

- [ ] Verify every loop/executor/grant entry point resolves the owner:
  `BLOB_AUTOPILOT_OWNER_USER_ID` (fallback `ASSISTANT_OPERATOR_USER_ID`)
  gates who can start the loop, grant/revoke standing permissions, and
  receive away summaries. Non-owner users get a truthful refusal.
- [ ] Grant lifecycle over conversation: "you may push after green checks"
  → approval-style confirmation → `AutopilotPermissionRepository` row;
  "revoke push" → removed; `/autopilot grants` (or natural phrase) lists
  stored grants from the DB. The model never creates a grant; the
  confirmation path is deterministic server code.
- [ ] Push remains refused without a grant even when the loop succeeded —
  test proves the executor consults the repository at dispatch time.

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
- [ ] Default `BLOB_AUTOPILOT_MAX_CYCLES` (proposed: 1) and
  `BLOB_AUTOPILOT_REVIEW` (proposed: required).
- [ ] Which delegate is the default on this machine given the bubblewrap
  restriction: output-only codex packets, or claude with a grant?

## Validation rules

- Every phase: `.venv/bin/python -m unittest discover -s tests` green
  (0 skips in-venv), `npm run check`, thematic commit message proposal, save
  row. The autopilot spec doc is never edited to fit code; spec gaps go to
  the owner as proposals.

## Kickoff prompt for a fresh agent

```text
Read AGENTS.md, docs/saves/blob-version-history.md, docs/product/autopilot.md,
and docs/plans/autopilot-completion-plan-2026-07-07.md. Work on dev only; do
not push; leave work uncommitted unless the owner says otherwise. Execute the
next unchecked phase of the plan (start at Phase A). Load the repo skill
blob-autopilot-campaign if available. Update the plan file's checkboxes and
append a save-file Message Log row when you stop.
```
