---
name: blob-architecture-contract
description: >
  Load when changing server behavior in the Blob repo: adding a field to the
  response contract, adding/reordering an intercept in runtime.py, adding a
  route to http.py, touching storage (SQLite/Supabase), changing FaceState or
  the Rive contract, adding a package, or wondering why something is in-memory
  or where new code belongs. Triggers: "response contract", "AssistantResponse",
  "routing order", "runtime.py", "why is X lost on restart", "where does this
  code go", "add a table/column", "face_state".
---

# Blob Architecture Contract

The load-bearing design decisions, the invariants that must hold, and the known
weak points — stated plainly. Anchors verified 2026-07-20 on branch
`feat/local-worker-system`;
`runtime.py` churns fastest in the repo, so re-verify line numbers (see
Provenance) before relying on them.

## When NOT to use this skill

- Deciding whether a change is *allowed* → `blob-change-control`
- Step-by-step connector authoring → `blob-connector-authoring`
- Env var meanings → `blob-config-catalog`
- A live bug, not a design question → `blob-debugging-playbook`

## Invariants (each with its WHY)

1. **The server is the assistant operator; the model is a replaceable adapter.**
   The model must never own identity, memory, permissions, tools, billing,
   connectors, approvals, or execution. WHY: the product is trust + continuity,
   not model access; a model swap must not change what Blob is allowed to do.
   (`AGENTS.md` Product Thesis; `docs/architecture/server-first.md`.)
2. **Blob is the only normal writer to Blob-owned state.** Users talk, sign in,
   provide keys, and approve — no CRUD screens for projects/tasks/memory/
   routines/notes/connector scope. WHY: "infinite pile, tiny interface" — scale
   stays behind the conversation. (`AGENTS.md`; `docs/product/companion-thesis.md`.)
3. **Clients stay thin.** Terminal, mobile, web, desktop send input and render
   the server-owned response contract. No client grows its own assistant brain.
4. **Connector execution routes through `ConnectorExecutor` only.** Never call a
   connector action from conversation code (`AGENTS.md` Coding Rules). WHY:
   policy/approval/activity all live in one gate; bypassing it silently expands
   authority.
5. **Modular monolith.** No microservice split without a measured reason;
   Rust/native only for proven audio/sandbox/perf needs (`AGENTS.md`).
6. **Truthfulness is server-enforced, not model-promised.** Grounding lines +
   post-model guards exist because models lied (see `blob-debugging-playbook`
   incidents 4–5).
7. **Deployment posture is explicit and independent.** `local` is keyless
   SQLite on one computer; `hosted` is Supabase/Postgres identity and
   entitlement; `self_hosted` is owner-token SQLite. Brains and workers do not
   select deployment posture. Independent deployments do not synchronize
   Blob-owned state or files. (`docs/architecture/deployment-profiles.md`.)

## Response contract — `AssistantResponse`

Dataclass at `server/assistant_api/session.py:42` (FaceState enum at `:18`,
15 states numbered 0–14). Fields: `face_state`, `caption`, `speech` (always
Blob's voice — personality only), `content` (voice-free structured data —
lists/tables/results; NEVER put data in `speech`), `user_id`, `session_id`,
`needs_connect`, `current_project`, `response_source`, and optional Rive
visuals `energy`, `prop`, `face_variant`, `face_intensity`.

**Trap:** `speech_audio` and `work_run` are NOT dataclass fields. They are
injected only at the HTTP layer: `assistant_response_to_dict` (`http.py:400`),
`attach_speech_audio` (`http.py:496`), `work_run` added by `/v1/message`
(`http.py:~196`). The WebSocket payload (`live.py:~507`) omits `content` and
`speech_audio` entirely; the terminal renderer is a third serialization.
Adding a contract field means updating **all three** serializers plus the
mobile parser, or clients silently drop it.

## Routing pipeline order (early-return semantics)

`AssistantRuntime.respond`, `runtime.py:164`. Each stage returns an
`AssistantResponse` and stops the pipeline, or passes through. New intercepts
must be placed deliberately in this order — placing a broad matcher early
hijacks everything below it (this happened; see the codex-capture ordering
note in the save file row 2026-06-29).

| # | Stage | Anchor |
|---|---|---|
| 1 | `respond_to_component_command` — all slash/command dispatch | `runtime.py:645` region |
| 2 | `respond_to_name_flow` (awaiting-name capture beats all) | `:362` |
| 3 | `respond_to_weather_intent` | `:2005` |
| 4 | intent analysis + `respond_to_conversation_reflex` (truthfulness guards, cheap presence, state machines — `reflexes.py:316`) | |
| 5 | `capture_codex_prompt` (consumes msg when awaiting) | `:1863` |
| 6 | `capture_github_pr_repo` | `:1881` |
| 7 | connector-status question → deterministic answer | |
| 8 | `respond_to_connect_intent` (truthful connect steps) | `:1718` |
| 9 | `respond_to_codex_intent` | `:1964` |
| 10 | `respond_to_github_pr_intent` | `:1922` |
| 11 | Model call — system prompt assembled in order: `PERSONALITY_PROMPT` → intent context → memory → identity → `time_context_lines()` (`:2306`) → task context → `connector_grounding_lines()` (`:1692`) → `RESPONSE_STYLE_PROMPT` → `WORK_MODEL_PROMPT` | |
| 12 | Post-model guards: `compact_conversation_speech` → `guard_unsupported_tool_claim` (`:4067`) → `guard_generic_dead_end_speech` (`:4145`) → `guard_product_boundary_speech` (`:4116`) | |
| 13 | `finalize_response` — repeat-dedup, stamps `response_source`, history, memory capture | `:520` |

