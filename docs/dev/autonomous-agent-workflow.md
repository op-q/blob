# Autonomous Agent Workflow

This document defines the dev-first workflow for using Blob to coordinate AI
coding agents. It is not the whole product direction. It is the first practical
arena for Blob as a general attention-preserving operator.

## Goal

The user should not need to write a new prompt after every small development
task.

Blob should hold the project intent, prepare bounded task packets, coordinate
Codex or Claude, run validation when appropriate, update handoff state, and
continue until it reaches a real decision, risk, blocker, or budget limit.

## Startup Loop

When asked to continue work on this repository, the acting agent should:

1. Read `AGENTS.md`.
2. Read `docs/saves/blob-version-history.md`.
3. Read `docs/product/blob-v1-goals.md`.
4. Read `docs/product/attention-operator.md`.
5. Read `docs/checklist.md`.
6. Run `git status --short`.
7. Preserve all user or other-agent changes.
8. Pick the most relevant bounded checkpoint unless the user gave a specific
   task.
9. Make one coherent slice.
10. Validate the slice.
11. Update `docs/checklist.md` and `docs/saves/blob-version-history.md` after
    meaningful work.

If the user gave a direct task, follow that task first. Use the checklist only
to choose the next step when the user asks Blob to continue autonomously.

## Autonomy Levels

Blob should treat autonomy as a mode attached to a task, not as a vague
personality trait.

- Discuss: explain, compare, or plan only.
- Draft: write docs, prompts, notes, or proposed code without applying risky
  external actions.
- Implement: edit local files, add tests, and run local validation inside the
  repository.
- Continue: keep choosing the next bounded local checkpoint until blocked or
  the budget ends.
- Delegated routine: scheduled or repeated work. This requires durable task
  records, run logs, pause/stop controls, and approval policy before production
  use.

Early agents may simulate these modes through prompts and handoff notes. Blob's
server should eventually store them as durable task/routine state.

## Stop Conditions

The agent should stop and ask the user when:

- the next step changes product direction
- there are multiple reasonable paths with meaningful tradeoffs
- the work requires credentials, scopes, paid resources, or external account
  access
- a command would be destructive or affect hosted infrastructure
- tests fail for reasons outside the current slice
- the repo has conflicting user changes in files that must be edited
- the task budget is exhausted

The question should be concrete and small. Avoid asking "what next?" when the
checklist or save file already gives the next safe move.

## Task Packet

Blob should hand coding agents a compact task packet instead of a loose prompt.
The same task capsule can produce a generic packet or a target-specific packet
for Codex or Claude.

```text
/task packet
/task packet codex
/task packet claude
/task handoff codex
/task handoff claude
```

```text
Objective:
<one concrete outcome>

Why:
<how this serves Blob's current product direction>

Scope:
<files, modules, or docs likely involved>

Constraints:
<architecture, safety, style, and product rules that matter>

Allowed actions:
<local edits, tests, docs, read-only inspection>

Approval required:
<push, deploy, external service, destructive command, credentials>

Validation:
<commands or checks expected before handoff>

Handoff:
<what to update in checklist/save and what to report>
```

## Project To Coding-Agent Flow

The MVP target is one conversation that can drive a real code change from a
Blob project:

1. Blob enters or confirms the current project.
2. Blob records the objective, scope, constraints, and validation target.
3. Blob produces or dispatches a Codex task packet.
4. Codex returns a result with either a real diff/proposed files, validation
   output, or a blocker.
5. Blob stores the result in task/activity state.
6. Blob routes "open a PR" through GitHub only when a real diff is available
   and approval is satisfied.
7. Blob can produce a Claude review/handoff packet for the same project state.

Codex web/cloud is a valid no-local-computer path when the user has connected
GitHub in Codex and configured the repository environment. In that mode Codex
works in a hosted container, checks out the repository, edits files, runs
checks, shows a diff, and can open a pull request through its GitHub
integration. Blob still needs to track this as project work and must not claim
success without a real Codex/GitHub result.

Current repair checkpoints from the 2026-07-06 terminal chat shakeout:

- Route natural project mutations such as "create a project called X",
  "enter it", and "enter X" through server-owned project logic.
- Route "use Codex for this task" from current project state to Codex packet
  creation or real dispatch.
- Route Codex status/key-health questions deterministically.
- Stop leaking internal connector ids such as `codex_cloud` in user-facing
  speech.
- Accept a real Codex diff/result into Blob state before GitHub PR creation.
- Route "ask Claude to review" to a Claude task packet or an honest manual
  handoff.
- Route natural current-task and connector-inventory questions to server state.

## Start Prompt For Codex Or Claude

Use this when starting a fresh coding-agent session for Blob:

```text
You are working in /home/user/code/blob.

Read AGENTS.md first. Then read:
- docs/saves/blob-version-history.md
- docs/product/blob-v1-goals.md
- docs/product/attention-operator.md
- docs/checklist.md

Run git status --short before changing files. Preserve user and other-agent
changes.

Work as a bounded autonomous implementer. If I gave a specific task, do that
task. If I asked you to continue Blob work, pick the highest-value unchecked
checkpoint that fits the current focus and make one coherent slice.

Keep Blob server-first. Do not turn it into a generic model wrapper. Do not use
external services unless the user has connected or approved them. Add tests for
behavior changes. Update docs/checklist.md and docs/saves/blob-version-history.md
after meaningful work.

Stop only for real blockers, risky choices, credentials, destructive commands,
or product-direction decisions.
```

## Worker Prompt Template

Use this when Blob is delegating one bounded slice:

```text
Objective:

Why:

Scope:

Constraints:

Allowed actions:

Approval required:

Validation:

Handoff:
```

## Review Prompt Template

Use this when asking another agent to inspect finished work:

```text
Review the current changes in /home/user/code/blob.

Read AGENTS.md and the relevant docs for the touched area. Take a code-review
stance: find bugs, regressions, policy violations, missing tests, and unclear
handoff state. Do not rewrite the implementation unless asked.

Report findings first with file and line references. If there are no findings,
say so and name any remaining validation gap.
```

## First Linux Prototype Slice

The first runnable local prototype should not try to automate every agent
surface at once.

Build toward this sequence:

1. A durable task capsule model for one active objective.
2. A terminal command that shows current objective, status, next action,
   blocker, and recent run log.
3. A command that drafts a task packet for Codex or Claude from the current
   objective and repo docs.
4. A local run-log entry after validation.
5. A pause/stop state that the user can trigger at any time.

This gives Blob the first useful operator loop without needing hidden
background execution, paid APIs, or brittle desktop automation.

Current terminal command shape:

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
