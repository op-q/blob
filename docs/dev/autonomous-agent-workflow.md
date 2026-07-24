# Autonomous Agent Workflow

This document is the detailed workflow for Codex Sol, Claude Fable, and future
coding workers in the Blob repository. `AGENTS.md` remains the canonical shared
engineering contract. This file explains how to divide work, transfer context,
and evolve the workflow without expanding the always-loaded instructions.

It also defines the development-worker flow Blob is building toward as an
attention-preserving operator. The repository workflow is usable now; product
automation may implement the same rules incrementally.

## Two-Model Defaults

Explicit human instructions for a task always win. Model roles are defaults for
focus and token cost, not permissions or capability limits.

| Work shape | Default flow |
| --- | --- |
| Routine or well-specified | Codex investigates, plans, implements, verifies, and reports. |
| Architecturally important or materially ambiguous | Fable makes the focused architecture decision; Codex independently inspects, plans, implements, and verifies; Fable reviews only when the residual risk justifies it. |
| Deeply coupled or unresolved | Fable may retain ownership through investigation or implementation when transferring accumulated context would be unsafe or wasteful; Codex independently reviews, tests, or stress-tests the result. |

Codex does not blindly execute another model's plan. It verifies the decision
against current code and records any material contradiction or deviation in the
active plan or implementation report.

## Working Method

Before changing code, the assigned implementer should:

1. Read the applicable instructions and relevant source-of-truth docs.
2. Inspect the implementation, tests, configuration, and nearby conventions.
3. Verify important assumptions against the repository.
4. State expected behavior and acceptance criteria.
5. Make a concise plan for meaningful multi-file work.
6. Surface unresolved architectural decisions before starting a large change.

During implementation:

- make the smallest coherent change that satisfies the task
- do not add unrequested features or unrelated cleanup
- avoid speculative abstractions and hypothetical future-proofing
- reuse established repository patterns unless evidence supports a deviation
- preserve public behavior unless the task explicitly changes it
- add or update focused tests for behavior changes
- run the checks that cover the changed boundary
- fix failures caused by the change
- inspect the final diff and report exact verification evidence

Codex normally owns this full loop. Passing implementation to another model
does not transfer responsibility for validating the result.

## Repository Integration Flow

The repository owner may use `dev` directly for solo development. Parallel
human or agent work should be isolated on a short-lived topic branch created
from `dev`, then reviewed in a pull request targeting `dev`. `main` remains a
release-only branch and receives changes only through an owner-approved release
pull request from `dev`.

Local branch creation and local commits do not authorize a coding agent to
perform remote actions. Each push, pull request, merge, or branch deletion needs
an explicit instruction for that action. Human contributors follow the access
rules in `.github/CONTRIBUTING.md`.

## When To Use Fable

Consider a focused Fable architecture pass before implementation when a task
materially affects:

- service, application, or package boundaries
- persistent data models or migrations
- authentication, authorization, security, or privacy boundaries
- concurrency, queues, retries, idempotency, or background execution
- synchronization between clients, servers, workers, or devices
- public APIs, compatibility, or data migration
- substantial cross-package or cross-repository behavior
- ambiguous product or system decisions with several reasonable solutions

This is a judgment call, not a mandatory checklist. A narrow change can touch a
sensitive file without needing Fable; a deceptively small change can justify
Fable when its failure modes are serious.

### Fable Architecture Output

Give Fable a decision or risk objective, not a vague request to inspect the
entire repository. The result should contain only what Codex and the human need:

- recommended decision
- verified repository evidence
- assumptions, constraints, and invariants
- scope and explicit non-goals
- affected boundaries
- important failure modes
- migration, security, data, concurrency, and compatibility implications where
  relevant
- acceptance criteria
- realistic rejected alternatives
- unresolved human decisions
- concise implementation handoff

Fable should not prescribe every file edit unless exact placement protects an
architectural boundary.

### Fable Token Discipline

Do not use Fable by default for simple CRUD, straightforward UI components,
already-designed routes, obvious type errors, lint or formatting repair,
mechanical renames, repetitive test fixes, routine CI repair, or implementation
with clear requirements and established patterns.

Prefer passing a compact task brief, relevant files, a focused diff, a Codex
implementation report, known constraints, and unresolved decisions. Do not pass
full conversations when the plan and save file can carry the needed state.

## Selective Fable Review

Use Fable review when an independent second pass has meaningful expected value,
especially for:

- architectural correctness or violated invariants
- security, privacy, authentication, or authorization
- data loss, schema changes, or migrations
- concurrency, retries, idempotency, or recovery behavior
- missed requirements or compatibility problems
- unnecessary complexity or overbuilding
- missing high-value tests

