# Plans

Full AI-created plans with checkbox progress. The binding rules live in
`AGENTS.md` (Coding Rules); this file makes them unmissable and indexes what
is here.

## The plan contract (every agent, every session)

1. **Write plans in full.** When a multi-step plan is created (plan mode or
   otherwise), save the ENTIRE plan as
   `docs/plans/<topic>-plan-YYYY-MM-DD.md` before or as implementation
   starts. Never compress a plan to a chat summary — preserve context,
   phases, file lists, risks, validation steps, kickoff prompts, and open
   questions so any agent can resume on another machine with zero chat
   history.
2. **Update checkpoints while working.** Flip finished items from `[ ]` to
   `[x]` in the plan file as work lands, add brief inline notes for
   blockers or scope changes, and date-stamp material updates
   (`Last updated:`).
3. **Mirror and link.** Mirror roadmap-level progress into
   `docs/checklist.md`, and link the plan from
   `docs/saves/current-handoff.md` when it becomes the active handoff
   path. Append a save-file Recent Message Log row when you stop working.
4. **Before starting any plan:** read `AGENTS.md`, then the save file's
   Current Save + recent Message Log rows — plans record intent at writing
   time; the repo may have moved. Verify a plan's "Context" claims against
   the source before building on them, and fix the plan if it drifted.
5. **Status header:** every plan carries `Status: proposed | active |
   done | abandoned`. Exactly one plan should normally be the save file's
   active handoff path at a time. Mark abandoned plans instead of deleting
   them, with one line saying why.

## Significant Cross-Model Handoffs

Use the existing plan as the coordination record when Codex Sol and Claude
Fable both work on a significant task. Do not create a parallel AI task or RFC
system, and do not paste full conversations into the plan.

Add only the sections the task needs:

- goal and current behavior
- constraints, invariants, non-goals, and relevant repository evidence
- decisions required and acceptance criteria
- Fable architecture decision and rejected alternatives
- Codex implementation plan and implementation report
- material deviations from the architecture, with reasons
- verification performed and validation gaps
- final review findings, dispositions, and verdict

Keep temporary coordination concise. Promote durable system decisions into the
appropriate `docs/architecture/` source of truth, then mark the plan done or
abandoned.

Material changes to model ownership, safety, approvals, or expected token spend
use a `Workflow Change Proposal` section in a plan and require explicit owner
review. The proposal fields and evaluation rules live in
`docs/dev/autonomous-agent-workflow.md`.

## Active
- [`project-scoped-connectors-plan-2026-07-14.md`](./project-scoped-connectors-plan-2026-07-14.md)
  — work order F (next Codex work order): per-project key/MCP isolation —
  nullable connection scope (migration 0021), effective-scope execution
  gate, connect flows that ask the scope question, plus the Phase 0 bug
  slice (exit-to-global phrase, add-connector parse, honest connect speech).
- [`mobile-first-mvp-plan-2026-07-07.md`](./mobile-first-mvp-plan-2026-07-07.md)
  — the current handoff path. All code phases done (web connect-panel
  removed 2026-07-08). Remaining: phone LAN rehearsal (owner), test `.riv`
  on a dev build (owner/designer).
- [`autopilot-completion-plan-2026-07-07.md`](./autopilot-completion-plan-2026-07-07.md)
  — activated 2026-07-08; Phases A, C, D, and E are done, while Phase B is
  partial. Next agent-buildable slice: move cycle execution into the
  background lane; output-only delegation remains deprioritized. Phase F is
  the owner-watched away demo. Also holds the duplicate-`0011_`
  migration-numbering owner decision.
- [`scheduler-and-routines-plan-2026-07-07.md`](./scheduler-and-routines-plan-2026-07-07.md)
  — work order A of the morning-briefing sprint: Phases 1–4 are complete
  locally as of 2026-07-13; Phases 5–6 remain deferred. Pinned defaults live
  in the morning-briefing plan's Fable architecture decision section.
- [`docs-organization-plan-2026-07-07.md`](./docs-organization-plan-2026-07-07.md)
  — checklist/docs split.
- [`local-model-dev-lane-plan-2026-07-10.md`](./local-model-dev-lane-plan-2026-07-10.md)
  — optional self-hosted (Ollama) coding-model lane: Track A adds a risk-limited
  local-model tier to the agent workflow; Track B's first inspect-only worker
  slice now lives in the generic local-worker boundary, while a live low-risk
  model run and safe patch/application mechanism remain open.

