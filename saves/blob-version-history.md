# Blob Agent Handoff Save

This is Blob's lightweight cross-agent save file. Its main job is to let the
user switch from Codex to Claude, or from one agent session to another, when
tokens run out.

Use this file after meaningful work sessions. Keep entries compact, factual,
and useful for the next agent. Do not turn it into a full changelog; the purpose
is continuity, not release history.

## Current Save

- Date: 2026-06-23
- Why this file exists: preserve enough working context that Claude or a fresh
  Codex session can continue smoothly when the active agent runs out of tokens.
- Current focus: turn Blob from a prototype with connectors into a helper with
  durable goals, operating state, a distinct personality, and a tracked path
  toward V1.
- Current small goal: make terminal conversation feel less scripted while
  keeping server-owned truthfulness and slash-only diagnostics.
- Next likely engineering checkpoint: activity events for connector reads and
  writes, then approval request objects.

## Handoff Instructions For The Next Agent

1. Read `AGENTS.md` first. It is the canonical repo guide.
2. Read this file next to recover recent decisions and current working state.
3. Read `docs/product/blob-v1-goals.md` for the product target.
4. Read `docs/checklist.md` for the practical roadmap.
5. Before making changes, run `git status --short` and preserve user or other
   agent edits.
6. After meaningful work, append a row to `Message Log` and update `Current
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
3. Add approval request objects and activity events before giving connectors
   more power.
4. Add compact task/routine records so future scheduled work can resume without
   replaying huge chat history.
5. Build Calendar only after connector status, approvals, and activity are
   honest.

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

## Update Rules

- Add a new row for each meaningful user message or work session that affects
  future context.
- If the current small goal changes, update `Current Save`.
- If V1 changes, update this file and `docs/product/blob-v1-goals.md`.
- Keep entries short enough that future agents can read this file cheaply when
  token budget is tight.
