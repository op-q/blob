# Project Agent Kit Plan (make any coding repo agent-ready)

Status: proposed
Created by: Codex, 2026-07-07
Last updated: 2026-07-07

Read `AGENTS.md`, `docs/saves/blob-version-history.md`,
`docs/product/companion-thesis.md`, and
`docs/dev/autonomous-agent-workflow.md` before working this plan. Work on
`dev` only; never push; owner commits unless explicitly told otherwise.
Update checkboxes here as work lands.

## Progress Checkpoint

- [ ] Phase 1: define the portable kit contract.
- [ ] Phase 2: inspect a target repo and infer its real workflow.
- [ ] Phase 3: generate project-specific docs and preflight files.
- [ ] Phase 4: wire the setup flow into Blob conversation.
- [ ] Phase 5: route setup through GitHub/Codex/Claude safely.
- [ ] Phase 6: prove it on a non-Blob repo and keep it maintained.

## Context

Blob is going to help users code with Codex, Claude, and GitHub. Most users
will not know they should first create an agent operating manual, validation
commands, save-file, plans folder, branch rules, protected-path rules, and an
end-of-session preflight. Blob should notice that gap and offer to set up a
small project-specific agent kit before substantial delegated coding work.

This is not a dashboard. The user talks to Blob:

- "help me build this app"
- Blob inspects the connected repo.
- Blob says the repo is not agent-ready yet and asks whether to add a small
  operating manual and safety checks.
- With approval, Blob creates a PR or local commit that teaches future coding
  agents how to behave in that repo.

The kit should borrow the pattern of this repo, not copy Blob-specific rules
wholesale. A Next.js app, Rails app, Python package, and game prototype need
different commands, protected paths, and handoff docs.

## Product Rules

- Blob asks before writing kit files. Setting up repo policy is a write action.
- The generated kit is project-specific: stack, package manager, branch model,
  test commands, CI, deployment, secrets, and owner preferences are inferred
  from the repo and confirmed when uncertain.
- The kit never stores secrets and never asks for credentials in docs.
- Blob must not invent validation commands. Unknown commands are written as
  "unknown, ask the owner" or omitted until discovered.
- The generated docs are for coding agents and humans, not a second product UI.

## Phase 1 - Portable Kit Contract

- [ ] Define the minimum file set:
  - `AGENTS.md` or append-safe equivalent if one already exists.
  - `docs/plans/README.md`.
  - `docs/saves/project-history.md`.
  - `docs/checklist.md` or a small `docs/roadmap.md` when the repo already has
    a checklist convention.
  - `scripts/agent_preflight.py` or a stack-native equivalent.
- [ ] Define optional files:
  - `docs/dev/agent-preflight.md`.
  - `docs/dev/agent-workflow.md`.
  - `.github/pull_request_template.md` only when the repo already uses GitHub
    PRs or the owner approves adding one.
- [ ] Create reusable templates under Blob's server-owned implementation area
  (not copied from this repo at runtime by string hacks).

**Acceptance:** one documented kit contract names required files, optional
files, and when Blob should refuse or ask the owner.

## Phase 2 - Repo Inspection

- [ ] Build a read-only repo inspector that detects:
  - language/framework signals (`package.json`, `pyproject.toml`, `Cargo.toml`,
    `Gemfile`, `go.mod`, etc.).
  - package manager and lockfile.
  - test/typecheck/lint/build commands from scripts, config, and CI.
  - default branch and local branch policy.
  - protected paths (`.env*`, secrets, migrations, deploy config, auth/billing
    code, infrastructure config) with conservative defaults.
  - existing agent docs so Blob updates instead of duplicating.
- [ ] Produce a structured inspection report in `content`; Blob's speech stays
  brief and characterful.
- [ ] Unknowns are explicit. The inspector can say "I do not know the build
  command yet."

