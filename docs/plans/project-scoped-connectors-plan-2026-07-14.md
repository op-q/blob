# Project-Scoped Connector Keys & MCP Isolation — Plan (2026-07-14)

Status: ACTIVE — work order F, pinned by Claude Fable 2026-07-14 (owner-requested).
Owner: L-Lifbom. Author: Claude Fable.

Owner intent (2026-07-14): the flow is "either add stuff to global, or create a
project and add the keys/MCP to only that project so it does not use those keys
in other projects." Global connections work everywhere; project-scoped
connections are invisible outside their project. Blob must know and say which
mode it is in. Mobile keeps showing working components (already mostly true —
blocks render and work runs are polled; no new mobile work in this plan).

Read `AGENTS.md`, `docs/saves/current-handoff.md`, and this file before
working. Work on `dev` only; never push; owner commits unless told otherwise.
Update `[ ]` → `[x]` here as work lands, with blocker notes inline.

## Context (verified against source, 2026-07-14)

- `user_connector_connections` (`server/storage/database.py:68`): per-user
  credential rows, `UNIQUE (user_id, connector_name)`, encrypted credentials.
  No project dimension.
- `project_connectors` (`database.py:326`): a label table (project_id,
  connector_name, status, config_json). Used for project briefing scope and
  the project card. Holds no credentials and gates nothing.
- `ConnectorExecutor.execute` (`server/connectors/execution.py:150`): the gate
  is policy + the account-level `connected_services` set. No project input
  anywhere in execution.
- Runtime builds that set from `current_connected_services()`
  (`runtime.py:3214`) and passes it at executor construction.
- MCP admission (`/v1/connectors/mcp/admit` → `runtime.admit_mcp_candidate`)
  is account-level; execution stays behind the normal policy gate.
- Scheduled items and queued tasks already carry a captured `project_id`
  (migrations 0019/0020), and scheduled briefings already build the CAPTURED
  project at fire time, not the live current project — the scope rule below
  reuses that precedent.
- Bugs reproduced empirically 2026-07-14 (in-process TestClient probe,
  recorded in the save file): (1) "leave project" is eaten by the
  name-capture reflex ("Filed under people I know") and "go back to global"
  falls to the brain — there is NO conversational path back to global;
  (2) the add-connector help speech advertises `project <name> add connector
  <connector>` but the parser (`runtime.py:6588`-ish `show_prefixes` branch)
  only supports `project add connector <x>` on the current project;
  (3) `connected_connector_speech` (`runtime.py:3560`) promises
  "project-specific config and permissions if you want it isolated" — unbuilt
  today, a truthfulness violation.

## Hard pins (Fable, 2026-07-14)

1. **Effective-scope rule.** Usable connectors for a turn = global
   connections ∪ connections scoped to the ACTIVE project context. Active
   context = the current project for live turns; the CAPTURED `project_id`
   for scheduled fires and queued-task dispatch (never the live current
   project — same rule 0020 established for briefings). Global mode = global
   connections only. A project-scoped key is invisible in global mode and in
   every other project, and the refusal names the scope truthfully
   ("github is connected to project dev only").
2. **One source of truth for credentials.** The scope lives as a nullable
   `project_id` on `user_connector_connections` (NULL = global).
   `project_connectors` REMAINS the keyless "this project uses this source"
   label that briefings consume; a project-scoped connection writes the label
   too, but credentials and the execution gate read ONLY the scoped
   connection rows. Do not leave two competing gates.
3. **Same connector, both scopes allowed.** A connector may have one global
   row and one row per project (unique per (user_id, connector_name, scope)).
   Inside a project, the project row's credentials win over global. SQLite
   `UNIQUE` treats NULLs as distinct — enforce uniqueness via a unique index
   on `(user_id, connector_name, COALESCE(project_id, ''))` (and mirror the
   same idea in Postgres).
4. **No hardcoded scope default.** When a project is current and the user
   says "connect X", Blob asks one question — this project only, or global?
   Explicit phrases ("connect github for this project" / "globally") skip
   the question. Never silently pick (repo rule: no invented defaults).