## Done

- [`three-deployment-profiles-plan-2026-07-20.md`](./three-deployment-profiles-plan-2026-07-20.md)
  — completed 2026-07-20: local computer, Supabase/Postgres mobile cloud, and
  owner-token self-hosted server profiles, with future subscription code kept
  intact and cross-deployment continuity named as follow-up.

- [`local-private-operator-plan-2026-07-20.md`](./local-private-operator-plan-2026-07-20.md)
  — completed 2026-07-20: generic Codex/Claude/Ollama CLI workers, Anthropic
  brain, explicit brain/local-mode selection, filesystem and approval
  boundaries, durable run evidence, and the local-private operating guide.

- [`ai-agent-workflow-plan-2026-07-10.md`](./ai-agent-workflow-plan-2026-07-10.md)
  — completed 2026-07-10: Codex Sol / Claude Fable division of work, the
  `CLAUDE.md` `@AGENTS.md` import, the workflow-change proposal process, and the
  stale save-file path cleanup in `.claude/skills/`.

- [`trial-access-gate-plan-2026-07-09.md`](./trial-access-gate-plan-2026-07-09.md)
  — completed 2026-07-10: database-owned roles/subscriptions, three-day trial
  from verified email, fail-closed server gates, and Android forced-sleep UI.
  Hosted migration push and physical-account rehearsal remain owner operations.

## Proposed (the hard-problems library, written 2026-07-07)

Written to survive agent/token turnover; each has phases, gates, owner
decisions, and a kickoff prompt for a fresh agent.

- [`general-tool-use-loop-plan-2026-07-08.md`](./general-tool-use-loop-plan-2026-07-08.md)
  — **the capability keystone.** Today only hand-wired connectors (codex,
  github, weather) are reachable by talking; this builds the one general loop
  (model proposes a tool call → server validates → `ConnectorExecutor` runs it
  → result in Blob's voice) so EVERY connector, including all MCP tools,
  becomes usable in conversation. Closes checklist M9. The most direct path to
  "use anything, help with anything."

- [`companion-concurrency-plan-2026-07-07.md`](./companion-concurrency-plan-2026-07-07.md)
  — talking while working: unlock read-only work parallelism, named
  threads, proactive follow-ups, the blind-log-review evidence run.
- [`self-building-connectors-plan-2026-07-07.md`](./self-building-connectors-plan-2026-07-07.md)
  — demand → research → reviewer-AI gate → catalog growth, with planted
  adversarial candidates as the proof.
- [`token-aware-delegation-plan-2026-07-07.md`](./token-aware-delegation-plan-2026-07-07.md)
  — banked work orders dispatched when token windows reset; budget-signal
  capture; no speculative spending.
- [`project-agent-kit-plan-2026-07-07.md`](./project-agent-kit-plan-2026-07-07.md)
  — Blob sets up project-specific `AGENTS.md`, plan/save docs, checklist, and
  a stack-aware preflight so user coding repos are ready for Codex/Claude work.
- [`oauth-and-remote-mcp-plan-2026-07-07.md`](./oauth-and-remote-mcp-plan-2026-07-07.md)
  — the two hardest services: Calendar OAuth (token refresh + mobile-first
  connect flow) and remote MCP over Streamable HTTP with SSRF/injection
  guards.
- [`postgres-switch-and-hosted-multiuser-plan-2026-07-07.md`](./postgres-switch-and-hosted-multiuser-plan-2026-07-07.md)
  — one repository protocol, two backends; data migration tool; hosted
  hardening and cutover/rollback policy.

## Suggested order (dependencies, not law)

If the goal is "Blob becomes a good tool for many people and jobs," the
**general tool-use loop is the keystone** — until it exists, adding connectors
does not make Blob more capable in conversation, and its Phase 5 also delivers
the MCP execution surface that self-building connectors needs. Build it before
breadth work.

Scheduler and autopilot-completion unlock the most (delegation Phase 3 and
companion Phase 4 both lean on them). Self-building connectors Phase 0 (MCP
execution surface) is tiny and unblocks its whole track. Project Agent Kit is
user-facing and can ride right after the GitHub/Codex demo path: it makes
other repos safer before Blob delegates substantial coding work into them. The
Postgres switch is deliberately last unless hosting becomes urgent — the MVP
demo runs on LAN SQLite.
