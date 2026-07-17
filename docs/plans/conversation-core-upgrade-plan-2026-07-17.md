# Conversation Core Upgrade — 2026-07-17

Driven by the owner's live session `logs/chats/blob-chat-20260717T064346Z-15199.jsonl`,
which surfaced five failures in one two-minute conversation:

1. Model never sees shown data — history records only `speech`, so after
   "list my projects" the model answering "delete all" had no idea two projects
   existed (`remember_exchange` drops `content`).
2. Project deletion does not exist — the model improvised a confirmation, then
   confessed "deletion isn't in my toolbox" after the user said yes.
3. The connector-scope question rejects its own suggested answer — Blob asks
   "project project-1 only, or globally?" but `connector_scope_choice` only
   accepts canned "this project" phrases; the user's "project-1 only" bounced,
   and the retry "project" was hijacked by the project-show command, orphaning
   the pending question.
4. Contract violations — "connect a service" and `/connectors` jam the whole
   catalog into `speech`; contract says data lives in `content`/`blocks`.
5. No pickable list — user wants "connectors" to return a numbered list
   (terminal) / scrollable component (mobile) and to answer with a number.

## Passes

### Pass 1 — history includes shown content

- [x] `remember_exchange` gains a `content` parameter; assistant history message
  becomes speech + bounded "[Shown to user] ..." tail (cap ~700 chars).
- [x] `finalize_response` and `finalize_proactive_response` pass response
  content through.
- [x] Test: after a project list turn, the next reasoning request's history
  contains the project names.

### Pass 2 — real project delete + rename with server-owned confirmation

- [x] `ProjectRepository.rename(...)` and `set_status(...)` (soft delete via
  `status='deleted'`; `list_for_user` already filters `active`).
- [x] `parse_project_command`: `delete project <name>`, `delete it/this
  project`, `delete all projects`, bare `delete all` (asks, then names exactly
  what will be wiped), `rename project <a> to <b>`, `rename it/this project
  to <b>`.
- [x] Pending-deletion confirmation state on the runtime: yes-set executes,
  no-set cancels, anything else cancels silently and routes normally. Runs
  before generic command dispatch.
- [x] Deleting the current project clears `current_project_id` (memory + user
  repository).
- [x] Grounding: `project_grounding_lines()` in the main model prompt so the
  model neither denies real project actions nor invents fake ones.
- [x] Tests: delete by name, delete-all confirm + cancel, rename, current
  project cleared, parser coverage.

### Pass 3 — ChoiceList block + numbered selection

- [x] `server/ui/primitives.py`: `ChoiceItem` + `ChoiceListBlock`
  (`kind: "choice_list"`).
- [x] Runtime `pending_choice` state (kind + ordered options). First routing
  stage resolves digit answers ("2", "2.", "option 2") or exact label matches
  into a canonical follow-up command; any other input clears the pending
  choice and routes normally.
- [x] Connectors list (`connectors`, `/connectors`, "connect a service", …)
  returns short speech + numbered `content` + `choice_list` block, and sets a
  pending choice: picking N routes to that connector's real connect/detail step.
- [x] Scope question sets a two-option pending choice (`Project <name> only` /
  "Globally") with numbered content.
- [x] Mobile: render `choice_list` in `BlobBlocks.tsx` (+ type), scrollable
  read-only rows; typecheck.
- [x] Tests: block dict shape, number resolution, non-matching input falls
  through.

### Pass 4 — contract enforcement + scope answer parser

- [x] `/connectors`, `/components`, "connect what?" move data out of `speech`
  into `content` (+ blocks where sensible).
- [x] Scope answers accept the project's actual name ("project-1 only",
  "project project-1", bare "project", bare project name), numbers via the
  pending choice, and cancel words; a scope-shaped answer is caught BEFORE
  generic command dispatch so "project" can no longer hijack the pending
  question. Two unparseable answers in a row cancel the question instead of
  looping forever.
- [x] `clean_project_name_payload` also strips "that's called / it's called"
  leads (the "called ponchii" class of stored-garbage names).

## Validation

- [x] `python3 -m unittest discover -s tests` green (634 tests with the repo
  venv, 0 failures; 18 new tests added by this plan)
- [x] `npm run mobile:typecheck`
- [x] `.venv/bin/python scripts/agent_preflight.py` before ending the session

## Out of scope

- Mobile tap-to-select on choice rows (conversation-first; typing/saying the
  number is the contract for now).
- Postgres mirror for projects (SQLite-only today, unchanged).
- Autopilot/never-touch surfaces.