Fable reviews do not modify files. Findings must be concrete, actionable, and
supported by the diff and surrounding repository evidence. Rank each finding as
Blocker, High, Medium, or Low, include file and line references when possible,
and omit speculative commentary that would not change the implementation.

End with one verdict:

- Approve
- Approve with minor changes
- Request changes

Codex evaluates each finding, applies valid fixes, reruns affected checks, and
records any rejected finding with a brief repository-backed rationale.

## Startup Loop

When asked to continue work on this repository, the acting agent should:

1. Read `AGENTS.md`.
2. Read `docs/saves/current-handoff.md`.
3. Read the active plan linked from the handoff, when one exists.
4. Read `docs/product/blob-v1-goals.md`, `docs/product/attention-operator.md`,
   and `docs/checklist.md` when choosing autonomous product work.
5. Run `git status --short` and preserve all user or other-agent changes.
6. Follow a direct user task first; otherwise choose one bounded checkpoint from
   the current save and checklist.
7. Implement one coherent slice and validate it.
8. Update the active plan, checklist, and save file as required by `AGENTS.md`.
9. Run the end-of-session gate before finishing:
   `.venv/bin/python scripts/agent_preflight.py` (see
   `docs/dev/agent-preflight.md`).

## Autonomy And Stop Conditions

Blob treats autonomy as a mode attached to a task:

- Discuss: explain, compare, or plan only.
- Draft: prepare docs, prompts, notes, or proposed code without risky external
  actions.
- Implement: edit local files, add tests, and run local validation.
- Continue: choose the next bounded local checkpoint until blocked or the
  assigned budget ends.
- Delegated routine: scheduled or repeated work with durable task records, run
  logs, pause/stop controls, and approval policy.

Stop and ask the human when the next step changes product direction, requires a
material unresolved choice, needs credentials or expanded permissions, affects
hosted infrastructure, would be destructive, conflicts with user changes in a
file that must be edited, or reaches an owner-gated path without a grant.

Do not stop merely because another model could help. Escalate only when the
decision or risk objective is concrete.

## Task Packets And Durable Handoffs

Blob already has two useful coordination layers:

- A task capsule and `/task packet [codex|claude]` are enough for small, bounded
  work.
- A full file under `docs/plans/` is the durable record for multi-phase, risky,
  cross-cutting, owner-gated, or cross-model work likely to outlive a session.

Do not create a plan for every small task. Do not create a separate AI task or
RFC hierarchy. The optional cross-model sections defined in
`docs/plans/README.md` belong inside the existing active plan.

Current packet commands:

```text
/task packet
/task packet codex
/task packet claude
/task handoff codex
/task handoff claude
```

Base packet shape:

```text
Objective:
<one concrete outcome>

Why:
<how this serves the current product or repository goal>

Scope:
<relevant files, modules, docs, or diff>

Constraints:
<architecture, safety, style, and product rules that matter>

Allowed actions:
<local edits, tests, docs, read-only inspection>

Approval required:
<push, deploy, external service, destructive command, credentials>

Acceptance and validation:
<observable behavior and checks expected before handoff>

Unresolved decisions:
<the exact decision requested from Fable or the human, if any>

Handoff:
<which plan/checklist/save sections and reports must be updated>
```

For significant cross-model work, the plan should preserve the task brief,
Fable architecture decision, Codex implementation plan and report, deviations,
verification evidence, and final review findings/verdict. Reports should name
what changed, what passed, what was not tested, and what remains owner-gated.

## Project-To-Coding-Agent Product Flow

The Blob product should reuse this repository workflow rather than inventing a
second one:

1. Blob enters or confirms the current project and task capsule.
2. Blob records the objective, scope, constraints, acceptance criteria, and
   validation target.
3. Routine implementation produces or dispatches a Codex packet.
4. Architectural escalation produces a focused Fable packet first, then a
   Codex implementation packet containing the decision rather than the chat.
5. The worker returns a real diff/result, verification report, or blocker.
6. Blob stores the result in task/activity state and updates durable handoff
   state.
7. GitHub actions occur only when a real diff exists and approval is satisfied.
8. Fable review is dispatched only when the task's risk justifies it.

Codex cloud is a valid no-local-computer path when the user connected it and
configured repository access. Blob also has owner-machine CLI workers for
explicit `/worker codex ...` and `/worker claude ...` requests. Those local
workers use approved absolute roots, inspect/edit access modes, write approval,
clean-tree checks, and durable process-backed run receipts; they do not replace
the task-packet workflow or the Codex cloud connector. The Ollama worker is
inspect-only. Blob must never claim implementation, review, validation, or
GitHub success without a real connector or worker result.

