# Blob Agent Handoff Save

This is Blob's lightweight cross-agent save file. Its main job is to let the
user switch from Codex to Claude, or from one agent session to another, when
tokens run out.

Use this file after meaningful work sessions. Keep entries compact, factual,
and useful for the next agent. Do not turn it into a full changelog; the purpose
is continuity, not release history.

## Current Save

- Date: 2026-06-26
- Why this file exists: preserve enough working context that Claude or a fresh
  Codex session can continue smoothly when the active agent runs out of tokens.
- Current focus: make Blob a general attention-preserving operator that can
  safely admit tools, AI workers, and MCP servers behind server-owned policy.
- Current small goal: add a deliberate, explicit command surface for invoking
  a connected MCP tool. The executor path is done, but there is still no way
  to reach it outside `AssistantRuntime.execute_connector(...)` and tests.
- Next likely engineering checkpoint: terminal/API entry point for MCP tool
  calls that stays explicit and policy-gated; reasoning text must not trigger
  it directly.

## Handoff Instructions For The Next Agent

1. Read `AGENTS.md` first. It is the canonical repo guide.
2. Read this file next to recover recent decisions and current working state.
3. Read `docs/product/blob-v1-goals.md` for the product target.
4. Read `docs/product/attention-operator.md` for the broad operator direction.
5. Read `docs/dev/autonomous-agent-workflow.md` for the dev-first autonomous
   workflow.
6. Read `docs/checklist.md` for the practical roadmap.
7. Before making changes, run `git status --short` and preserve user or other
   agent edits.
8. After meaningful work, append a row to `Message Log` and update `Current
   Save` if the focus or next checkpoint changed.

## Blob V1 Goal

Blob V1 should be a server-first helper with presence, memory, routines,
approval-aware actions, and thin clients that render the server-owned response
contract.

V1 is not "ChatGPT with a face" and not a generic connector wrapper. V1 is a
small, trustworthy operator that can hold context, explain what it is doing,
ask for approval before sensitive actions, and keep working state outside the
prompt.

## Small Goals

1. Keep the live loop truthful: server-owned face state, caption, speech,
   transcript, mic state, knockout, and guarded sleep behavior.
2. Persist connector connection status so terminal, API, web, and mobile agree
   about what Blob can access.
3. Persist approval request objects and activity events before giving
   connectors more power.
4. Add compact task/routine records so future scheduled work can resume without
   replaying huge chat history.
5. Build Calendar OAuth/token storage only after connector status, approvals,
   and activity are honest.

## Message Log