**Acceptance:** fixture repos for Node, Python, and mixed monorepos produce
correct stack/command/protected-path reports without writing files.

## Phase 3 - Generate Project-Specific Kit Files

- [ ] Generate docs from the inspection report plus owner-confirmed choices.
- [ ] Preflight checks should be stack-aware:
  - branch/worktree hygiene.
  - protected-path warnings/failures.
  - changed-code-without-tests warning.
  - save-file/update reminder.
  - configured validation commands.
- [ ] Existing files are merged conservatively:
  - never overwrite an existing `AGENTS.md` without showing a diff.
  - append sections only when headings are missing.
  - preserve project-specific human docs.
- [ ] Generated output includes a short "how future agents resume" section.

**Acceptance:** fake repo tests prove the generator creates expected files,
preserves existing docs, and refuses ambiguous overwrites without approval.

## Phase 4 - Conversation Flow

- [ ] Add a deterministic route for phrases like:
  - "make this repo agent-ready"
  - "set up Codex/Claude docs"
  - "prepare this project for coding agents"
- [ ] If a user asks Blob to code in a repo with no agent kit, Blob can offer
  setup first, but must still obey the user's answer if they say to continue
  without it.
- [ ] Confirm before write:
  - files to add/change.
  - validation commands Blob believes are real.
  - protected paths and owner-gated areas.
  - whether to make a local commit, leave a diff, or open a PR.
- [ ] Results render file lists and next steps in `content`.

**Acceptance:** runtime tests cover offer, refusal, confirmation, and
successful setup without invoking the model for permission decisions.

## Phase 5 - GitHub / Codex / Claude Integration

- [ ] For GitHub-connected repos, Blob can open a PR titled "Make repo
  agent-ready" after approval.
- [ ] For local repos, Blob can leave the diff uncommitted or commit locally
  only when explicitly asked.
- [ ] Codex/Claude task packets include the generated kit paths so delegated
  workers read them first.
- [ ] Future autopilot runs require the target repo to have an agent kit or an
  explicit owner override.

**Acceptance:** fake GitHub/Codex tests show Blob creates the kit diff, routes
it through existing approval gates, and never pushes without a grant.

## Phase 6 - Proof And Maintenance

- [ ] Prove on a small non-Blob repo:
  - inspect.
  - generate kit.
  - run preflight.
  - delegate one tiny Codex/Claude task using the new docs.
  - confirm the follow-up agent can resume from `project-history.md`.
- [ ] Add a "refresh agent kit" flow when project scripts or branch policy
  change.
- [ ] Add a version marker so Blob can say whether a repo's kit is stale.

**Acceptance:** a fresh agent with no chat context can read the generated kit,
run the right checks, and finish a tiny task without asking the owner for
basic workflow facts already present in the repo.

## Owner Decisions Needed

- [ ] Default file name when a repo already has `AGENTS.md` with unrelated
  content: merge into it, create `BLOB_AGENTS.md`, or ask every time.
- [ ] Whether Blob should offer kit setup before every first coding task, or
  only when the task is write-classed.
- [ ] Whether adding `.github/pull_request_template.md` is in v1 scope.

## Validation Rules

Use fixture repos in temp directories. Do not run generated preflight scripts
against the Blob repo as the only proof. The generator must be tested against
existing-file collisions, unknown package managers, and monorepo command
detection. Docs-only phases can run preflight with `--no-tests`; behavior
phases need the backend suite.

## Kickoff Prompt For A Fresh Agent

```text
Read AGENTS.md, docs/saves/blob-version-history.md,
docs/dev/autonomous-agent-workflow.md, and
docs/plans/project-agent-kit-plan-2026-07-07.md. Work on dev only; do not
push. Implement the next unchecked phase. Keep the kit project-specific:
inspect first, confirm uncertainty, and do not copy Blob's rules wholesale.
Update this plan's checkboxes, docs/checklist.md, and the save-file Message
Log row when you stop.
```
