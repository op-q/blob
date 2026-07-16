# Autopilot Completion Plan (Milestone 12: merge, wire, enforce)

Status: active (started 2026-07-08; Phases A, C, D, E done; B partial; work
order G completed locally 2026-07-16 — background-lane dispatch + task
preservation; output-only packet mode remains)
Created by: Claude Fable plan session, 2026-07-07
Last updated: 2026-07-16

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
  default; packet-only otherwise). Work order G moved executor-backed API runs
  into `BackgroundWorkManager`, added per-cycle progress, reachable stop, and
  failure-honest final status while preserving inline direct-runtime behavior.
  REMAINING in B: output-only packet mode in the executor (for the
  broken-bubblewrap machine).
- [x] Phase C (2026-07-08): sprint-first ranking in the landed backlog.
  Section-aware parsing (Current Sprint items first — suffixed headings
  handled — then Milestones; other sections ignored), multi-line item
  joining, numbered FOLLOW-UPS splitting, `protected` classification via
  `guardrails.is_protected_path`, chooser skips owner-gated/protected with
  the skip count recorded in the activity reason. Regression tests ported
  into `tests/test_autopilot_backlog.py`.
- [x] Phase D (2026-07-14): strict reviewer pass now runs on the full staged
  diff after checks and before commit. Required mode fails closed without an
  online reviewer; reject reverts and preserves reasons in the activity row;
  off mode is explicit and truthfully logged.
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
- [x] Dispatch runs in the background lane (`BackgroundWorkManager`) without
  blocking the conversation; progress lines surface as work-run events, and
  "stop" interrupts between cycles. Landed 2026-07-16: app composition injects
  the optional progress-capable dispatch seam into supplied and cached per-user
  runtimes; direct runtimes without the seam stay inline.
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

- [x] After checks pass and before the local commit, run a review step
  distinct from the implementing delegate: a second reasoning call with a
  review-only system contract (no conversation state) receiving the diff +
  packet, returning structured `approve` / `reject reasons`.
- [x] Reject → truthful revert + `failed` cycle/activity row with the actual
  rejection reasons in `review_result`. No retry loop in v1 (one attempt,
  honest failure beats thrash).
- [x] The reviewer NEVER expands scope: it may only approve/reject the
  presented diff. Approving is not a grant; guard checks still ran per path.
- [x] Offline/keyless behavior: no reviewer provider configured →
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
  landed in Phase B).
- [x] Default `BLOB_AUTOPILOT_REVIEW` = `required` pinned by work order E on
  2026-07-14, **pending owner veto**. The owner may switch it to explicit
  `off`; unknown values remain strict and behave as `required`.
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

### Fable architecture decision — work order E: reviewer pass (2026-07-14)

Decided by: Claude Fable orchestration round, 2026-07-14. This plan is now
the active engineering handoff; the morning-briefing sprint's server side
(Phases 1–4) closed 2026-07-13 and its remaining boxes are owner-run
rehearsals plus one optional item.

Context verified against the repo 2026-07-14 (HEAD `57952cd`, clean tree):

- `run_cycle` order today: branch guard → clean-tree guard → delegate →
  changed-paths → protected-path guard → checks → `git add -A` + commit;
  `review_result` is the hardcoded `REVIEW_RESULT_NO_REVIEWER` string
  (`server/autopilot/executor.py:21`, `:244`).
- Revert helper is `git restore --source=HEAD --staged --worktree .` +
  `git clean -fd` (`executor.py:283`) — it already unstages, so a
  staged-diff review step can reuse it unchanged.
- `run_autopilot_cycles` copies `CycleResult.review_result` into the
  activity row and overwrites it with `"{status}: {detail}"` for
  non-committed cycles (`runtime.py:4247–4258`).
- Bootstrap selects the brain `OllamaReasoningProvider.from_environment()
  or OpenAIResponsesProvider.from_environment()` and attaches the executor
  only when `BLOB_AUTOPILOT_CODEX_CMD` is set (`bootstrap.py:57`, `:95`).