## Reusable Prompts

Use these as focused task bodies after the packet. Do not repeat the whole
repository guide in each prompt.

### Fable Architecture

```text
Act as the architecture owner for this task.

Read AGENTS.md, the task brief, and only the repository context needed to
resolve the documented decisions. Do not implement code unless explicitly
assigned implementation.

Produce a decisive recommendation grounded in repository evidence. Identify
assumptions, invariants, boundaries, non-goals, failure modes, relevant
migration/security/data/concurrency/compatibility implications, acceptance
criteria, and realistic rejected alternatives. End with a concise
implementation handoff and any unresolved human decision.

Optimize for the smallest coherent design that fits the existing system.
```

### Codex Implementation

```text
Implement the approved task.

Read AGENTS.md, the task brief, and the active plan. Inspect the relevant code,
tests, configuration, and nearby conventions, then translate the architectural
guidance into a concrete implementation plan.

Implement, test, and verify the smallest coherent change. Do not blindly follow
assumptions contradicted by the repository; record material deviations and why
they were necessary. Avoid unrelated cleanup.

Finish with the changed behavior, files, exact checks and results, untested or
owner-gated items, and final diff assessment.
```

### Fable Review

```text
Review the completed implementation against the task brief, architecture
decision, Codex implementation report, complete diff, and relevant surrounding
code. Do not modify files.

Report only concrete, actionable findings involving correctness, architecture,
security, migration/data safety, concurrency/retries/idempotency,
compatibility, missed requirements, unnecessary complexity, or missing
high-value tests. Support findings with repository evidence and file/line
references. Rank them Blocker, High, Medium, or Low.

End with Approve, Approve with minor changes, or Request changes, and name any
remaining validation gap.
```

## Changing This Workflow

Neither model may silently expand its own role. Recommendations from Codex,
Fable, skills, or external guidance are proposals; explicit human decisions are
authoritative.

Minor clarifications may be edited directly when they do not change ownership,
safety, approval policy, or expected token spend. Material changes use a
`Workflow Change Proposal` section in an existing or dedicated `docs/plans/`
file and require explicit owner review before changing `AGENTS.md`, model
responsibilities, or autonomy policy.

Record the equivalent of:

- proposed change and current rule
- recommendation source and reason for reconsideration
- repository evidence and observed examples
- benefits, risks, and tradeoffs
- proposed exact wording and affected files
- trial plan and success criteria
- disagreement between models, stated plainly rather than blended away
- decision, owner rationale, and review date when useful

Accepted changes must be propagated to every relevant instruction, workflow,
skill, prompt, or enforcement point in the same change. Rejected material
proposals should keep a brief rationale in the plan when it would prevent the
same debate from recurring. Promote durable architecture decisions into
`docs/architecture/`; archive or mark the coordination plan done/abandoned so
temporary material does not become a second source of truth.

Revisit model responsibilities when observed outcomes, model capability,
subscription availability, or token cost changes. Periodically remove obsolete,
duplicated, unenforceable, or ineffective guidance.

## Reviewing The Rules

A future workflow audit should:

1. Read every applicable `AGENTS.md`, `CLAUDE.md`, `.claude/` rule/skill, and
   `.codex/` skill.
2. Check contradictions, duplication, length, and unclear ownership.
3. Verify paths, commands, branch rules, and validation expectations against the
   current repository.
4. Compare the documented process with actual plans, diffs, checks, and handoff
   history.
5. Identify rules that cannot be enforced or verified and either add a narrow
   enforcement point or stop presenting them as guarantees.
6. Reassess whether model-specific responsibilities still earn their token and
   coordination cost.
7. Prefer targeted edits over broad rewrites and preserve Blob-specific rules.
8. Remove obsolete or redundant guidance rather than layering exceptions.
9. Confirm shared rules have one practical source of truth and model-specific
   files contain only real differences.
10. Report what changed, why, what evidence supports it, and what remains a
    human decision.

Optimize for clarity, brevity, enforceability, repository relevance, low context
overhead, clear ownership, and minimal duplication.

## Current Task Commands

```text
/task
/task start <objective>
/task scope <scope>
/task next <next action>
/task budget <budget>
/task blocker <blocker>
/task unblock
/task log <what happened>
/task packet [codex|claude]
/task handoff [codex|claude]
/task pause
/task resume
/task stop
/task done
```
