# Codex Sol And Claude Fable Workflow Plan

Status: done
Created: 2026-07-10
Last updated: 2026-07-10

> Closeout (2026-07-10): landed on `dev`. The `apps/web/src/lib/metadata.ts`
> change is no longer an unrelated stray — the owner decided `BLOB` is the
> canonical wordmark (2026-07-10), so metadata, the README hero, and the site
> description were aligned to `BLOB` in a separate branding commit. The stale
> `blob-version-history.md` references in `.claude/skills/` were repointed to
> `docs/saves/current-handoff.md`.

## Goal

Leave Blob with one practical, low-overhead repository workflow in which Codex
Sol normally owns implementation and Claude Fable is used selectively for
architecture, ambiguous investigation, and high-risk review. Human task
instructions always override these defaults.

## Verified Context

- `AGENTS.md` is the canonical engineering contract and the only root Codex
  instruction file. Codex loads it automatically from the repository hierarchy.
- `CLAUDE.md` currently tells Claude to read `AGENTS.md` but does not import it.
  Claude Code loads `CLAUDE.md`, not `AGENTS.md`, unless an `@AGENTS.md` import
  or equivalent configuration is present.
- `docs/dev/autonomous-agent-workflow.md` already owns coding-agent coordination,
  task packets, reusable prompts, and the Blob-to-worker product flow.
- `docs/plans/` already stores full multi-step plans; `docs/saves/current-handoff.md`
  stores compact session continuity. A new task/RFC hierarchy would duplicate
  those systems.
- There are no repository ADR or RFC templates. Durable architecture belongs in
  `docs/architecture/`; temporary coordination belongs in the active plan.
- `.claude/skills/` and `.codex/skills/` intentionally expose tool-specific
  skill libraries, but several shared Claude copies still reference the deleted
  `docs/saves/blob-version-history.md` or otherwise lag their Codex copies.
- The working tree contains an unrelated user change in
  `apps/web/src/lib/metadata.ts`; this task must not modify it.

## Decisions

- Keep shared engineering and safety rules in `AGENTS.md`; keep `CLAUDE.md`
  short, import the shared guide, and add only Fable-specific defaults.
- Keep detailed workflow guidance in `docs/dev/autonomous-agent-workflow.md`
  rather than expanding the already-large always-loaded guide.
- Use existing plan files as the optional significant-task handoff record.
  Small tasks continue to use the checklist/save file without a plan.
- Use a section in an existing plan for workflow-change proposals. Material
  responsibility changes still require explicit owner review because
  `AGENTS.md` and autonomy policy are owner-gated.
- Keep the mirrored skill directories for loader compatibility, but align stale
  shared copies during this change. Do not invent a new synchronization tool
  without evidence that maintenance cost justifies it.
- Do not make Fable review mandatory. Escalation is risk-based, and a direct
  human assignment can override either model's default role.

## Scope

- `AGENTS.md`
- `CLAUDE.md`
- `docs/dev/autonomous-agent-workflow.md`
- `docs/plans/README.md`
- `docs/README.md`
- stale shared files under `.claude/skills/` when a current Codex counterpart
  exists, plus `.claude/skills/blob-skill-index/SKILL.md`
- `docs/saves/current-handoff.md`

## Non-Goals

- No product runtime, task-schema, connector, prompt, or UI changes.
- No new ADR/RFC/task-document subsystem.
- No requirement to use Fable for routine work.
- No attempt to collapse model-specific skill directories into symlinks or add
  a generator without validating both tools' cross-platform behavior.
- No commit, push, deploy, or hosted operation.

## Phases

- [x] Inspect all root instructions, hidden model configuration, architecture,
  development docs, plans/saves, scripts, package checks, CI, generated-file
  rules, current worktree state, and relevant history.
- [x] Add compact shared defaults and reliable Claude import behavior.
- [x] Rewrite the detailed workflow around Codex ownership, selective Fable
  escalation/review, focused handoffs, and token discipline while preserving
  Blob's existing task-packet product flow.
- [x] Extend the existing plan contract with optional cross-model handoff and
  workflow-proposal records; update the docs index.
- [x] Align stale Claude skill copies and fix the obsolete save-file path.
- [x] Reread all changed files, search for contradictions and broken paths,
  inspect the final diff, run the relevant preflight, and append a compact save
  row. Mark this plan done.

## Risks And Mitigations

- **Context bloat:** keep `AGENTS.md` additions compact and place procedures in
  the on-demand workflow doc.
- **Role rigidity:** state that roles are defaults and explicit human
  instructions win.
- **Architecture theater:** require repository evidence, a concrete decision,
  and unresolved choices before escalation; do not ask Fable to broadly inspect
  the repository without a focused objective.
- **Handoff clutter:** use plan sections only for significant cross-model work;
  archive ordinary session state in the existing save log.
- **Duplicated rules:** name one owning file for each rule and link rather than
  restating long safety, command, or architecture sections.
- **Skill drift:** align known stale copies now and document that the canonical
  repository contract outranks skills.

## Validation

- Confirm `CLAUDE.md` contains a real `@AGENTS.md` import and no duplicate shared
  contract.
- Search all agent/workflow files for the removed
  `docs/saves/blob-version-history.md` path.
- Confirm referenced paths and repository commands exist.
- Review changed Markdown for contradictory ownership, mandatory routine Fable
  use, or silent workflow-change authority.
- Run `.venv/bin/python scripts/agent_preflight.py --owner-approved AGENTS.md`.
  This is a documentation-only change, so the full application check is not
  required unless preflight or the diff reveals a code impact.
- Inspect `git diff --check`, `git diff --stat`, and the complete final diff.

## Acceptance Criteria

- Both models receive the shared engineering contract from one practical source.
- Codex Sol clearly owns routine implementation through verification.
- Claude Fable has focused escalation and review criteria with token discipline.
- Significant work can transfer through a plan/task brief plus reports without
  conversation replay.
- Workflow recommendations follow an explicit proposal and owner-review path.
- Future rule audits have a concise, evidence-based checklist.
- No product code or unrelated user changes are modified.
