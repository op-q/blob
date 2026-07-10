# Self-Hosted (Ollama) Dev-Model Lane Plan

Status: active
Created: 2026-07-10
Last updated: 2026-07-10

## Goal

Give the repository workflow — and eventually Blob the product — an optional
self-hosted coding-model lane via Ollama, usable for cheap, offline, or
privacy-sensitive low-risk implementation. It must sit alongside Codex Sol and
Claude Fable, never replace the reasoning brain, and never weaken the
verify-everything discipline.

Two tracks, cheapest first:

- **Track A — workflow lane (docs, near-term):** add a "local model" tier to
  `docs/dev/autonomous-agent-workflow.md` for low-risk mechanical work and
  offline fallback, following that doc's own `Workflow Change Proposal` process.
- **Track B — Blob feature (larger, later):** a local-coding-worker execution
  adapter so Blob's do-loop can delegate real coding to a self-hosted model,
  gated by the same approval and never-touch rules as the Codex path.

## Verified Context

- Blob already uses Ollama as a **reasoning brain** (`OLLAMA_MODEL` selection
  order in `AGENTS.md` / `docs/dev/local-development.md`). That is the brain, not
  a coding executor. This plan does not touch it.
- Blob's **do-loop** delegates real coding to the `codex_cloud` connector
  (`server/connectors/codex_cloud.py`) via `ConnectorExecutor`
  (`respond_to_codex_intent` in `server/assistant_api/runtime.py`): `ask_code`
  answers directly; write-ish work uses approval-gated `submit_task`.
- The autopilot executor (`server/autopilot/executor.py`) is already
  **delegate-agnostic**: `.env.example` exposes `BLOB_AUTOPILOT_CODEX_CMD`
  (default `codex exec --sandbox workspace-write`) and `BLOB_AUTOPILOT_CHECK_CMD`
  (the validation command that must pass before any commit). A self-hosted model
  can be wired through this indirection instead of a bespoke path.
- Autopilot never-touch list and connector approval gates apply to any executor.
- Small local coding models (e.g. `qwen2.5-coder`, `deepseek-coder`) are weaker
  than Codex/Fable — they belong on low-risk, well-specified, mechanical work.
- Related direction already in flight: `general-tool-use-loop-plan-2026-07-08.md`
  and `self-building-connectors-plan-2026-07-07.md`.

## Decisions

- Keep **reasoning brain** and **coding executor** as separate adapters. Do not
  conflate `OLLAMA_MODEL` (the brain) with the coding worker.
- Reuse the existing delegate-command indirection
  (`BLOB_AUTOPILOT_CODEX_CMD` + `BLOB_AUTOPILOT_CHECK_CMD`) and
  `ConnectorExecutor` rather than inventing a parallel path.
- The local lane is **opt-in and risk-limited**. Codex Sol / Claude Fable stay
  the default for anything non-trivial or risky.
- Ship Track A first (immediately useful, doc-only). Track B is a larger
  follow-up that needs a sandbox, a service doc, and tests before enablement.
- Never claim a coding/validation/GitHub result without a real worker result
  (existing truthfulness rule).

## Scope

Track A:

- `docs/dev/autonomous-agent-workflow.md` (add the local-model lane)
- this plan; `docs/plans/README.md` index

Track B (future, gated):

- a service doc under `docs/services/` per `docs/rules/SERVICE_DOCS.md`
- a local-coding-worker execution path (delegate command + sandbox + check
  command) routed through `ConnectorExecutor` with approval gates
- `.env.example` variables for the local worker
- tests (fake worker / injected transport), then optional natural-language
  intent wiring

## Non-Goals

- Not replacing or re-selecting the reasoning brain.
- Not making a local model the default for risky, ambiguous, or security-,
  auth-, migration-, or money-adjacent work.
- No unsandboxed diff application; no auto-commit without the check passing.
- No new always-loaded instruction bloat; detailed guidance stays in the
  on-demand workflow doc.

## Phases

Track A:

- [ ] Add a "Local Model Lane" subsection to the workflow doc via a
  `Workflow Change Proposal` (owner review): when to use, when not to use,
  required verification, and the "weak model → low-risk only" rule.

Track B (later):

- [ ] Evaluate a local coding harness (e.g. `aider` + Ollama, or a minimal
  `ollama run <coder>` + patch-apply wrapper) and a model
  (`qwen2.5-coder` / `deepseek-coder`), on GPU and CPU.
- [ ] Write the service doc per `SERVICE_DOCS.md`.
- [ ] Wire the local worker through the delegate-command indirection and
  `ConnectorExecutor`, reusing `BLOB_AUTOPILOT_CHECK_CMD` as the mandatory
  pre-commit gate, with approval-gated writes.
- [ ] Add `.env.example` vars and tests (fake worker).
- [ ] Validate on a real low-risk task; record the actual diff + check result.

## Risks And Mitigations

- **Weak model produces bad diffs:** low-risk-only scope; the check command must
  pass before any commit; writes stay approval-gated.
- **Sandbox escape / destructive action:** workspace-write sandbox only; the
  never-touch list and approval gates apply unchanged.
- **Scope creep into the reasoning brain:** keep the two adapters separate; this
  plan never edits `OLLAMA_MODEL` selection.
- **Over-claiming:** the truthfulness guard already forbids claiming a result
  without a real worker return; reuse it.

## Validation

- Track A: reread the workflow doc for coherence, no mandatory local-model use,
  clear ownership; confirm referenced paths/commands exist.
- Track B: tests green; a real low-risk run with the check command passing; then
  `.venv/bin/python scripts/agent_preflight.py`.

## Acceptance Criteria

- The workflow doc has a clear, risk-limited local-model lane.
- A documented, approval-gated path exists (or is specced) for a self-hosted
  coding worker that reuses the delegate/validation indirection.
- Codex Sol / Claude Fable remain the defaults; the reasoning brain is untouched.
- No capability is claimed without a real worker result.
