# Local Private Operator Plan

Status: done
Created: 2026-07-20
Last updated: 2026-07-20

## Goal

Establish the first safe local-private operator slice: explicit reasoning-brain
selection (including Anthropic), generic bounded CLI workers for Codex, Claude,
and optional Ollama, approval-gated writes/execution, allowed-root enforcement,
truthful durable run records, and a complete local operating guide. Preserve
the hosted Supabase/Postgres/mobile/billing path as dormant code.

## Verified Starting Point

- `AssistantRuntime` is already a large command/orchestration boundary; worker
  parsing and execution must live in focused modules and enter runtime through
  one injected handler.
- `server/workers/` is an empty placeholder, while SQLite and the initial
  Supabase migration already define `worker_definitions` and `worker_jobs`.
  Full worker request/result fields can be persisted in `input_json` and
  `result_json` without a schema change.
- Existing autopilot execution is Codex-specific in configuration and includes
  commit/revert behavior that is inappropriate for user-invoked generic
  workers. The new worker boundary may reuse clean-tree and Git inspection
  ideas but must not commit, push, or revert user work.
- Connector approvals are `ServiceRequest`-specific. Worker approvals must
  remain a distinct domain while sharing the conversational `/approve <id>`
  surface.
- Provider selection is currently implicit Ollama -> OpenAI -> offline.
- Installed CLI inspection on 2026-07-20 verified:
  - Codex: `exec`, `--sandbox read-only|workspace-write`, `--cd`,
    `--ephemeral`, JSONL output, and non-interactive approval policy.
  - Claude: `--print`, JSON output, `--max-turns`, `plan`/`acceptEdits`,
    explicit tools, strict MCP configuration, and no-session persistence.
  - Ollama: `ollama run <model>` is available for inspect-only delegation.

## Invariants

- Blob's runtime owns identity, state, permissions, approvals, memory, and the
  final response. A worker returns evidence; it never becomes Blob's brain.
- Worker subprocesses use argument arrays only and never `shell=True`.
- Empty allowed roots fail closed. Roots and requested working directories are
  resolved before containment checks; filesystem root, the home directory, and
  sensitive credential/config directories are rejected.
- Inspect is non-writing. Edit requires approval and a clean Git working tree.
  Execute requires approval and remains blocked unless a narrow executor is
  explicitly implemented/configured.
- Worker adapters never commit, push, merge, or copy CLI authentication tokens
  into Blob storage.
- Output is redacted and bounded before it reaches durable storage.
- Explicit brain selection never falls through to another paid provider.
- Hosted code is preserved and local mode does not require hosted auth.

## Scope

### Worker boundary

- [x] Add typed worker request/result/access/status/availability contracts.
- [x] Add fail-closed local configuration and resolved allowed-root policy.
- [x] Add a reusable subprocess runner with timeout, missing executable,
  redaction/truncation, safe command display, Git/changed-file evidence, and
  clean-tree/edit guards.
- [x] Add Codex, Claude, and inspect-only Ollama adapters using verified CLI
  flags and normal machine authentication.
- [x] Add a registry with truthful availability/auth readiness and explicit
  default selection.

### Runtime and persistence

- [x] Extend the existing worker repository to seed definitions and persist,
  list, and read complete worker-run records in `worker_jobs`.
- [x] Add an extracted worker command handler for `/workers`, `/worker status`,
  `/worker <name> <mode> <path> <task>`, `/worker runs`, and
  `/worker run <id>`.
- [x] Gate edit/execute through pending worker approvals and the existing
  `/approve <id>` conversation surface without treating workers as connectors.
- [x] Compose worker registry/handler/repository in bootstrap with minimal
  runtime wiring.

### Reasoning brains and local posture

- [x] Add an Anthropic Messages API provider with system-field conversion,
  role conversion, response parsing, timeout, and clear credential errors.
- [x] Add `BLOB_BRAIN_PROVIDER=offline|ollama|openai|anthropic`, preserving the
  old priority chain only when the selector is unset.
- [x] Add truthful `/brain` status and restart-required selection guidance.
- [x] Add explicit `BLOB_MODE=local|hosted`; local mode stays SQLite/single-user
  and does not attach Supabase terminal auth.
- [x] Extend doctor output for operating mode, brain configuration, allowed
  roots, and worker executable readiness without printing secrets.

### Tests and documentation

