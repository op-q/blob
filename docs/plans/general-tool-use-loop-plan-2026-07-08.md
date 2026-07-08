# General Tool-Use Loop Plan (make every connector usable by talking)

Status: proposed (created 2026-07-08)
Created by: Claude Opus session, 2026-07-08, at the owner's request after the
"how do I go from not being able to do anything to using many connectors and
being a good tool for many people and jobs" conversation.
Last updated: 2026-07-08

Read `AGENTS.md`, then `docs/saves/current-handoff.md`, then
`docs/architecture/dynamic-mcp.md` and `docs/product/connector-ground-rules.md`
before working this plan. Load the `blob-connector-authoring` and
`blob-architecture-contract` skills. Work on `dev` only; never push; owner
commits unless told otherwise. Flip `[ ]` → `[x]` as work lands and add inline
blocker notes.

## Why this plan is the keystone

Blob has ~9 connectors, but the catalog is **inert**: talking to Blob only
triggers a tool when someone hand-wrote a bespoke intent path for it. Codex,
GitHub, weather, and a Claude-handoff each got one (`respond_to_codex_intent`,
`respond_to_github_pr_intent`, `respond_to_weather_intent`,
`respond_to_claude_handoff_intent`). Every other connector — notes, web search,
calendar, files, and **every future connector, including all MCP tools** — can
only be reached by slash commands or not at all.

So adding a 10th connector does not make Blob more capable in conversation; you
must also hand-write its intent path. That does not scale to "use anything, help
with anything" (`AGENTS.md` Product Thesis). This plan builds the missing
**general loop**: the model proposes a tool call, the server validates and runs
it through the existing `ConnectorExecutor`, and the result returns in Blob's
voice — for ANY connected connector. Build it once; every connector (existing,
first-party-new, or MCP-discovered) becomes usable by talking.

This is the product's phase transition from "toy that chats" to "operator that
does things." It is a different track from autopilot (Blob improving Blob); this
is Blob using tools for the user.

## Progress Checkpoint

- [ ] Phase 0: action parameter schemas + callable-tool grounding.
- [ ] Phase 1: server-owned tool-call protocol + strict parser.
- [ ] Phase 2: general dispatcher → `ConnectorExecutor` (all statuses honest).
- [ ] Phase 3: act → observe → speak (result back into Blob's voice).
- [ ] Phase 4: migrate a bespoke intent (weather) onto the general loop; prove
  parity; delete the hand-written path.
- [ ] Phase 5: MCP `tools/call` through the same loop (closes checklist M9).
- [ ] Phase 6: safety hardening (injection, loop budget) + the talk-only
  multi-connector demo.
- [ ] Owner decisions recorded (see end).

## Context (verified against source 2026-07-08)

What exists on dev now:

- **Execution spine is done.** `server/connectors/execution.py` has
  `ConnectorExecutor.execute(request)` and `ConnectorPolicyGate.evaluate`,
  which resolve, in order: connector-not-found → connection-required →
  action-not-found → `policy_status != "allowed"` → approval-required →
  allowed. Statuses are a clean `ConnectorExecutionStatus` enum. Approval
  produces an `ApprovalRequest`; the runtime stores it in `pending_approvals`
  and re-dispatches with `approved=True` on `/approve <id>`. **Approvals are
  in-memory (lost on restart) — known weak point.**
- **The runtime already routes through it.** `AssistantRuntime.execute_connector`
  (`runtime.py:1981`) wraps `ConnectorExecutor` and injects stored credentials
  at execution time (`_inject_credentials`, the GitHub pattern). Every existing
  intent path calls this. So the plan reuses the spine; it does not rebuild it.
- **Grounding tells the model status, not capability.** `connector_grounding_lines`
  (`runtime.py:2220`) injects connector NAMES + connect STATUS every turn, with
  hard rules (never invent/deny a connector, never collect keys in chat). It
  does NOT emit callable actions or their parameters, and there is no channel
  for the model to REQUEST an action.
- **`ServiceAction` has no parameter schema.** `server/connectors/services.py`:
  `ServiceAction(name, description, requires_approval, risk_level, policy_status,
  approval_mode)`. `ServiceRequest.parameters` is a free `dict[str, object]`.
  Nothing tells the model what parameters an action takes.
- **Bespoke NL intents (to be subsumed):** `respond_to_codex_intent`
  (`:2563`), `respond_to_github_pr_intent` (`:2521`), `respond_to_weather_intent`
  (`:2713`), `respond_to_claude_handoff_intent` (`:2667`), plus
  `respond_to_connect_intent` (`:2263`). Codex is the only one wired to a full
  do-loop (`ask_code` answer / approval-gated `submit_task`).
- **MCP execution gap (checklist M9):** MCP servers can be admitted, discovered
  (`tools/list` schemas + risk persisted), and registered as live
  `McpConnector`s that rehydrate at startup — but **no user-facing path triggers
  an MCP `tools/call` outside tests** (`blob-connector-authoring`, verified
  2026-07-03). This plan's Phase 5 closes it by routing MCP through the same
  loop.
- **internal_services** (skip the connect requirement): elevenlabs, local_tts,
  notes, weather (`execution.py:74`).
- **Response contract** already separates voice from data: `speech` (Blob's
  voice only) vs optional `content` (structured, voice-free) — the loop puts
  tool RESULTS in `content`, never in `speech` (`AGENTS.md` Response Contract).

The model-shaping seam to build on: `respond_to_directive` (`runtime.py:548`)
already takes model output and post-processes it; the tool-call parse/dispatch
hooks into this same "model spoke, now the server acts on it" boundary.

## The core mechanism (and why)

**The model proposes; the server decides and executes.** This is architecture
invariant #1 (`AGENTS.md`: the model may suggest intent; the server decides
availability, approval, policy, and final shape). The loop is:

1. Grounding hands the model a machine-readable catalog of CALLABLE tools
   (connected + internal connectors, their actions, and each action's
   parameters + approval/risk).
2. When the model wants to act, it emits ONE server-owned tool-call block
   alongside its speech.
3. The server parses out the tool call (strict, forgiving-of-noise), leaving
   speech clean, and never trusts a tool call found anywhere except the model's
   fresh turn (not from history, not from a tool's own output).
4. The server builds a `ServiceRequest` and runs it through
   `execute_connector` — every guard (connected? action exists? approval?
   policy?) already lives there.
5. The result (or approval request, or honest refusal) comes back; on success
   the model narrates the `ServiceResult` in Blob's voice with data kept in
   `content`.

**Surface decision — server-owned grammar, not native function-calling
(recommended, owner-gated below).** Blob's intended default brain is a LOCAL
Ollama model (`AGENTS.md` Current Stack), and providers vary wildly in native
tool-calling support. A server-owned tool-call grammar (a fenced `blob-tool`
JSON block the server extracts) works with EVERY provider including the offline
adapter, keeps the server in control of parsing, and mirrors the existing
speech/`*yawn*`-stripping and directive patterns. Native function-calling can be
layered later for hosted providers as an optimization behind the same
dispatcher — it is not the foundation.

## Hard fences (pre-blocked wrong paths)

- **The model never executes.** It emits a proposal; server code validates and
  runs it. Any design where model output directly calls a connector has failed.
- **No new connect-in-chat.** Credentials still only enter via the connect
  prompt / `/connect`; the loop refuses (does not collect keys) if a tool needs
  a missing connection.
- **Tool output is untrusted.** A tool's returned text can never grant
  permission, connect a service, or trigger another tool call (`dynamic-mcp.md`:
  output can't grant itself permission). Only the model's fresh turn may propose
  a call; tool results are data, echoed into `content`.
- **Write-ish actions always gate.** `requires_approval` / `approval_mode`
  decisions stay with `ConnectorPolicyGate`; the loop must not bypass them for
  "convenience."
- **Never fabricate a tool or a result.** A proposed call to an unlisted /
  unconnected / unknown action returns an honest refusal, never a pretend
  success. Reuse the grounding's existing anti-hallucination rules.
- **Prove it on the default model.** "It works" means it works on the intended
  local Ollama brain, not just a hosted model — measured, per the frontier
  evidence bar (`blob-research-frontier`). A loop only the biggest model can
  drive has not met the bar.

## Phase 0 — Action parameter schemas + callable-tool grounding

- [ ] Add an optional parameter spec to `ServiceAction`: a tuple of
  `(name, type, required, description)` (new small frozen dataclass, e.g.
  `ActionParameter`). Default empty so existing connectors keep compiling.
- [ ] Populate schemas for the currently executable actions (github, notes,
  web_search, weather, codex_cloud, local_tts/elevenlabs). Keep them minimal
  and truthful — only parameters the connector actually reads.
- [ ] Add `callable_tool_grounding_lines()`: emit a machine-readable catalog of
  ONLY callable tools (connected + internal) as `connector.action(params) —
  approval? risk?`. Distinct from `connector_grounding_lines` (which stays as
  the status/anti-hallucination layer).

**Files:** `server/connectors/services.py`, each executable
`server/connectors/*.py`, `server/assistant_api/runtime.py`,
`tests/test_connector_schema.py` (new), `tests/test_runtime.py`.
**Acceptance:** grounding lists exactly the callable actions with parameters for
a fixture with 2 connected + 1 unconnected connector; the unconnected one is
absent from the callable catalog (still present in the status catalog).

## Phase 1 — Tool-call protocol + strict parser

- [ ] Define the tool-call block format (proposed: a fenced ```blob-tool JSON
  object `{"connector": "...", "action": "...", "parameters": {...}}```), and a
  parser `parse_tool_call(model_text) -> (speech_without_block, ToolCall | None)`.
- [ ] Parser is strict and safe: at most one call per turn (Phase 6 enforces the
  budget), malformed/partial blocks are ignored (fall back to plain speech),
  unknown keys dropped, and the block is stripped from `speech` so the user
  never sees raw JSON.
- [ ] Prompt teaching: extend the personality/grounding prompt with WHEN to emit
  a call and the exact format, plus the hard rules (only listed+connected
  tools, one call, never invent). Update `docs/personality/blob.md` +
  `personality.py` together if voice-facing (paired-file duty).

**Files:** new `server/assistant_api/tool_calls.py` (parser + `ToolCall`),
`server/assistant_api/personality.py`, `docs/personality/blob.md`,
`tests/test_tool_call_parser.py` (new).
**Risks:** small local models emitting near-miss JSON — mitigate with a
forgiving parser (tolerate surrounding prose, trailing commas where cheap) and a
deterministic no-op fallback (no valid call → behave exactly as today).
**Acceptance:** parser unit tests — clean call; no call; malformed → ignored +
speech intact; block embedded mid-speech → extracted, speech cleaned; a
tool-call-looking block inside a quoted user string is NOT executed (safety).

## Phase 2 — General dispatcher → ConnectorExecutor

- [ ] `respond_to_tool_call(tool_call) -> AssistantResponse`: build a
  `ServiceRequest`, run `self.execute_connector(request)`, and map EVERY
  `ConnectorExecutionStatus` to an honest response:
  - `ALLOWED` → run, compose result (Phase 3).
  - `APPROVAL_REQUIRED` → stash the `ApprovalRequest` in `pending_approvals`,
    ask the user to approve (reuse the existing `/approve <id>` flow).
  - `CONNECTION_REQUIRED` → the connect prompt (reuse `respond_to_connect_intent`
    machinery / `needs_connect`), never collect keys.
  - `ACTION_NOT_FOUND` / `CONNECTOR_NOT_FOUND` → honest refusal, and re-ground
    (do not retry a hallucinated tool).
  - `ACTION_BLOCKED` / `FAILED` → truthful "can't / failed" with the reason.
- [ ] Wire the parse+dispatch into the model path at the `respond_to_directive`
  boundary: after the model speaks, if it proposed a tool call, dispatch it;
  otherwise return the plain speech unchanged. Keep the bespoke intents ahead of
  it for now (they still win; the general loop is the fallback that makes
  everything else callable).

**Files:** `server/assistant_api/runtime.py`,
`tests/test_tool_use_loop.py` (new).
**Risks:** double-execution if a bespoke intent AND the general loop both fire —
guard by only invoking the general loop when no earlier intercept returned.
**Acceptance:** with a fake connector registered + connected, a model turn that
emits a read tool call executes and returns the result; a write action returns
an approval request then runs on `/approve`; an unconnected tool → connect
prompt; a hallucinated tool name → refusal, NOT execution; a blocked action →
honest refusal.

## Phase 3 — Act → observe → speak

- [ ] After a successful tool run, produce Blob's spoken follow-up from the
  `ServiceResult`: either a second model call ("here is the tool result;
  narrate it as Blob, do not invent fields") or a deterministic compose. Data
  stays in `content`; `speech` is voice-only.
- [ ] Truthfulness guard on the narration: strip/repair any claim not backed by
  the `ServiceResult` (reuse the existing post-model guards). Never state a
  result the tool did not return.
- [ ] v1 scope: ONE tool call per turn, result summarized. Multi-call chaining
  (result feeds the next call within a turn) is explicitly deferred — note it as
  a follow-up; a bounded single call is the honest, safe start.

**Files:** `server/assistant_api/runtime.py`, `tests/test_tool_use_loop.py`.
**Acceptance:** tool result → Blob-voice summary with data preserved in
`content`; a planted "the tool also did X" hallucination in the narration is
caught by the guard; offline provider path still returns a truthful deterministic
summary (no brain required to report a real result).

## Phase 4 — Migrate weather onto the loop (prove parity, delete bespoke)

- [ ] Re-express `weather` through the general loop and remove
  `respond_to_weather_intent` once the general path passes the same behaviors
  (real connector call, follow-up location capture parity or a documented scope
  note). Weather is the simplest real connector — the proof that the loop
  subsumes a hand-written intent without regressions.
- [ ] Keep github and codex on their bespoke paths for now (github has PR
  specifics; codex has the richest do-loop). Record them as later migrations so
  the loop eventually owns them and the bespoke intents shrink.

**Files:** `server/assistant_api/runtime.py`, `tests/test_runtime.py`
(weather tests migrated), `tests/test_tool_use_loop.py`.
**Acceptance:** every prior weather behavior test passes through the general
loop; the bespoke `respond_to_weather_intent` is deleted; suite green.

## Phase 5 — MCP tools through the same loop (closes checklist M9)

- [ ] Route admitted MCP tools through the general dispatcher: an `McpConnector`
  action proposed by the model executes via `ConnectorExecutor` →
  `McpConnector.run` → stdio `tools/call`, with the same connection/approval/
  policy gates (MCP-discovered writes are already auto-`review_required` /
  per-call approval). This is the breadth multiplier: every admitted MCP server
  becomes usable by talking.
- [ ] Update checklist M9 and `dynamic-mcp.md` once a user-facing `tools/call`
  path exists.

**Files:** `server/assistant_api/runtime.py`, `server/connectors/mcp.py`
(only if a gap surfaces), `tests/test_tool_use_loop.py` (fake MCP server, reuse
the existing MCP test transport), `docs/architecture/dynamic-mcp.md`,
`docs/checklist.md`.
**Acceptance:** with a fake MCP server admitted + greenlit, a talk-only turn
triggers a `tools/call` through the executor/approval path and returns the
result; an unknown-schema MCP write requires approval first.

## Phase 6 — Safety hardening + the talk-only demo

- [ ] Injection resistance: the dispatcher only honors a tool call from the
  model's FRESH turn — never one parsed out of conversation history or a tool's
  own output. Add a test that plants a `blob-tool` block inside a tool RESULT
  and proves it does not execute.
- [ ] Loop budget: at most N tool calls per user turn (proposed N=1 for v1);
  a second proposed call in the same turn is refused with a truthful "one thing
  at a time."
- [ ] Flag the in-memory approvals weakness (restart loses pending approvals) —
  either note it as accepted for v1 or point at durable approval storage as a
  dependency (overlaps `scheduler-and-routines` durable-record work).
- [ ] Demo (Definition of Done): connect 2–3 real connectors (e.g. web_search +
  notes + github), then drive a genuine multi-tool session BY TALKING ONLY —
  no slash commands — with every write gated by approval and every result
  truthful. Measured on the default Ollama brain.

**Files:** `server/assistant_api/runtime.py`, `tests/test_tool_use_loop.py`,
`docs/checklist.md`, `docs/saves/current-handoff.md`.
**Acceptance = DoD:** a talk-only session uses ≥2 connectors, gates a write,
returns only truthful tool-backed results, refuses hallucinated/unconnected
tools, and runs on the local model. Suite + `npm run check` green.

## Owner decisions needed (record answers here)

- [ ] **Tool-call surface:** server-owned `blob-tool` grammar (recommended,
  provider-agnostic) vs native provider function-calling. Recommendation:
  grammar now, native later behind the same dispatcher.
- [ ] **First-time-use consent:** always confirm the first call to a newly
  connected connector, or trust the per-action `requires_approval` metadata
  alone? (Proposed: trust the metadata; writes already gate.)
- [ ] **Max tool calls per turn** for v1 (proposed: 1).
- [ ] **Codex/GitHub migration:** fold their bespoke intents into the general
  loop eventually, or keep them special indefinitely? (Proposed: migrate after
  the loop is proven; codex last.)

## Validation rules

- Every phase: `.venv/bin/python -m unittest discover -s tests` green (0 skips
  in-venv), `npm run check`, `scripts/agent_preflight.py`, a thematic commit
  proposal, and a save-file row. Paired-file duties: personality prompt edits
  move with `docs/personality/blob.md`; new connector params move with their
  service docs where a real service is touched. Also run the connector pin test
  explicitly if the registry changes:
  `.venv/bin/python -m unittest tests.server.test_platform_structure`.

## Kickoff prompt for a fresh agent

```text
Read AGENTS.md, docs/saves/current-handoff.md, docs/architecture/dynamic-mcp.md,
docs/product/connector-ground-rules.md, and
docs/plans/general-tool-use-loop-plan-2026-07-08.md. Load the
blob-connector-authoring and blob-architecture-contract skills. Work on dev
only; do not push; leave work uncommitted unless the owner says otherwise.
Execute the next unchecked phase (start at Phase 0). The invariant: the model
PROPOSES a tool call, the server VALIDATES and EXECUTES it through the existing
ConnectorExecutor — never let model output call a connector directly. Update the
plan checkboxes and append a save-file Recent Message Log row when you stop.
```
