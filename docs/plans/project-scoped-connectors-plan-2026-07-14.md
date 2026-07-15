# Project-Scoped Connector Keys & MCP Isolation — Plan (2026-07-14)

Status: COMPLETE LOCALLY — work order F, Fable-reviewed 2026-07-14
(**approve, no blocking findings** — see the review at the end); awaiting
owner commit.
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

- [x] Exit to global: deterministic phrases ("leave project", "exit project",
  "leave the project", "close project", "go global", "back to global") clear
  the persisted current project and answer truthfully ("Back to global — no
  current project."). Must be intercepted BEFORE the name-capture reflex;
  regression: "leave project" never becomes a remembered name, and the reply
  to "which project are we in?" flips correctly afterwards.
- [x] Add-connector parse: support the advertised `project <name> add
  connector <connector>` in addition to the current-project
  `project add connector <x>`. Help speech and parser must agree; test both
  shapes plus the failure wording for an unknown project.
- [x] Honest connect speech: remove the "project-specific config and
  permissions" promise from `connected_connector_speech`. If this lands in
  the same round as Phases 1–3, reword to describe the real scope question
  instead; wording must never outrun the code that exists when it merges.
- [x] Routing regressions: the schedule/queue/cancel overreach probe phrases
  from earlier reviews still route unchanged.

Phase 0 landed locally as an isolated slice on 2026-07-14. Verification: 67
focused project, connector-grounding, task-queue, and schedule-intent tests
passed. Pin audit found no material architecture deviation; the project test
fixture was brought in line with normal bootstrap by seeding the connector
catalog before exercising the existing foreign key.

**Files:** `server/assistant_api/runtime.py`, `tests/test_projects*.py` /
routing tests.

## Phase 1 — Storage: the scope column (migration 0021 — owner grant named)

- [x] SQLite `user_connector_connections`: add nullable `project_id`
  (FK projects, ON DELETE CASCADE); replace the `UNIQUE (user_id,
  connector_name)` constraint per pin 3. Existing rows stay NULL = global
  (no behavior change on upgrade).
- [x] Supabase `0021_project_scoped_connections.sql` mirrors it (forward
  amendment; 0019/0020 untouched; RLS per pin 7).
- [x] Repository API: connect/disconnect/status/list gain an optional
  project scope; add clearly named helpers for "global set", "project set",
  and "effective set for context" — keep existing callers compiling and
  behaving global-only until Phase 2 switches them deliberately.

Phase 1 landed locally on 2026-07-14. Verification: 68 storage, HTTP, and
connector-grounding tests passed. The SQLite upgrade uses a data-preserving
table rebuild because its legacy table-level unique constraint cannot be
dropped with `ALTER TABLE`; this is an implementation detail required to meet
the pin, not a scope deviation. Existing rows and default repository calls
remain global (`project_id NULL`).

**Files:** `server/storage/database.py`, `server/storage/repositories.py`,
`supabase/migrations/0021_project_scoped_connections.sql`,
`tests/test_storage.py`.

## Phase 2 — The execution gate (the actual isolation)

- [x] One shared effective-scope helper in the runtime (pin 6); executor
  receives the effective set for the turn/fire context.
- [x] Project-scoped key refused outside its project with a truthful,
  scope-naming reason; global key works inside projects; inside a project
  the project row's credentials win (pin 3).
- [x] Scheduled fires and queued-task dispatch build scope from the CAPTURED
  project id (pin 1); regression pins a context switch between capture and
  fire, like the 0020 briefing test.
- [x] Connector grounding lines show scope tags (pin 5); capability answers
  and `/connectors` show scope; project card lists its scoped connectors.
- [x] Briefing project source selection reads scoped connections ∪ the
  `project_connectors` labels (pin 2), one helper, no drift.

Phase 2 landed locally on 2026-07-14. Verification: 119 focused scope,
grounding, Codex, briefing, scheduler, queue, storage, and in-process HTTP tests
passed. Captured connector scope is also retained across an approval. No
material pin deviation: `project_connectors` remains a briefing label and the
executor-authorized connection set remains the only execution gate.

**Files:** `server/assistant_api/runtime.py`,
`server/connectors/execution.py` (only if the set truly must be passed
per-request — prefer runtime-side set construction),
`tests/test_connectors*.py`, `tests/test_scheduler.py`,
`tests/test_task_queue.py`.

## Phase 3 — Connect flows capture scope by talking

- [x] Natural connect intent + `/connect`: with a current project, ask the
  one scope question (pin 4); explicit for-this-project/globally phrases skip
  it; the answer records the scoped or global connection and (if scoped)
  writes the `project_connectors` label.
- [x] Web connect form and mobile connect prompt: pass an optional
  `project_id` through the existing connect endpoint; validated against the
  caller's projects; UI copy states the scope it will create. No new
  permanent UI.
- [x] MCP: `/v1/connectors/mcp/admit` accepts optional `project_id`
  (validated); conversation admission asks the same scope question when a
  project is current; an MCP connector admitted into a project is invisible
  outside it (rides the same scoped-connection rows).
- [x] Disconnect respects scope ("disconnect github from this project" vs
  global) and truthfully lists what remains connected where.

Phase 3 landed locally on 2026-07-14. Natural and slash connect/disconnect
flows ask when scope is absent, retain the answer through the safe client
prompt, and edit the exact scoped row. HTTP validates `project_id` ownership;
mobile displays and submits the server-selected scope for both key and MCP
cards. MCP admission keeps catalog detail in `content`, records the selected
connection row and project label, and remains behind catalog review plus
`ConnectorExecutor` activation.

Material plan/repo deviation: there is no web connect form to update. It was
deliberately removed on 2026-07-08 (`docs/checklist.md` and `AGENTS.md` keep
the signed-in web surface free of credential entry); mobile is the existing
safe key UI. Recreating that deleted web flow would violate current product
architecture, so this phase updated the shared API and mobile prompt only. No
permanent UI was added.

**Files:** `server/assistant_api/runtime.py`, `server/assistant_api/http.py`,
`apps/web` connect form + `apps/mobile` connect prompt (copy + optional
field only), `tests/test_http_api.py`, `tests/test_connect_flow*.py`.

## Phase 4 — End-to-end proofs + validation

- [x] Fake-connector proofs, no dev server: (a) key on project A refused in
  project B and in global mode with truthful speech; (b) global key usable
  inside a project; (c) scheduled fire uses the captured project's scope
  after a context switch; (d) MCP admitted into a project is invisible
  outside it; (e) exit-to-global phrase flips the capability answer.
- [x] Full `.venv` suite (0 skips), `npm run check`,
  `.venv/bin/python scripts/agent_preflight.py` with the named migration
  grant. Update this plan, `docs/checklist.md` mirrors, and the save row.

Phase 4 fake-connector/in-process HTTP proofs passed locally on 2026-07-14:
project A isolation in project B and global mode, global fallback inside a
project, captured scheduled scope after a context switch, scoped MCP
invisibility after activation, and exit-to-global capability grounding. Full
`.venv` suite: 603 tests passed, 0 skipped. `npm run check`: passed (603 server
tests, mobile/desktop/web typechecks, 39 web tests). Preflight with the named
`0021` grant passed (0 failures, 1 expected owner-grant warning; 19 changed
paths; suite 603 OK; full typechecks passed).

## Owner decisions

- [x] Effective-scope rule: global keys ARE usable inside projects;
  project keys are project-only (owner's stated flow, pinned 2026-07-14 —
  veto by saying so).
- [x] Named grant for `supabase/migrations/0021_project_scoped_connections.sql`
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

## Fable review — work order F (2026-07-14)

Reviewer: Claude Fable. Independently re-ran the full suite (603 OK, 0
skips — matches the report) and `npm run check` (green through the web
tests). Verdict: **approve — no blocking findings.** All four phases and
both bugs are done; the isolation is real, not a label.

Verified against the pins (empirically, not from the summary):

- **Isolation proven end-to-end through the real HTTP API** (in-process
  TestClient, fresh temp DB): a key connected to project alpha via
  `POST /v1/connectors/web_search/connect` with `project_id` produced a
  scoped DB row; inside project beta the gate refused with "web search is
  connected to project alpha only, so it is unavailable in project beta";
  in global mode with "unavailable in global mode" — before any connector
  call. A bogus/foreign `project_id` on connect got 404 "Project scope not
  found for this account" (ownership validated in `project_for_context`,
  which checks `user_id`; the same validation guards MCP admit and
  disconnect).