- Open review debt: the morning-briefing plan's "Fable review — work order
  D (2026-07-13)" has one unresolved LOW finding (banked-list bare "yes")
  with its fix shape recorded there; the bare-yes default lives at
  `runtime.py:1171–1174` in `respond_to_banked_tasks_intent`.

#### Slice 1 (land first, own commit-sized slice): banked bare-"yes" LOW fix

- Pinned fix shape (choosing between the review's two options): KEEP the
  bare-yes-runs-task-1 behavior — the ping's whole point is a one-word
  resume — and change the prompt speech so wording and behavior agree.
  Both arming paths (the token-back ping fire and the on-demand "what's
  banked" list) must explicitly say that "yes" runs the first task and
  "run task N" picks another. Exact phrasing is Codex's call; it must name
  task 1, stay personality-only, and contain no task data (data stays in
  the cards).
- Tests: pin that both prompts name the bare-yes meaning; bare "yes" still
  dispatches task 1; "run task N" unchanged; decline/question behavior
  unchanged. Update the review finding to CLOSED in the morning-briefing
  plan when landed.

#### Slice 2: Phase D — reviewer pass before commit

1. New `server/autopilot/reviewer.py`: an `AutopilotReviewer` that wraps a
   constructor-injected `ReasoningProvider` and makes ONE review-only call
   per cycle — fresh review-contract system prompt, no conversation state,
   no personality. Input: task + delegation packet + the full staged diff.
   Output parsed into a structured verdict: `approve`, or `reject` with
   reasons. Parsing is strict (same discipline as briefing curation): an
   unparseable or partial reply is a REJECT with an "unreadable reviewer
   verdict" reason — never default-approve on garbage.
2. Diff capture: move `git add -A` to after the checks gate and BEFORE the
   review step, and feed the reviewer `git diff --cached` so new files'
   content is visible. Approve → commit the already-staged tree. Reject →
   existing `_revert_working_tree()` (verified it unstages + cleans).
3. Executor seam: optional `reviewer` constructor argument (default
   `None`), mirroring the delegate/check seams so tests inject fakes.
   Ordering is a hard pin: the protected-path guard runs BEFORE review and
   its verdict is never influenced by the reviewer. Defense in depth —
   the adversarial test plants a protected-path change with an
   always-approve fake reviewer and must still see the blocked revert.
4. Reject result: status `failed`, tree reverted, loop stops via the
   existing no-thrash behavior, no retry in v1. `review_result` must carry
   the reviewer's actual reject reasons (prefix `review rejected: …`);
   keep `run_cycle`'s detail truthful about the revert. Note the existing
   `runtime.py:4251` overwrite of `review_result` for non-committed
   cycles — make sure the reject reasons survive into the activity row
   (adjust that mapping, don't lose the reviewer's words).
5. New env knob `BLOB_AUTOPILOT_REVIEW` = `off` | `required`, default
   `required`; any unknown value is treated as `required` (strict). In
   `required` mode with no reviewer attached, `run_cycle` refuses at cycle
   start — status `blocked`, detail says a reviewer is required but no
   reviewer provider is configured — BEFORE spending delegate work. In
   `off` mode the commit path stays as today, but the stale "reviewer pass
   not built yet" wording must be replaced with a truthful "review
   disabled by owner setting" string.
6. Bootstrap: build the reviewer from the same provider-selection chain as
   the brain (Ollama → OpenAI; the offline deterministic provider does NOT
   count as a reviewer) and attach it only when an executor is attached.
   No new API key or provider env var.
7. Docs/env: add `BLOB_AUTOPILOT_REVIEW` to `.env.example` (**owner grant
   named in this work order: `.env.example`, for exactly this variable
   line**) and both config-catalog references. No migration, no new
   connector, no OS push, no server.
8. Owner decision: the plan proposed default `required` ("safety defaults
   to strict"); this work order pins it. Flag the pinned default in the
   save row so the owner can veto — do not silently bury it.

Out of scope for work order E (stays in this plan, unstarted): Phase B's
background-lane dispatch slice (next order after E), output-only packet
mode (owner deprioritized), Phase F (owner-run demo), the scheduler-plan
findings 3–5, and the `0011_*` numbering owner decision.

Tests for slice 2 (fake clocks/providers, real-git-in-tmpdir pattern, no
sleeps, no dev servers): fake reviewer approve → commit + truthful
review_result; reject → revert + reasons in the activity row; `required` +
no reviewer → refusal before the delegate is dispatched (assert zero
delegate calls); adversarial guard-beats-approving-reviewer; garbage
reviewer reply → reject; `off` mode → truthful disabled wording.

Validation: full `.venv` suite green with 0 skips, `npm run check`, one
end-to-end proof (start phrase → fake delegate + fake reviewer in a temp
git repo → approve commits, reject reverts), then
`.venv/bin/python scripts/agent_preflight.py` declaring the `.env.example`
grant. Update this plan's Phase D checkboxes, the owner-decision line,
`docs/checklist.md` mirrors if M12 boxes move, and append a save row.

Implementation pin verification (2026-07-14): no live repo-shape deviation
from the work-order pins. Two older planning phrases were reconciled in favor
of the newer pinned decision: reject uses the existing `failed` cycle status
instead of inventing `failed_review`, and v1 performs one approve/reject pass
without automatic fix/retry. Rejection reasons live in `review_result` and
survive alongside the failed/reverted detail in the durable activity row.
Validation: focused work-order modules ran 78 tests; full `.venv` discovery
ran 578 tests with 0 skips; `npm run check` passed the same 578 backend tests,
all mobile/desktop/web typechecks, and 39 web tests; the isolated start-phrase
approve/reject temp-git proof ran 2 tests and passed. Final preflight result is
recorded in the save-file row.

#### Codex kickoff prompt (work order E)

```text
You are Codex Sol, the primary implementer. Read AGENTS.md, then
docs/saves/current-handoff.md (Current Save + last ~6 rows), then
docs/plans/autopilot-completion-plan-2026-07-07.md — your work order is
"Fable architecture decision — work order E: reviewer pass (2026-07-14)".
Also read the LOW finding in "Fable review — work order D (2026-07-13)" in
docs/plans/morning-briefing-plan-2026-07-08.md for slice 1's fix shape.

Execute both slices in order, slice 1 as its own commit-sized change:
(1) make the banked-task prompts say what bare "yes" does (runs task 1),
keeping behavior and adding wording tests; (2) autopilot Phase D reviewer
pass exactly as pinned — reviewer.py with strict verdict parsing that
never default-approves, staged-diff review between checks and commit,
optional reviewer seam on AutopilotExecutor, guard-before-review defense
in depth with the adversarial test, reject → failed + revert + reasons
surviving into the activity row, BLOB_AUTOPILOT_REVIEW off|required
defaulting to required with a truthful early refusal when no reviewer is
attached, bootstrap wiring off the existing brain provider chain.

Verify every pin against the current repo first and record material
deviations in the plan with reasons. Owner-gated grant named for this
order: .env.example (the BLOB_AUTOPILOT_REVIEW line only) — declare it to
preflight. No migration, no push, no commit, no dev servers, no sleeps.
Validation: full .venv suite (0 skips), npm run check, the end-to-end
approve/reject proof, then .venv/bin/python scripts/agent_preflight.py.
Update the plan checkboxes (Phase D, the BLOB_AUTOPILOT_REVIEW owner
decision as pinned-pending-owner-veto), close the morning-briefing LOW
finding, sync docs/checklist.md if M12 boxes move, and append a save-file
Recent Message Log row. Report: what landed, deviations, exact test
counts, what remains.
```

### Fable review — work order E (2026-07-14)

Reviewer: Claude Fable. Independently re-ran the full suite: 578 OK, 0
skips (matches the report). Verdict: **approve — no blocking findings,
one non-blocking watch-item for Phase F.** Phase D is done; the
morning-briefing LOW finding is CLOSED.

Verified against the pins (empirically, not from the summary):

- **Slice 1 CLOSED**: both banked-task arming prompts (token-back ping
  fire and on-demand list) now say "Say yes to run task 1, or run task N
  to pick another" — wording and behavior agree. Tests pin both prompt
  variants, that task data never appears in speech, and that
  decline/question leave the queue untouched with zero Codex calls
  (`test_banked_tasks_decline_and_question_leave_the_queue_untouched`).
- **Strict parser never default-approves**: beyond the landed tests, I
  probed extra adversarial inputs — `null`, bare `"approve"`, list, bool
  verdict, whitespace-only and non-string reasons, fenced JSON, and a
  duplicate-key `{"verdict":"reject",…,"verdict":"approve"}` trick — every
  one rejects with `unreadable reviewer verdict`; only the exact
  well-formed approve object (empty reasons) passes. Provider exceptions
  and a non-`AutopilotReview` return also reject (belt-and-braces
  `isinstance` check in `run_cycle`).
- **Guard-before-review holds**: protected-path check runs before checks
  and review; the adversarial real-git test writes `docs/../AGENTS.md`
  with an always-approve fake reviewer and sees the blocked revert with
  the reviewer never called (`reviewer.calls == []`).
- **Required fails closed**: no reviewer + `required` (or unknown/unset
  value) → `blocked` at cycle start with a truthful "reviewer is required
  but no reviewer provider is configured" detail and ZERO commands run —
  the delegate is never dispatched (`runner.commands == []` test-pinned).
- **Reject is truthful and durable**: staged `git add -A` before review,
  reviewer sees new-file content in `git diff --cached` (test asserts
  `new file mode` + added lines), reject → `failed` + full revert
  (worktree clean, HEAD unchanged, test-pinned in a real temp git repo)
  and the reviewer's actual reasons survive the `run_autopilot_cycles`
  activity-row mapping — the old `"{status}: {detail}"` overwrite now
  appends instead of replacing
  (`test_rejected_review_reverts_and_preserves_reasons_in_activity`).
- **Off mode is explicit and honest**: review skipped, `review_result` =
  "review disabled by owner setting"; the stale "reviewer pass not built
  yet" constant is gone.
- **Bootstrap wiring per pin**: reviewer built from the same brain chain
  (Ollama → OpenAI), the offline deterministic provider does NOT count
  (test-pinned), reviewer attached only with an executor. No new key.
- **Scope**: `.env.example` received exactly the one granted line; no
  migration, no new intercepts, no routing changes beyond the two prompt
  strings; both config catalogs updated. The declared deviations are
  reconciliations I accept: reject reuses the existing `failed` status
  (no `failed_review` enum churn) and the checklist M12 reviewer box was
  re-worded to describe what actually landed (no auto-fix/retry in v1) —
  both match the work-order pins, which supersede the older planning
  language.

Watch-item (non-blocking, for Phase F):

1. **Small-model reject rate in required mode.** The strict JSON contract
   rejects fenced or chatty output, and local Ollama models routinely wrap
   JSON. Fail-closed is the correct direction, but the Phase F away-demo
   should expect that a weak reviewer model may reject every cycle with
   "unreadable reviewer verdict"; pick a reviewer-capable model (or accept
   truthful non-commits) when staging the demo. No code change requested.

Owner decision surfaced (unchanged from the work order): default
`BLOB_AUTOPILOT_REVIEW=required` is pinned pending owner veto.

### Scope definition — autopilot is away-work, not self-improvement (owner, 2026-07-14)

The owner corrected the framing on 2026-07-14. Record and use this
definition everywhere; it supersedes any wording that equates autopilot
with "Blob improves its own code."

- **The feature is away-work on the user's own projects.** A user leaves,
  and Blob keeps working on *that user's* projects through *that user's*
  connected services — task queue, scheduled tasks, banked tasks, Codex
  delegation, approval gates. Capability comes from their credentials and
  nothing else (this matches `docs/product/autopilot.md` "Ownership
  Model", clarified 2026-07-02).
- **"Keep improving yourself" is the owner's personal instance of that
  feature, not the feature.** Only the repo owner has access to change
  Blob's code. No other user's Blob can ever touch Blob source: their
  connectors cannot reach it, and the never-touch guardrails plus
  `BLOB_AUTOPILOT_OWNER_USER_ID` scoping apply on top even for the owner's
  own runs.
- **Implementation mapping today:** the local autopilot loop in this plan
  (checklist-backed backlog, guarded local commits on the Blob repo) is
  the owner-instance tooling. The general away-work lane for every other
  user is the existing projects/queued/scheduled/banked-task machinery
  from the morning-briefing sprint — that lane, not this loop, is what
  generalizes to customers.
- **Demo language:** show "Blob keeps working on your projects while
  you're away." The self-improvement run is the owner's flavor of the
  demo, not its definition.

Follow-up (owner-gated, needs a named grant when the owner wants it): the
"The Feature" section of `docs/product/autopilot.md` still headlines
"keep improving yourself" as the feature itself; reword it to lead with
away-work-on-your-projects and present self-improvement as the owner
instance. `docs/product/mvp-demo.md` step 11 and the checklist M12
phrasing can be aligned in the same non-gated round.

### Fable architecture decision — work order G: background-lane dispatch + task preservation (2026-07-16)

Decided by: Claude Fable orchestration round, 2026-07-16. Work order F
(project-scoped keys/MCP) was committed 2026-07-15 (`0537d3c`); this plan
remains the active engineering handoff and Phase B's background-lane slice
is the next agent-buildable order. Output-only packet mode stays
deprioritized (owner decision 2026-07-08: claude delegate under a grant).

Context verified against the repo 2026-07-16 (HEAD `0537d3c`, clean tree):

- With an executor attached, the start phrase runs `run_autopilot_cycles`
  INLINE on the conversation thread (`runtime.py:4669–4675`); the whole
  multi-cycle loop blocks the turn until it finishes.
- `BackgroundWorkManager` (`server/assistant_api/background_work.py:35`)
  is app-owned (`AssistantApplication.work_runs`, `app.py:23`/`:76`),
  thread-per-run with a global `_execution_lock`. HTTP already backgrounds
  whole turns: `should_start_background_work` → `work_runs.start(...)` →
  `background_ack_response` + `work_run` payload (`http.py:373–395`). The
  runtime has NO handle to the manager today.
- Between-cycle stop semantics exist and are test-pinned
  (`run_autopilot_cycles` re-checks `self.autopilot_loop.active`,
  `runtime.py:4787`) — but they are unreachable in practice because the
  inline loop holds the conversation thread; a "stop" turn cannot arrive
  until the loop is already done. Backgrounding makes them real.
- Background workers already run `runtime.respond` on worker threads in
  production (`http.py:376`), so cross-thread runtime/repository use is an
  existing working pattern — verify, don't re-solve.
- Task clobbering (shakeout P1.4; checklist item 11 "keep autopilot from
  silently replacing the user's active task"): `_create_autopilot_task`
  (`runtime.py:4705`) calls `TaskRepository.create_current`, which stamps
  EVERY active/paused/blocked capsule for the user to `stopped`
  (`repositories.py:832–842`) before inserting. Starting autopilot
  destroys the user's current task in both executor and packet-only modes,
  and nothing restores it.

#### Slice 1 (land first, own commit-sized slice): preserve and restore the user's task

Pinned fix shape (choosing among shakeout P1.4's three options):
preserve-and-restore. The away moment must stay a one-phrase start — no
confirmation question — and the user's task must survive.

1. Before autopilot first calls `_create_autopilot_task`, capture the
   user's current capsule (id + status) when one exists and it is not an
   autopilot capsule. Record the pointer on `AutopilotLoopState`.
2. On EVERY loop-end path — the cycle-summary reset (`runtime.py:4803`),
   the stop phrase, and failed/blocked starts in packet-only mode —
   restore the preserved capsule to its prior status after the autopilot
   capsule is settled. `TaskRepository` needs a small explicit method to
   revive a stopped row by id (e.g. `restore_status(task_id, status)`);
   do not widen `create_current`.
3. Start speech says the user's task is kept safe and comes back when
   autopilot stops (personality-only, no task data in speech).
4. Accepted v1 gap (record, don't fix here): loop state is in-memory, so
   a server restart mid-loop loses the restore pointer and the capsule
   stays `stopped` — truthful but unrestored. Durable work runs are a
   separate tracked item (shakeout P1.5).

Tests: active user task → autopilot start/run/stop → the task is back with
its prior status (natural current-task question shows it); packet-only
start + "stop" restores; paused/blocked prior statuses restore exactly; no
prior task → nothing invented; failed cycle also restores. Check the
item-11 clobbering box in `docs/checklist.md` when landed.

#### Slice 2: Phase B background-lane dispatch

1. New optional runtime seam (constructor-injected, default `None`,
   mirroring `autopilot_executor`) giving the runtime a way to dispatch a
   callable as a background work run. Exact shape is Codex's call
   (the manager itself or a narrow callable wrapper); behavior pins below
   are binding.
2. When the loop starts with an executor attached AND the background seam
   present: the start phrase returns an immediate truthful ack — chosen
   first task in `content`, speech says the loop is running in the
   background and how to check on it ("what happened while I was away" /
   work status) — and `run_autopilot_cycles` executes as a `WorkRun`
   whose final response is the existing `_autopilot_cycle_summary`.
   Without the seam (terminal today), inline behavior is the unchanged
   fallback, not an error.
3. Composition: bootstrap/app inject `AssistantApplication.work_runs`
   into the cached per-user runtimes. Verify the per-user runtime cache
   keeps "stop" reachable: a concurrent conversation turn must hit the
   SAME runtime instance whose `autopilot_loop.active` the running cycle
   re-checks.
4. Progress events: each cycle appends work-run events (`cycle started:
   ...`; `cycle committed ...` / `cycle failed: ...`) visible via
   the existing `GET /v1/work/{run_id}` route. This needs a small emit
   seam into the worker (manager change or callback) — Codex's call on
   shape; the events being visible through the existing route is the pin.
5. Failure honesty: a loop ending failed/blocked must leave the run
   `failed`, never `succeeded`. Verify `response_failure_reason` catches
   the summary's face state for failed loops, or mark explicitly.
6. Stop: "stop" during a running background cycle halts before the next
   cycle dispatches. Test with a delegate gated on `threading.Event`
   coordination — no sleeps, no dev servers.
7. Double-wrap guard: verify `should_start_background_work` cannot ALSO
   background the start-phrase turn (a nested run of a run); if it can,
   exclude the autopilot start phrase from outer backgrounding with a
   test.
8. Unchanged: `BLOB_AUTOPILOT_MAX_CYCLES` default 1, no push, guard →
   checks → review → commit ordering inside the executor, packet-only
   mode when no executor is attached. No new env vars expected; if one
   becomes necessary, stop and flag it (owner-gated `.env.example`, no
   grant named for this order).

**Files:** `server/assistant_api/runtime.py`,
`server/assistant_api/background_work.py`, `server/assistant_api/app.py`,
`server/assistant_api/bootstrap.py`, `server/autopilot/loop.py` (state
fields), `server/storage/repositories.py` (restore method),
`tests/test_autopilot_loop.py` plus the existing background-work/HTTP test
homes.
**Risks:** cross-thread SQLite use (existing pattern — verify, don't
redesign); the global `_execution_lock` serializing autopilot behind other
background work (acceptable v1 — one thing at a time is honest; do not
remove the lock); runtime-cache interaction (a restart mid-run must fail
safe: activity rows stay truthful, run state may be lost — matches P1.5).
**Validation:** full `.venv` suite (0 skips), `npm run check`, one
end-to-end proof in a temp git repo (start phrase → background run with a
fake delegate → progress events → truthful summary; and a stop-mid-run
proof), then `.venv/bin/python scripts/agent_preflight.py`. Update this
plan's Phase B checkbox + checklist mirrors (M12/sprint item 9 if boxes
move, item-11 clobbering box), and append a save-file row.
**Acceptance:** "keep improving yourself while I'm away" returns within a
normal turn's latency while the cycle runs in the background; work-run
events show progress; "stop" lands mid-run and is honored between cycles;
the summary is durable and truthful; the user's pre-autopilot task
survives the whole ride.

#### Implementation result — Codex Sol (2026-07-16)

- [x] Slice 1 landed as its own commit-sized diff: `AutopilotLoopState`
  captures the prior task id/status before task creation; every normal,
  stopped, failed, blocked, dispatch-error, and worker-exception end path
  restores it. `TaskRepository.restore_status` revives the stopped row and
  retires any competing current capsule in one transaction, so restoration
  cannot leave both the autopilot task and user task current. Active, paused,
  blocked, packet-only stop, natural current-task readback, failed-cycle, and
  no-prior-task cases are test-pinned.
- [x] Slice 2 landed: app composition injects
  `BackgroundWorkManager.start_with_progress`; the immediate response names
  the chosen task and run id in `content`; cycle start/commit/failure events
  are visible through `GET /v1/work/{run_id}`; failed summaries carry an
  explicit failure source consumed by `response_failure_reason`; HTTP excludes
  autopilot start phrases from outer background wrapping; and an event-gated
  stop proof dispatches no second cycle.
- [x] End-to-end proofs landed: a real temp-git delegate run returns the
  background ack, commits, emits progress, and finishes with the existing
  summary; a separate `threading.Event`-gated cycle accepts "stop" in flight,
  finishes that cycle, restores the user's task, and dispatches nothing else.
- Deviations from binding behavior pins: **none**. File-shape clarification:
  `bootstrap.py` did not need a change because `create_app` is the composition
  root that owns the manager and patches every runtime returned by the cached
  provider; leaving the environment runtime builder untouched preserves the
  pinned terminal/direct inline fallback. The summary keeps its existing
  concerned face on failure and uses an explicit failure source rather than
  changing the visible face contract.
- Accepted v1 gap unchanged: the preserved task pointer and work runs remain
  in memory, so a process restart mid-loop can lose restoration/run status
  (shakeout P1.5). Output-only packet mode remains the only open Phase B slice.

#### Fable review — work order G (2026-07-16)

Reviewer: Claude Fable. Independently re-ran the full suite: 616 OK, 0
skips (matches the report). Verdict: **approve for commit — with one
CONFIRMED medium follow-up required before the Phase F away-demo** (a task
pinned mid-run is still clobbered), plus two low notes.

Verified against the pins (empirically, not from the summary):

- **Slice 1 core paths hold**: preserve/restore is test-pinned across
  packet-only stop, normal summary, failed cycle, dispatch error, and
  worker exception; `TaskRepository.restore_status` revives only a
  `stopped` row and retires competing current capsules in one transaction
  (storage test), so restoration cannot leave two current tasks.
- **Slice 2 pins hold**: the start phrase returns an immediate ack naming
  the task and run id; per-cycle progress events are visible through
  `GET /v1/work/{run_id}` and do not overwrite run status (test-pinned);
  failed/blocked loops mark the run `failed` via the new
  `server-autopilot-failed` response source consumed by
  `response_failure_reason`; the `threading.Event`-gated stop-mid-cycle
  test proves the in-flight cycle finishes, nothing new dispatches, and
  the prior task returns; the double-wrap guard excludes autopilot start
  phrases before the explicit `background` flag is honored; terminal and
  direct runtimes stay inline (`create_app` in `http.py` is the only
  injection point; `bootstrap.py` untouched, matching the declared
  file-shape clarification).
- **Concurrency shape is sound**: loop-state mutations run under an
  RLock; a stop while a cycle is in flight defers restore to the worker's
  between-cycle check, a stop while idle restores immediately, and the
  state-reset handshake prevents double restore. Production SQLite is
  `check_same_thread=False` (the pre-existing background pattern).
- **Scope**: no owner-gated paths, no new env vars,
  `BLOB_AUTOPILOT_MAX_CYCLES` default and the guard → checks → review →
  commit ordering unchanged.

Finding (CONFIRMED by probe, medium — fix before Phase F):

1. **A task the user pins mid-run is falsely settled and then retired.**
   Probe (real harness, gated executor): start background autopilot with
   a prior user task → while the cycle is in flight, `/task start NEW
   user task` → release the cycle. The NEW task ends `status=done` with
   autopilot's `next_planned_task` written onto it
   (`_settle_autopilot_task` and the stop path both target
   `update_current`, which now resolves to the user's new task), and at
   loop end `restore_status` retires the NEW task and revives the OLD
   one as current. The user's freshly pinned task silently disappears —
   the exact item-11 behavior in the new concurrency window this work
   order opened (pre-G the inline loop blocked the turn, so the window
   did not exist). Fix shape: settle/pause the autopilot capsule BY ID
   (`AutopilotLoopState.task_id` already exists; add a small
   update-by-id repository method) and skip the restore when the current
   task is no longer the autopilot capsule — the user has moved on, do
   not retire their new task. Regression test: the probe scenario above.
   The checked item-11 box in `docs/checklist.md` should be treated as
   closed only once this residual lands.

Low notes (no change requested):

1. The `should_start_background_work` reorder also means an explicit
   `background: true` no longer wraps connect-setup texts (the flag
   previously won). Looks intentional and safer; recorded because it was
   not declared as a deviation.
2. `create_app` now ignores a caller-supplied `runtime_factory` when
   `runtime_for_user` is also passed (no current caller does), and
   `BackgroundWorkManager.wait()` is a test-only public seam. Hygiene
   only.

#### Codex kickoff prompt (work order G)

```text
You are Codex Sol, the primary implementer. Read AGENTS.md, then
docs/saves/current-handoff.md (Current Save + last ~6 rows), then
docs/plans/autopilot-completion-plan-2026-07-07.md — your work order is
"Fable architecture decision — work order G: background-lane dispatch +
task preservation (2026-07-16)". Also read shakeout finding P1.4 in
docs/validation/server-api-shakeout-001-2026-07-04.md for slice 1's
origin.

Execute both slices in order, slice 1 as its own commit-sized change:
(1) preserve-and-restore the user's task capsule around autopilot —
capture id+status on AutopilotLoopState before the autopilot capsule is
created, restore on every loop-end path (cycle-summary reset, stop
phrase, packet-only stop, failed/blocked cycles) via a small explicit
TaskRepository restore method, start speech names the safekeeping, tests
for prior active/paused/blocked statuses and the no-prior-task case;
(2) Phase B background-lane dispatch exactly as pinned — an optional
background-dispatch seam on the runtime injected from the app's
BackgroundWorkManager at composition, immediate truthful ack while
run_autopilot_cycles executes as a WorkRun, per-cycle progress events
visible through GET /v1/work/{run_id}, failed/blocked loops end the run
as failed, "stop" during a running cycle halts before the next dispatch
(threading.Event coordination in tests, no sleeps), a double-wrap guard
against should_start_background_work nesting, and unchanged inline
behavior when no seam is attached.

Verify every pin against the current repo first and record material
deviations in the plan with reasons. No owner-gated grants are named for
this order — if you find you need one (.env.example, migrations,
AGENTS.md), stop and flag it instead. No migration, no push, no commit,
no dev servers, no sleeps. Validation: full .venv suite (0 skips), npm
run check, the end-to-end background-run and stop-mid-run proofs, then
.venv/bin/python scripts/agent_preflight.py. Update the plan checkboxes
(Phase B background-lane slice), docs/checklist.md (item-11 autopilot
clobbering box; M12/sprint mirrors if boxes move), and append a
save-file Recent Message Log row. Report: what landed, deviations, exact
test counts, what remains.
```