`response_source` values tell you which path answered: `server-reflex`,
`directed-model:*`, or model — the primary triage signal (`blob-debugging-playbook`).

## Connector policy gate

`ConnectorPolicyGate.evaluate` (`server/connectors/execution.py:76`), decision
order: connector not found → connection required (skipped for
`internal_services = {"elevenlabs", "notes", "weather"}`, `:74`) → action not
found → `policy_status != "allowed"` blocked → approval required
(`action_needs_approval` `:211`: `requires_approval` OR `approval_mode ==
"per_call"`) → allowed. Approvals become `ApprovalRequest` objects (`:40`) held
in `AssistantRuntime.pending_approvals` (`runtime.py:120`), confirmed via
`/approve <id>` (`respond_to_approval_command`, `:1549`).
`codex_cloud` additionally requires a stored credential to count as connected
(`_CONNECTORS_REQUIRING_STORED_CREDENTIALS`, `runtime.py:3763`).

## Storage

- **SQLite is primary.** Schema: `server/storage/database.py` (`SCHEMA_STATEMENTS`);
  in-place upgrades are additive `ensure_column` ALTERs. File:
  `data/assistant.sqlite3` (env `ASSISTANT_DB_PATH`; `/data` volume on Fly).
- **Postgres/Supabase is a partial mirror** — only profiles, assistant
  sessions, and memory (`server/storage/postgres.py`). Tasks/projects/
  connectors are SQLite-only today.
- **`supabase/migrations/0001–0010`** are the hosted schema, applied via
  `supabase db push` (never by the app). Duty: keep SQLite and migrations
  conceptually aligned until SQLite is removed (`AGENTS.md` Coding Rules).
- **Known-wrong doc:** `docs/architecture/minimal-db.md` is stale — it omits
  migrations 0007–0010 and falsely claims no write RLS policies exist
  (0007/0008 add many). Do not trust it; see `blob-docs-and-writing`.

## FaceState / Rive contract

15 `FaceState` values map to Rive numbers 0–14; the drift test is
`tests/test_assistant.py::test_face_state_numbers_match_rive_contract_order`
(`:15`) — reordering the enum breaks it by design. Rive inputs: `face_state`,
`is_speaking`, `voice_level`, `energy`, `prop`, `mood_intensity`, `blink`,
`quirk`. Visual source of truth: `docs/product/blob-face-language.md`
(full-body slime, artboard `Blob`, state machine `BlobFace`). No `.riv` asset
is committed anywhere — faces render blank by design until a URL is configured.

## Known weak points (open, stated plainly — do not "discover" these again)

| Weak point | Status |
|---|---|
| Approvals + activity events are in-memory only (activity capped at 50); lost on restart | open — checklist M5 |
| `BackgroundWorkManager` = daemon threads under ONE global lock (serialized, not parallel); runs lost on restart | open — checklist M10 "durable queued tasks" |
| Live-session presence in-process → multi-worker deploy unsafe | open — checklist M3/M11 |
| Never-touch list enforced by prompts only | open — M12; `blob-autopilot-campaign` |
| MCP execution wired but has no user-facing command (tests only) | open — M9 |
| `reflexes.py` carries ~20 dead helpers from the model-first flip | open cleanup — save row 2026-06-29 |
| `runtime.py` is a 4300+-line god-module, highest churn in repo | accepted for now |
| Local CLI worker subprocesses rely on provider CLI permission modes plus path admission, Git/diff inspection, and fail-closed checks; this is not hardened OS/container isolation | open hardening; execute remains blocked until named bounded workflows exist |
| `billing/`, `realtime/`, `workflows/` are empty stubs | placeholders |

## Provenance and maintenance

- Re-anchor runtime functions: `grep -n "def respond\b\|def connector_grounding_lines\|def time_context_lines\|def finalize_response" server/assistant_api/runtime.py`
- Contract fields: `grep -n "class AssistantResponse" -A 25 server/assistant_api/session.py`
- Policy gate: `grep -n "internal_services\|def evaluate" server/connectors/execution.py`
- Drift test alive: `grep -n "rive_contract_order" tests/test_assistant.py`
- Weak points still open: check the matching boxes in `docs/checklist.md`

Run everything from the repo root.