- [x] Add focused unit tests for path/symlink containment, fail-closed roots,
  subprocess outcomes, output hygiene, changed files, edit/execute approvals,
  registry selection, persistence, commands, Anthropic payloads, explicit brain
  selection, local hosted-auth independence, and truthful failure messages.
- [x] Update `.env.example`, local development, docs index, the autonomous
  workflow, and configuration/reasoning skill references.
- [x] Add `docs/architecture/local-operator.md` and a service-style CLI worker
  document with official installation/auth links, security boundaries,
  failure modes, validation, and current limitations.
- [x] Mirror completion in `docs/checklist.md`, append the save-file row, and
  mark this plan done.

## Expected Files

- `server/workers/*.py`
- `server/assistant_api/{bootstrap,runtime,session,doctor,worker_commands,brain_commands}.py`
- `server/reasoning/{anthropic_provider,__init__}.py`
- `server/storage/{repositories,__init__,bootstrap}.py`
- `tests/test_workers.py`, `tests/test_worker_commands.py`,
  `tests/test_reasoning_anthropic_provider.py`, and focused existing tests
- `.env.example`, `docs/dev/local-development.md`,
  `docs/architecture/local-operator.md`, `docs/services/cli-workers.md`,
  `docs/README.md`, `docs/dev/autonomous-agent-workflow.md`,
  `docs/checklist.md`, `docs/saves/current-handoff.md`
- applicable `.codex/skills/blob-*/` reference updates

## Risks And Mitigations

- **CLI sandbox differences:** use only flags verified on installed versions;
  deny dangerous/full-access modes; keep allowed-root validation server-side;
  document that process-level read isolation still depends on each CLI's own
  sandbox and is not a hardened container boundary.
- **Dirty-tree ambiguity:** require a clean tree for edits; snapshot before and
  after; report changes and HEAD movement; never auto-revert.
- **Secret leakage:** never persist inherited environment or auth-probe output;
  redact common key/token patterns before truncation and storage; replace the
  prompt in command display with a placeholder.
- **Long synchronous runs:** bound every run with a timeout. Background/durable
  resume is a later phase.
- **Runtime growth:** one handler field and two narrow dispatch calls only;
  command parsing, approvals, formatting, and execution stay outside runtime.
- **Hosted compatibility:** reuse the already mirrored worker tables and do not
  remove hosted modules, migrations, routes, or clients.

## Validation

- [x] Focused worker/brain/bootstrap/HTTP tests: 60 passed.
- [x] `.venv/bin/python -m unittest discover -s tests`: 688 passed, zero
  skips.
- [x] `npm run check`: 688 backend tests, mobile/desktop/web typechecks, and
  39 web tests passed.
- [x] `.venv/bin/python -m server.assistant_api.doctor`: local/offline posture,
  temporary SQLite database, allowed root, and CLI readiness reported
  truthfully.
- [x] `.venv/bin/python -m server.storage`: temporary database initialized.
- [x] Actual terminal entrypoint started locally without Supabase; command-level
  probes passed for `/brain`, `/workers`, root escape, and edit approval.
  Persisted fake success and failed-process truthfulness are covered by the
  focused test seam; no paid worker task was invoked.
- [x] Preflight 2026-07-20: passed (0 failures, 4 warnings); 46 changed paths;
  suite: Ran 688 tests in 4.572s; OK. Warnings were the unpushed topic branch
  and declared owner grants for `.env.example`, `AGENTS.md`, and `fly.toml`.

No localhost/dev server will be started; the user requested smoke checks but
the repository's standing rule permits command-level probes and forbids
automatic dev-server startup.

## Follow-Up

On 2026-07-20 the owner clarified that local computer, mobile cloud, and
self-hosted server must all work now. The completed two-profile boundary was
extended without reopening this plan; see
`three-deployment-profiles-plan-2026-07-20.md`.

## Explicit Non-Goals

- No unrestricted shell or home access, desktop/browser/email control, hidden
  background autonomy, permanent microphone listening, root execution,
  automatic commit/push/merge, credential automation, or microservice split.
- No claim that plain `ollama run` can edit files.
- No hardened OS/container sandbox in this first slice.
- No runtime brain hot-swap; `/brain <provider>` truthfully requires an env
  change and restart.

## Recommended Follow-Up

Move worker execution into a durable background queue with cancellation,
approval expiration/replay protection, stronger OS-level isolation, optional
validation profiles, and explicit bounded execute workflows. Only after that
should precise natural-language routing or scheduled worker dispatch be added.