5. **Truthful grounding every turn.** Connector grounding lines gain scope
   tags ("connected (global)", "connected (project dev)") so the model can
   neither deny a scoped connector inside its project nor claim it outside.
6. **All execution stays behind `ConnectorExecutor`.** The runtime computes
   the effective set with ONE shared helper used by live turns, scheduled
   fires, queued-task dispatch, briefing source selection, and Codex intent.
   No per-path re-derivation.
7. **Migrations move forward only.** New `supabase/migrations/
   0021_project_scoped_connections.sql`; never rewrite 0016–0020. RLS keeps
   the tightened read-only-user pattern from 0020.

## Phase 0 — Bug slice (land first, own commit-sized change)

- [ ] Exit to global: deterministic phrases ("leave project", "exit project",
  "leave the project", "close project", "go global", "back to global") clear
  the persisted current project and answer truthfully ("Back to global — no
  current project."). Must be intercepted BEFORE the name-capture reflex;
  regression: "leave project" never becomes a remembered name, and the reply
  to "which project are we in?" flips correctly afterwards.
- [ ] Add-connector parse: support the advertised `project <name> add
  connector <connector>` in addition to the current-project
  `project add connector <x>`. Help speech and parser must agree; test both
  shapes plus the failure wording for an unknown project.
- [ ] Honest connect speech: remove the "project-specific config and
  permissions" promise from `connected_connector_speech`. If this lands in
  the same round as Phases 1–3, reword to describe the real scope question
  instead; wording must never outrun the code that exists when it merges.
- [ ] Routing regressions: the schedule/queue/cancel overreach probe phrases
  from earlier reviews still route unchanged.

**Files:** `server/assistant_api/runtime.py`, `tests/test_projects*.py` /
routing tests.

## Phase 1 — Storage: the scope column (migration 0021 — owner grant named)

- [ ] SQLite `user_connector_connections`: add nullable `project_id`
  (FK projects, ON DELETE CASCADE); replace the `UNIQUE (user_id,
  connector_name)` constraint per pin 3. Existing rows stay NULL = global
  (no behavior change on upgrade).
- [ ] Supabase `0021_project_scoped_connections.sql` mirrors it (forward
  amendment; 0019/0020 untouched; RLS per pin 7).
- [ ] Repository API: connect/disconnect/status/list gain an optional
  project scope; add clearly named helpers for "global set", "project set",
  and "effective set for context" — keep existing callers compiling and
  behaving global-only until Phase 2 switches them deliberately.

**Files:** `server/storage/database.py`, `server/storage/repositories.py`,
`supabase/migrations/0021_project_scoped_connections.sql`,
`tests/test_storage.py`.

## Phase 2 — The execution gate (the actual isolation)

- [ ] One shared effective-scope helper in the runtime (pin 6); executor
  receives the effective set for the turn/fire context.
- [ ] Project-scoped key refused outside its project with a truthful,
  scope-naming reason; global key works inside projects; inside a project
  the project row's credentials win (pin 3).
- [ ] Scheduled fires and queued-task dispatch build scope from the CAPTURED
  project id (pin 1); regression pins a context switch between capture and
  fire, like the 0020 briefing test.
- [ ] Connector grounding lines show scope tags (pin 5); capability answers
  and `/connectors` show scope; project card lists its scoped connectors.
- [ ] Briefing project source selection reads scoped connections ∪ the
  `project_connectors` labels (pin 2), one helper, no drift.

**Files:** `server/assistant_api/runtime.py`,
`server/connectors/execution.py` (only if the set truly must be passed
per-request — prefer runtime-side set construction),
`tests/test_connectors*.py`, `tests/test_scheduler.py`,
`tests/test_task_queue.py`.

## Phase 3 — Connect flows capture scope by talking

- [ ] Natural connect intent + `/connect`: with a current project, ask the
  one scope question (pin 4); explicit for-this-project/globally phrases skip
  it; the answer records the scoped or global connection and (if scoped)
  writes the `project_connectors` label.
- [ ] Web connect form and mobile connect prompt: pass an optional
  `project_id` through the existing connect endpoint; validated against the
  caller's projects; UI copy states the scope it will create. No new
  permanent UI.
- [ ] MCP: `/v1/connectors/mcp/admit` accepts optional `project_id`
  (validated); conversation admission asks the same scope question when a
  project is current; an MCP connector admitted into a project is invisible
  outside it (rides the same scoped-connection rows).
- [ ] Disconnect respects scope ("disconnect github from this project" vs
  global) and truthfully lists what remains connected where.

**Files:** `server/assistant_api/runtime.py`, `server/assistant_api/http.py`,
`apps/web` connect form + `apps/mobile` connect prompt (copy + optional
field only), `tests/test_http_api.py`, `tests/test_connect_flow*.py`.

## Phase 4 — End-to-end proofs + validation

- [ ] Fake-connector proofs, no dev server: (a) key on project A refused in
  project B and in global mode with truthful speech; (b) global key usable
  inside a project; (c) scheduled fire uses the captured project's scope
  after a context switch; (d) MCP admitted into a project is invisible
  outside it; (e) exit-to-global phrase flips the capability answer.
- [ ] Full `.venv` suite (0 skips), `npm run check`,
  `.venv/bin/python scripts/agent_preflight.py` with the named migration
  grant. Update this plan, `docs/checklist.md` mirrors, and the save row.

## Owner decisions

- [x] Effective-scope rule: global keys ARE usable inside projects;
  project keys are project-only (owner's stated flow, pinned 2026-07-14 —
  veto by saying so).
- [ ] Named grant for `supabase/migrations/0021_project_scoped_connections.sql`
  (this plan requests it; declare to preflight when implementing).

## Risks

- SQLite NULL-uniqueness (pin 3's COALESCE index) — test the double-connect
  and re-connect paths on both scopes.
- Two-gates drift between `project_connectors` and scoped connections —
  pin 2 resolves it; add a test that the label alone never grants execution.
- Grounding-line bloat — keep scope tags compact.
- Silent behavior change for existing single-user setups — Phase 1 keeps
  everything global until Phase 2 lands with tests; existing NULL rows must
  behave exactly as before.

## Cut line (if the round gets big)

Phase 0 alone is a shippable slice. Phases 1+2 are the essential isolation
and go together. Phase 3 can land terminal/API-first (web/mobile copy in a
follow-up). Never ship Phase 3's "ask the scope question" without Phase 2's
gate actually enforcing the answer.

## Kickoff prompt (Codex Sol / GPT 5.6)

```text
You are Codex Sol, the primary implementer for the Blob repo — Claude Fable
is the reviewer/architect. Read AGENTS.md, then
docs/saves/current-handoff.md (Current Save + last ~6 rows), then
docs/plans/project-scoped-connectors-plan-2026-07-14.md — that plan is your
work order (work order F). Execute it phase by phase in order, Phase 0
first as its own commit-sized slice.

Verify every pin against the current repo before building and record
material deviations in the plan with reasons. Make the smallest coherent
change per phase; add tests for every behavior change (fake clocks, fake
connectors, in-process TestClient, no sleeps, no dev servers); route all
connector execution through ConnectorExecutor; keep speech
personality-only with data in content/blocks; never invent defaults —
the scope question is asked, not assumed; truthful refusals name the
scope. Existing global connections (project_id NULL) must behave exactly
as before.

Constraints: work stays local on dev; never commit, push, or open a PR.
Owner-gated grant named by this work order:
supabase/migrations/0021_project_scoped_connections.sql (new file only;
0016-0020 untouched) — declare it to preflight. No .env or AGENTS.md
changes expected; if you believe one is needed, stop and record the
question in the plan instead.

Validation before finishing: full .venv suite (0 skips), npm run check,
the Phase 4 end-to-end proofs, then
.venv/bin/python scripts/agent_preflight.py with the named grant. Update
the plan checkboxes, docs/checklist.md mirrors, and append a save-file
Recent Message Log row. Report back: what landed per phase, deviations,
exact test counts, and what remains.
```