| Date | Message / Work | Result |
| --- | --- | --- |
| 2026-06-23 | Spawned an explorer subagent to inspect the repo. | Subagent reported repo shape, turn flow, persistence, app status, validation commands, and risks. No code changes. |
| 2026-06-23 | Discussed what agents can do. | Clarified explorers, workers, parallel investigation, implementation slices, and verification. |
| 2026-06-23 | Discussed scheduled agents and token bottlenecks. | Decided scheduled work should rely on server-owned task capsules, run logs, selective retrieval, and distillation rather than giant chat context. |
| 2026-06-23 | Reviewed the next agenda for Blob. | Prioritized live state truthfulness, DB-backed connector status, approvals/activity, task/routine substrate, Calendar, then STT. |
| 2026-06-23 | Clarified Blob's broader purpose. | Framed connectors as senses and hands, while Blob's core is presence, memory, work holding, initiative, background operation, and embodiment. |
| 2026-06-23 | Compared Blob with ChatGPT. | Defined Blob as a server-owned assistant operator with state, permissions, continuity, thin clients, background work, and enforced truthfulness. |
| 2026-06-23 | Added this save/history system and V1 goals. | Created a durable place to track message-level work, small goals, and the main V1 target. |
| 2026-06-23 | Clarified that the save file is for Codex-to-Claude handoff when tokens run out. | Reframed this file as a cross-agent handoff packet rather than a product changelog. |
| 2026-06-23 | Started implementation work on Blob's connector spine. | Added DB-backed connector connection reads to runtime execution, storage helpers for connection records, bootstrap wiring, and tests. Full backend suite passed: 185 tests, 2 skipped. |
| 2026-06-23 | Built a stronger roadmap and advanced connector state. | Added `docs/product/roadmap.md`, terminal connector status/connect/disconnect commands, API connector list/connect/disconnect routes, and tests. Full backend suite passed: 188 tests, 3 skipped. Doctor passed for the local/offline path. |
| 2026-06-23 | Fixed rough terminal fallback behavior after live testing. | Added concrete responses for bare `connect`, natural model questions, `model` alias, and frustrated inputs so the terminal stops repeating generic fallback sludge. Full backend suite passed: 192 tests, 3 skipped. |
| 2026-06-23 | Reduced scripted terminal feel and added terminal knockout. | Removed the default "Alright." prefix, made capability answers name real working surfaces, changed stuck replies away from false offline claims, and added `knock out` / `knock ouy` terminal knockout state. Full backend suite passed: 195 tests, 3 skipped. |
| 2026-06-23 | Shifted Blob personality toward fresh model-shaped conversation. | Updated personality docs/prompt to reject canned wording, removed open-prompt cache reuse so repeated open messages regenerate through the provider, removed "Same shape"/"Same idea" meta-prefixing, and widened greeting fallback rails. Full backend suite passed: 196 tests, 3 skipped. |
| 2026-06-23 | Moved terminal diagnostics and connector controls to slash commands. | `/model`, `/mode`, `/status`, `/connectors`, and connector control commands are slash-only so normal words like "model" or "but you are using a model" stay in conversation. Also removed the misleading "offline discussion provider" fallback wording. Full backend suite passed: 196 tests, 3 skipped. |
| 2026-06-23 | Removed dead-end clarification fallbacks. | Offline and guarded model replies now make a concrete move instead of saying "give me one more detail"; tiny fragments get short character reactions, generic provider sludge is replaced, and personality docs/tests enforce the rule. Full backend suite passed: 196 tests, 3 skipped. |
| 2026-06-23 | Removed AI-talk from fallback personality replies. | Replaced process-language like "input", "instruction", "nudge", "best guess", and spec-writer personality talk with more direct character reactions; added prompt/docs rules against exposing parser language in normal replies. Full backend suite passed: 196 tests, 3 skipped. |
| 2026-06-24 | Set up a fresh Ubuntu machine for Blob development. | Installed user-local Node 22, npm, pnpm 11.7.0, uv, project `.venv`, backend dependencies, mobile dependencies, web dependencies, and initialized local SQLite. Activated-venv `npm run check` passed with 196 backend tests plus mobile and web typechecks. |
| 2026-06-24 | Removed root `assistant_server.egg-info` clutter. | Deleted tracked generated egg-info metadata, ignored future egg-info output, and added `setup.cfg` so editable installs place metadata under hidden `.build/`. Full backend suite passed: 196 tests. |
| 2026-06-24 | Moved Blob toward no-token local reasoning and Calendar work. | Installed user-local Ollama, forced CPU mode due broken CUDA, pulled `qwen3:4b` and `llama3.2:3b`, chose `llama3.2:3b` as today's default, added Ollama think suppression, connector result statuses, activity events, approval requests, a Google Calendar connector scaffold, Calendar service docs, runtime commands, and roadmap checkpoints. |
| 2026-06-24 | Reframed connectors as a dynamic backend runtime. | Added `docs/architecture/dynamic-connectors.md`, updated the checklist and docs map, and marked the Calendar scaffold as a prototype probe rather than the target service-specific architecture. |
| 2026-06-24 | Built and simplified the dynamic connector catalog spine. | Added accepted/rejected/pending status messages, source/verification metadata, action risk metadata, and first-pass docs URL realness checks directly to the global connector catalog (`connector_definitions`/`connector_actions`). Kept `user_connector_connections` as the only per-user connector state. |
| 2026-06-26 | Clarified the broad Blob goal with the user. | Defined Blob as a general attention-preserving operator, not a coding-only product, with development as the first practical proving ground. Added product and dev workflow docs, checklist checkpoints, and updated this handoff save. |
| 2026-06-26 | Started the local operator prototype. | Added SQLite/Supabase task capsule schema, task repository, terminal `/task` commands, `/task packet` generation, docs, and tests for the first current-objective/run-log loop. |
| 2026-06-26 | Continued the operator prototype and desktop direction. | Injected current task context into reasoning prompts, exposed `/v1/task` and `/v1/components` with `task.current`, documented one cross-platform `apps/desktop` Electron/Vite shell, and validated the backend suite. |
| 2026-06-26 | Scaffolded the desktop shell. | Added `apps/desktop` as an npm workspace with React, Vite, Electron, Space Grotesk assets, a read-only Blob/current-task UI, Electron main/preload API bridge, root desktop scripts, and passing desktop typecheck/build. |
| 2026-06-26 | Pivoted desktop to the real app shape. | Changed desktop from a status surface to a transparent always-on-top draggable Rive face overlay, added Rive renderer support, documented curl/PowerShell installer direction, and added a prototype source install script. |
| 2026-06-26 | Started dynamic MCP as a connector source. | Added MCP-specific architecture/service docs, `connect mcp ...` admission parsing, MCP source metadata persistence into the global connector catalog, `/connector catalog`, and tests. Execution is still intentionally disabled. |
| 2026-06-26 | Added stdio MCP discovery. | Added a JSON-RPC stdio discovery client for `initialize` and `tools/list`, quote-aware MCP command parsing, schema/risk persistence for discovered tools, `discover mcp ...`, docs, and tests. Tool execution remains disabled. |
| 2026-06-26 | Added MCP action policy and targeted agent packets. | Added durable connector action `policy_status`/`approval_mode`, executor enforcement for blocked/review-required actions and per-call approvals, `/task packet codex`, `/task packet claude`, docs, migration, and tests. |
| 2026-06-26 | Checked hosted Supabase push readiness. | `python3 -m server.assistant_api.doctor` still reports DB push blocked because `.env.supabase` is missing a real `SUPABASE_DB_PASSWORD` and has no real `DATABASE_URL`; no hosted DB changes were pushed. |
| 2026-06-26 | Pushed hosted Supabase migrations. | Linked the Supabase project with CLI env, dry-ran `npx --yes supabase db push`, then pushed migrations `0001_initial_schema.sql` through `0006_connector_action_policy.sql` successfully. |
| 2026-06-26 | Routed approved MCP tool calls through `ConnectorExecutor`. | Added `call_mcp_stdio_tool`/`McpConnector` to `server/connectors/mcp.py` (stdio `tools/call`, provenance, structured `ServiceResult`); `AssistantRuntime` now registers a live `McpConnector` on greenlit discovery and rehydrates accepted MCP connectors from the catalog at startup, so connection/`policy_status`/per-call-approval/activity-logging all apply unchanged. Added fake-stdio-server tests in `tests/test_connector_policy.py` and `tests/test_runtime.py`. Full backend suite passed: 230 tests, 0 skipped. There is still no terminal/API command to trigger this outside tests. |
| 2026-06-26 | Independently verified the hosted Supabase push the user asked about. | Confirmed `.env.supabase` now has real linked-project credentials (Codex's concurrent session had completed the push), then verified rather than trusted: `assistant-doctor` reports push-ready, `supabase migration list` shows local/remote matching through 0006, and `supabase db push --dry-run` reports "Remote database is up to date." Confirmed `.env.supabase` stays gitignored/untracked. |
| 2026-06-26 | User confirmed the "fun bot, one conversation, lots of juggling" framing and asked whether docs need updating, plus whether to document the live DB schema for human eyes. | Tightened `AGENTS.md`'s Product Thesis to lead with the experience and point to `docs/product/companion-thesis.md`/`docs/personality/blob.md` before the architecture. Rewrote `docs/architecture/minimal-db.md` Tables section to be complete/accurate against all 6 migrations plus `seed.sql` (it had drifted since migration 0004), and added RLS and seed-data notes. A direct psycopg introspection of the hosted DB was attempted to cross-check for drift beyond the migration files, but Claude Code's permission classifier blocked it as a production-DB credentialed read the user had not explicitly approved (only suggested tentatively) — the doc is sourced from migration files plus the existing CLI-verified sync (`migration list`, `db push --dry-run`), not a live introspection. |

## Update Rules

- Add a new row for each meaningful user message or work session that affects
  future context.
- If the current small goal changes, update `Current Save`.
- If V1 changes, update this file and `docs/product/blob-v1-goals.md`.
- Keep entries short enough that future agents can read this file cheaply when
  token budget is tight.
