---
name: blob-autopilot-campaign
description: >
  The executable campaign for Blob's hardest live problem (owner-confirmed
  2026-07-03): the Autopilot foundation — "keep improving yourself while I'm
  away" with enforced guardrails. Load when working on: never-touch
  enforcement in code, standing-permission registry, persistent activity log,
  backlog/task chooser, delegation packets, the supervised loop, or checklist
  Milestone 12 / sprint item 9. Triggers: "autopilot", "activity log",
  "task chooser", "delegation packet", "never-touch", "permission registry",
  "supervised loop".
---

# Campaign: Autopilot Foundation (Milestone 12)

Goal state (spec: `docs/product/autopilot.md`, DoD in `docs/checklist.md`
M12): an away-session produces N completed tasks on `dev` with passing
checks, an honest persisted log, zero never-touch violations, and a readable
teammate summary. Sprint item 9 (`docs/checklist.md` Current Sprint) wants the
foundation demo-visible by ~2026-07-09.

**Status 2026-07-08:** the Fable patch is reconciled and RETIRED (deleted;
port/drop accounting in the plan's Phase A checkbox). All on dev:
`backlog.py` (sprint-first ranking with suffixed-heading handling,
guardrails-backed `protected` classification, skip count recorded in the
activity reason), `loop.py` (conversational state machine: start phrase ->
task capsule + packet + activity row; does NOT execute), `executor.py`
(guarded delegate dispatch: clean-tree/branch guards, guardrail check per
changed path, checks-gate before commit, truthful revert, never pushes),
`summary.py` (away report from persisted rows), real-git tests. Working
plan: `docs/plans/autopilot-completion-plan-2026-07-07.md` (Phases A and C
done). REMAINING: Phase B wire loop -> executor so a cycle actually
delegates/validates/commits (the plan preserves the retired patch's five
cycle-test intents), Phase D reviewer pass, Phase E owner-scoping + grant
UX (dev has NO owner check on the start phrase yet), Phase F away-demo.
Machine fact: codex exec's bubblewrap sandbox cannot start here (user-ns
restriction) — delegate via output-only packets or claude with an owner
permission grant.
Assets that already exist (build on, don't duplicate): task capsules
(`task_capsules`/`task_run_entries` tables, `TaskRepository`, `/task`
commands, `/task packet codex|claude`), `ConnectorExecutor` approval gates,
chat logs, `BackgroundWorkManager`, the backlog source docs (checklist,
roadmap, save file), `docs/dev/autonomous-agent-workflow.md` packet templates.

## When NOT to use this skill

- General change gating → `blob-change-control` (this campaign ROUTES THROUGH
  it; it never overrides it)
- Connector mechanics → `blob-connector-authoring`
- Frontier research beyond M12 → `blob-research-frontier`

## Hard fences (wrong paths, pre-blocked)

- **Prompt-only guardrails are the PROBLEM, not a solution.** The M12 box says
  "enforce in code, not just prompts". Any phase that ends with "we tell the
  agent not to" has failed its gate.
- **The model must never own the permission decision** (architecture invariant
  1). The registry/guard is server code; the model at most requests.
- **No CRUD dashboard** for tasks/backlog/log — Blob-summoned components and
  conversation only (Product Thesis).
- **No new branches, no pushes** during autopilot work itself — the loop
  commits to `dev` locally; push/draft-PR only under a stored, explicit grant.
- **Do not widen never-touch or standing permissions in code defaults.**
  Authority expansion is itself on the never-touch list.

## Phase 1 — Never-touch guard in code

**Build:** a server-owned module (new `server/autopilot/` package or
`server/assistant_api/` module — decide by whether anything outside
assistant_api will import it; `candidate`, no prior art in repo) exposing
`is_protected_path(path) -> bool` + `assert_write_allowed(paths)` covering, at
minimum (from `docs/product/autopilot.md`): `.env*`, `AGENTS.md`,
`docs/product/autopilot.md` itself, `supabase/migrations/` (existing files),
deploy/billing/auth config (`fly.toml`, `Dockerfile`, `.github/`,
`server/billing/`, `server/auth/` policy surfaces), plus a git-operation
denylist (push, force, reset --hard, branch -D, checkout main).

**Gate (measurable):** unit tests prove each protected path is rejected and a
normal path (`server/assistant_api/foo.py`, `tests/`, `docs/product/x.md`) is
allowed; suite green (`blob-validation-and-qa` ladder step 1). Expected: new
test file `tests/test_autopilot_guardrails.py` (name `candidate`), ~10+ cases.
**If instead** you find yourself hooking git hooks or shell wrappers — stop;
enforcement belongs where the autopilot executor dispatches writes, not in
developer tooling that agents can bypass.

## Phase 2 — Persistent activity log

**Build:** durable per-task activity records: task, reason chosen, files
changed, checks run + results, review result, commit hash, push/PR link,
next planned task (field list is verbatim from autopilot.md loop step 11).
Storage: new SQLite table + repository following the `task_run_entries`
pattern (`server/storage/database.py` + `repositories.py`), PLUS the mirrored
Supabase migration (numbering continues from 0010 — check
`ls supabase/migrations/` first) per the schema-alignment duty. This also
closes half of checklist M5 "persist activity events".

**Gate:** repository round-trip tests; restart survival proven by
write→reopen-DB→read in a test; `/activity`-style read surfaces the persisted
rows (extend the existing in-memory `/activity` command, don't fork a second
command). **If** the in-memory 50-cap activity list and the durable log
diverge in meaning — the durable log is authoritative; the cap stays only as
a hot cache.

## Phase 3 — Standing-permission registry

**Build:** server-owned stored grants (owner-scoped): `push`, `open_draft_pr`,
future grants — stored, queryable, and CHECKED before the corresponding
action; default absent = denied. Follow the connector-connection storage
pattern (`user_connector_connections`) rather than inventing a new shape
(`candidate`).

**Gate:** tests prove: no grant → action refused with a truthful "needs your
explicit grant" response; grant recorded → allowed exactly for the granted
action; revocation works. Nothing may CREATE a grant except an explicit
owner confirmation path (approval-style, not model output).

## Phase 4 — Backlog + task chooser

**Build:** derive candidate tasks from `docs/checklist.md` unchecked boxes,
roadmap Current Focus, and save-file FOLLOW-UPS; choose one; record task +
reason (into the Phase 2 log). Start dumb and deterministic (priority = sprint
order); model-assisted ranking is a later upgrade, not the foundation.

**Gate:** given the repo's real checklist, the chooser produces a non-empty
ranked list and a recorded choice with a reason string; unit test with a
fixture checklist. **If** the chooser wants to pick never-touch work (e.g.
"push migrations") — it must classify it owner-gated and skip, proven by test.

## Phase 5 — Delegation packet + loop wiring

**Build:** grow `/task packet` (exists, incl. codex/claude variants) into the
loop: chooser output → packet → (existing) execution paths → validation
(ladder) → commit on dev → Phase 2 log row → next. Start/stop by conversation
("keep improving yourself…" / "stop") mapped to a runtime state machine like
the existing pending-connector/routine reflex states.

**Gate (the demo):** one supervised cycle end-to-end on a REAL small task
(e.g. one stale-doc fix from `blob-docs-and-writing`'s known-stale table):
produces a dev commit, a persisted log row with all fields, and a "what
happened while I was away" summary rendered from the LOG (not from chat
memory). Zero writes outside allowed paths (Phase 1 guard active in the
executor). Suite + typechecks green.

## Promotion protocol

Each phase lands as a normal gated change: tests per
`blob-validation-and-qa`, thematic commit per `blob-change-control`,
checklist box + save-file row updated. The autopilot spec doc itself is
never-touch — if implementation reveals a spec gap, propose the doc change to
the owner; do not adjust the spec to fit the code.

## Solution-menu notes (ranked, with obligations)

1. **Executor-integrated guard** (recommended): guard checks live where the
   autopilot dispatches file writes/git ops. Obligation: define that dispatch
   point first (it doesn't exist yet — the loop currently runs through
   external coding agents, so the FIRST enforceable surface is the packet
   executor you build in Phase 5; Phase 1 ships the module + tests so it's
   ready).
2. **Repository-layer write guard** for Blob-owned DB state: cheap, but only
   covers DB writes, not files — supplement, not substitute.
3. **CI/hook enforcement**: rejected as primary (dev commits aren't
   CI-covered; hooks are bypassable) — acceptable as belt-and-braces later.

## Provenance and maintenance

- M12 boxes: `grep -n -A20 "Milestone 12" docs/checklist.md`
- Spec loop fields: `grep -n -A8 "activity log" docs/product/autopilot.md`
- Existing task substrate: `grep -n "task_capsules\|task_run_entries" server/storage/database.py`
- Packet commands: `grep -n "task packet" server/assistant_api/runtime.py | head -5`
- Migration numbering: `ls supabase/migrations/`
