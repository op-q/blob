# Terminal Chat Shakeout 001 - 2026-07-06

Last checked: 2026-07-06

This report captures the 10 terminal conversations run after the
`AI Test Logging Manual` was added. The goal was to find what works and what
breaks in the project, Codex, GitHub, Claude/task-packet, memory, notes,
connector, weather, and capability-status flows.

## Scope

Tested through the terminal surface with gitignored chat logs enabled.

Clean logs:

- `logs/chats/shakeout-20260706-10convos-seq/01`
- `logs/chats/shakeout-20260706-10convos-seq/02`
- `logs/chats/shakeout-20260706-10convos-seq/03`
- `logs/chats/shakeout-20260706-10convos-seq/04`
- `logs/chats/shakeout-20260706-10convos-seq/05`
- `logs/chats/shakeout-20260706-10convos-seq/06`
- `logs/chats/shakeout-20260706-10convos-seq/07`
- `logs/chats/shakeout-20260706-10convos-seq/08`
- `logs/chats/shakeout-20260706-10convos-seq/09`
- `logs/chats/shakeout-20260706-10convos-seq/10`

Each clean run used an isolated SQLite database under `/tmp` so normal local
Blob state was not modified. Runs 1-9 forced the offline provider to expose
routing behavior without live-model/network noise. Run 10 used the configured
environment.

An earlier parallel run wrote interleaved conversations into shared files under
`logs/chats/shakeout-20260706-10convos/`; do not use those logs for line-level
evidence except as proof that parallel terminal shakeouts need one log
directory per conversation.

## What Worked

- Exact project commands worked: create project, report current project, draft
  a plan, and show the plan all stayed server-owned and carried
  `current_project`.
- Memory commands worked: remember, list, search, forget, and empty search.
- Notes commands worked: create, search, append, search, and list.
- GitHub safety worked for the unconnected state: repo reads and PR attempts
  did not fake success.
- Reminder honesty worked: "remind me at 6pm" truthfully said no scheduler is
  wired yet.
- Weather failures were server-owned and honest when DNS/network lookup failed.

## P0 Findings

### P0.1 Natural Project State Changes Still Fall Through

Evidence:

- Convo 02: `create a project called code`, `enter it`, and `enter code`
  returned `response_source: model:offline`.
- `current_project` stayed `null`.
- `enter project code` later hit the deterministic project path and correctly
  reported no project named `code`.

Why it matters:

This is the exact class of trust failure from the original owner log. Blob must
never let model text imply project create/enter success unless the server
actually mutated project state.

Retest:

- `create a project called code` returns a server-owned create response with
  `current_project: code`, or a truthful unsupported-phrase response.
- `enter it` after create resolves to the last mentioned project or asks a
  grounded clarification.
- `enter code` routes to project lookup when a project named `code` exists.

### P0.2 Project -> Codex -> GitHub PR Path Is Not Yet One Flow

Evidence:

- Convo 06: `is my codex key live still?`, `ping my codex api for me`, and
  follow-up `yes` all returned `model:offline`.
- `/codex say hello` routed, but exposed `codex_cloud` in speech and only
  returned a connect-first response.
- Convo 09: `/github pr ...` and "open a pull request for this" correctly did
  not fake a PR, but there was no Codex-produced change for GitHub to use.

Why it matters:

The MVP goal is not "Codex command exists"; it is: Blob is inside a project,
delegates a bounded task, receives or records a Codex result, and turns a real
diff into a GitHub PR under approval.

Retest:

- From a current project, "use Codex for this task" routes to a project-scoped
  Codex task packet or real Codex dispatch.
- Codex connection/key-health questions route deterministically.
- After a Codex result with proposed files, "open a PR" routes through GitHub
  with approval and never claims success without the GitHub response.

## P1 Findings

### P1.1 Natural Connector Inventory Is Not Server-Owned

Evidence:

- Convo 05 and 06: `what connectors do i have` returned generic
  `model:offline` speech.
- `is github connected yet?`, `connect github`, and `/connector github` did
  route correctly afterward.

Retest:

- `what connectors do i have` returns the real connector catalog/status in
  `content`, with short speech.

### P1.2 Natural Task Status Is Not Server-Owned

Evidence:

- Convo 07: slash task commands worked, but `what is my current task?`
  returned `model:offline` instead of the active task.

Retest:

- Natural current-task questions route to the task repository and return the
  active task fields.

### P1.3 Time And Date Questions Still Fall Through In Terminal Offline Mode

Evidence:

- Convo 08: `what time is it?` and `what day is it?` returned
  `model:offline` generic speech.

Retest:

- Time/date questions should either be deterministic server-owned replies or
  model replies grounded by server clock context. They must not be generic
  offline filler.

### P1.4 Greeting Pending-Name Flow Swallows Capability Questions

Evidence:

- Convo 10: after `hi`, Blob asked what to call the user.
- The next user message, `what can you do right now?`, was consumed as "no
  name then" instead of answering capabilities.

Retest:

- If the pending name follow-up receives a capability/status/project/tool
  question, cancel or defer the name flow and answer the real question.

## P2 Findings

### P2.1 Structured Rows Still Live In Speech

Evidence:

- Memory, notes, task packet, connector detail, and component list responses
  put structured rows in `speech`.

Retest:

- Structured rows should move to `content` while `speech` stays compact and
  characterful.

### P2.2 Log Isolation Needs To Be Part Of Manual Shakeouts

Evidence:

- Parallel terminal runs can interleave conversations when they share a log
  directory and start in the same second.

Retest:

- Manual shakeouts should run sequentially or set a unique
  `ASSISTANT_CHAT_LOG_DIR` per conversation.

## Recommended Fix Order

1. Project intent routing and mutation truth.
2. Codex connection/status/key-health routing plus internal id cleanup.
3. Natural "use Codex for this project task" -> task packet/dispatch.
4. GitHub PR handoff from a real Codex diff.
5. Natural connector inventory and task status.
6. Time/date deterministic terminal replies.
7. Pending-name interruption handling.
8. Move structured rows from `speech` to `content`.