- **The effective-scope helper matches pins 1/3/6**: global rows first,
  project rows overwrite inside the project (project credentials win);
  ONE helper (`effective_connector_connections`) feeds
  `current_connected_services`, and `execute_connector` builds the
  executor per call with the effective set, rewriting
  `CONNECTION_REQUIRED` into the scope-naming refusal.
- **Captured context rules fires and approvals**: briefing/Codex/GitHub
  paths pass an explicit `project_id`; pending approvals snapshot their
  project scope (`pending_approval_project_ids`) and the "yes" replays
  with it — queued-dispatch-after-context-switch and
  approval-keeps-captured-scope are both test-pinned in
  `tests/test_project_connector_scope.py` (12 dedicated tests).
- **Phase 0 bugs fixed and re-reproduced**: the original repro (wake →
  name question → "leave project") now returns "Back to global — no
  current project" instead of filing a name — exit phrases are
  exact-match entries in `parse_project_command`, which runs in the
  component-command stage BEFORE the name flow (and the exit action also
  clears `awaiting_name` defensively). Both add-connector shapes work
  (`project add connector <x>`, `project <name> add connector <x>`).
- **The scope question is asked, not assumed**: "connect web_search"
  inside a project asks "project alpha only, or globally?"; the answer
  intercept is armed only while `pending_connector_scope_name` is set
  (no routing overreach), supports cancel, and re-prompts on anything
  unparseable. Explicit scope phrases skip the question (test-pinned).
- **Storage matches pin 3**: SQLite legacy `UNIQUE (user_id,
  connector_name)` is removed via a data-preserving table rebuild (the
  constraint cannot be ALTERed away — accepted implementation detail),
  replaced by the `COALESCE(project_id, '')` unique index; migration
  0021 mirrors it in Postgres, drops the user insert/update/delete RLS
  policies (read-only pattern, pin 7), and touches nothing in 0016–0020.
  Existing NULL rows stay global.
- **Declared deviation accepted**: there is no web connect form to update
  — it was deliberately removed 2026-07-08; recreating it would violate
  the signed-in web surface rules. Mobile ConnectPrompt shows the
  server-selected scope and refuses to submit without one when the server
  asked. Correct call.

Non-blocking cosmetic note: the scope-answer confirmation wording
("web search is not connected to project alpha only yet") is clunky —
fine to polish opportunistically, no slice needed.

Owner steps now stacked: commit work order F, push Supabase migrations
0016–0021, then the phone rehearsals. After that the next agent-buildable
order is autopilot Phase B background-lane dispatch.
