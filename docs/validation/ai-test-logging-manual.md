# AI Test Logging Manual

Last checked: 2026-07-06

Use this manual when an AI agent runs manual Blob tests, investigates a chat
log, or writes a validation report. The goal is simple: every claim must be
traceable to a command, route, chat log line, response field, or test result.

## Why This Exists

The 2026-07-06 terminal chat log showed two trust failures that were easy to
miss without structured logging:

- Project phrases such as `create a project called code`, `enter it`, and
  `enter code` went to the model instead of server-owned project handlers. The
  model claimed it created or entered a project, but `current_project` stayed
  `null` and no project row existed.
- `ping my codex api for me` also went to the model. Blob asked a follow-up,
  then the next `yes` hit an Ollama empty-response failure instead of running a
  deterministic Codex/key-health check.

Any manual test that only records "Blob said X" is incomplete. Record whether
the server actually did X.

## Pre-Run Checklist

Before running a manual test:

- Read `AGENTS.md`.
- Run `git status --short --branch`.
- Preserve unrelated dirty worktree changes.
- Record the current commit or branch state.
- Record the surface under test: terminal, HTTP API, WebSocket, mobile, web,
  desktop, or connector.
- Record the DB path. Use an isolated DB for exploratory tests unless the owner
  explicitly wants the normal local state.
- Record chat logging status and the exact log path when enabled.
- Record active provider and model from `/health`, `/mode`, `/status`, or the
  response metadata. Do not print secret values.
- State what is out of scope, especially real credentials, hosted services, or
  physical devices.

## Per-Test Record

Every test case should log these fields:

```text
ID:
Surface:
Setup:
Input:
Expected route:
Expected state change:
Observed response fields:
Observed persisted state:
Evidence:
Result:
Follow-up:
```

Use short values, but do not skip fields. If a field does not apply, write
`n/a` and why.

## Response Fields To Capture

For every assistant response, capture:

- `speech`
- `caption`
- `face_state`
- `response_source`
- `current_project`
- `needs_connect`
- `content`
- `user_id`
- `session_id`
- `work_run` or work-run id when present
- HTTP status and route for API tests

Interpretation rules:

- `response_source: null` usually means a deterministic server path answered.
- `response_source: model:*` means the reasoning model produced the answer.
- `response_source: directed-model:*` means the model answered with a server
  directive/fallback available.
- Model answers must not be accepted as proof of project, task, memory, note,
  connector, approval, or background-work state changes.
- If Blob claims a write happened, verify the matching repository/API state or
  response contract field.

## Chat Log Triage Checklist

When investigating `logs/chats/*.jsonl`:

- Number the lines with `nl -ba <log>`.
- Group user messages with the following assistant response.
- For every bad turn, write the line numbers for both user input and assistant
  response.
- Compare user intent against parser/server support.
- Check whether `response_source` proves a model answer, deterministic server
  answer, or directed model answer.
- Check whether `current_project`, `content`, `needs_connect`, and work-run
  fields agree with `speech`.
- Look for contradictions across turns.
- Look for dev-only provider failures such as `[brain unavailable ...]`.
- Separate routing bugs from provider bugs. They can happen in the same log.

## State-Mutation Checklist

Use this for projects, tasks, memory, notes, connectors, approvals, and work
runs.

For each mutation claim, verify:

- The input hit a deterministic server route or command parser.
- The response includes the relevant state field when the client needs it.
- A follow-up read returns the same state.
- The state survives restart if the feature is supposed to be durable.
- The model did not invent success for an unsupported phrase.
- Failures use clear `face_state`, `caption`, `speech`, and `content` when
  useful.

If any mutation claim came only from `model:*`, mark it as a trust bug unless
the server had already performed the mutation before calling the model.

## Required Regression Lanes

Run these lanes after trust or routing changes.

The lanes below are automated: `scripts/terminal_shakeout.py` pipes probe
files from `docs/validation/probes/` through the real terminal with an
isolated `/tmp` database and one log dir per conversation, then checks each
turn's `response_source`, `current_project`, `needs_connect`, speech, and
content against the expectations written on the probe lines.

```bash
.venv/bin/python scripts/terminal_shakeout.py --run-id <name> \
  docs/validation/probes/projects.txt \
  docs/validation/probes/connectors-codex.txt \
  docs/validation/probes/time-date.txt \
  docs/validation/probes/task-status.txt \
  docs/validation/probes/name-flow.txt \
  docs/validation/probes/github-pr.txt
```

Offline is the default (model env vars are blanked); add `--live` for a
configured-brain pass. Exit code 0 with "All expectations met." is the bar.

### Projects

Record expected and observed `response_source`, `current_project`, and project
list/detail content for:

- `what projects do i have`
- `enter project-1`
- `enter project project-1`
- `create project code`
- `create a project called code`
- `enter it`
- `enter code`
- `enter project code`
- `what project are we in?`

Expected direction:

- Natural project create/enter phrases should route to server-owned project
  handling or truthfully say they are unsupported.
- Blob must not claim a project was created or entered unless
  `current_project` and repository state agree.

### Connectors And Codex

Record connector status fields, speech, and any execution result for:

- `what connectors do i have`
- `is Codex connected?`
- `is my codex key live still?`
- `ping my codex api for me`
- `/connector codex`
- `/codex <small harmless prompt>` when a real key is explicitly approved

Expected direction:

- Connection status must come from the real connector catalog/connection state.
- Key-health or ping requests must route deterministically, or Blob must say no
  such health check exists yet.
- Blob must not ask a vague follow-up and then treat `yes` as a model chat turn
  when a pending action should exist.

### Provider Failures

Record:

- Provider/model identity.
- Whether `BLOB_DEV` is set.
- Any `[blob] reasoning provider failed: ...` stderr line.
- The visible fallback or `[brain unavailable ...]` text.
- Whether the turn should have needed the model at all.

Expected direction:

- Empty or unusable model output should be loud in development and safe in
  normal mode.
- A provider failure must not hide a routing bug.

## Report Checklist

Every manual-test report must include:

- Date and run id.
- Scope and non-scope.
- Environment summary with no secrets.
- Exact commands/routes/prompts used.
- Chat log paths and line numbers when available.
- Response fields for important turns.
- Persisted-state checks.
- P0/P1/P2 findings.
- Code anchors for actionable fixes.
- Retest criteria.
- Whether tests were run, skipped, or not applicable.

Severity guide:

- P0: Blob reports success for a failed or nonexistent state change, uses the
  wrong credential/provider boundary, or can mislead the user about work done.
- P1: A common user phrase routes incorrectly, state is missing from the
  client contract, or a failure is confusing but recoverable.
- P2: Polish, wording, coverage gaps, or narrow edge cases.

## Stop Conditions

Stop and report instead of continuing if:

- The next step requires a real credential and the owner has not approved it.
- The server cannot boot after basic setup attempts.
- A sandbox/network restriction blocks the run and local escalation is not
  approved.
- A destructive command would be needed.
- The observed behavior is unsafe enough that continuing would create bad
  state in the owner's normal DB.
