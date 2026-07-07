# Server API Shakeout Template

Last checked: 2026-07-04

Use this when the owner asks for a deep Blob API test, a phone-readiness test,
or a "try the server as much as possible and tell me what is good/bad" pass.

## Invocation Prompt

Use this prompt to start a future run:

```text
Run a full Blob server API shakeout. Use an isolated temp DB, try multiple
realistic user flows through the HTTP API, restart the server once, test
negative paths, then write a dated numbered report under docs/validation.
Prioritize truthfulness, phone-readiness, persistence, connector behavior,
background work, and whether Blob feels like one reliable operator.
```

For the next numbered run, use:

```text
docs/validation/server-api-shakeout-002-YYYY-MM-DD.md
```

## Required Agent Setup

Before testing:

- Read `AGENTS.md`.
- Read `docs/validation/ai-test-logging-manual.md`.
- Load `blob-run-and-operate`.
- Load `blob-debugging-playbook` if Blob gives stale, canned, fake, empty, or
  obviously wrong replies.
- Load `blob-docs-and-writing` before writing the final report.
- Run `git status --short --branch` and preserve unrelated worktree changes.
- Do not read or print secrets from `.env`.
- Do not use real external credentials unless the owner explicitly asks.

## Environment Rules

Use an isolated DB and no chat logs unless the owner asks otherwise.

Recommended environment shape:

```bash
ASSISTANT_DB_PATH=/tmp/blob-api-shakeout-<run>.sqlite3
ASSISTANT_CHAT_LOG=0
ASSISTANT_API_HOST=127.0.0.1
ASSISTANT_API_PORT=<free-port>
OPENAI_API_KEY=
OLLAMA_MODEL=
OLLAMA_API_KEY=
```

Run doctor first:

```bash
python3 -m server.assistant_api.doctor
```

Only start the local API server when the owner has explicitly requested a live
API test. Stop all server sessions before finishing.

## Test Lanes

### 1. Health And Session Baseline

Check:

- `GET /health`
- `POST /v1/sessions`
- Opening events
- Sleeping/wake behavior if using live sessions
- Provider status clarity

Record:

- Active provider
- Missing config warnings
- Whether response shape is stable

### 2. Basic Conversation

Try:

- `hey blob, what can you do right now?`
- `what time is it?`
- `what's next?`
- A normal open-ended question
- A frustration phrase if relevant

Record:

- `response_source`
- Whether speech contradicts server state
- Whether time/date is server-grounded
- Whether Blob asks unnecessary clarifying questions

### 3. Projects And Plans

Try:

- `create project <name>: <description>`
- `create a project called <name>`
- `what project are we in?`
- `enter it`
- `enter <name>`
- `enter project <name>`
- `plan work for <name>`
- `what's the plan?`
- `list my projects`

Record:

- `current_project`
- `response_source`
- `content`
- Whether `speech` claims a create/enter action that server state does not
  confirm
- Whether plan/current project survives restart
- Whether project list includes enough state for mobile

### 4. Memory And Notes

Try:

- `remember preference: <preference>`
- `memory search <terms>`
- `notes create <title>: <body>`
- `notes search <terms>`
- `notes append <title or terms>: <body>`

Record:

- Persistence after restart
- Whether structured rows are in `speech` or `content`
- Whether Blob's speech stays short and characterful

### 5. Tasks And Background Work

Try:

- `/task start <objective>`
- `/task scope <scope>`
- `/task next <next action>`
- `/task log <summary>`
- `/task packet codex`
- A background-worthy coding request
- A slash command containing words like `fix`, `debug`, `review`, `build`

Record:

- Whether commands route deterministically
- Work run status transitions
- Whether failed final responses mark the run failed
- Whether work runs survive restart

### 6. Connectors

Try:

- `GET /v1/connectors`
- `GET /v1/components`
- `/connector status`
- `connect github`
- `connect ChatGPT`
- `is github connected yet?`
- Connect fake keys only when testing storage/failure
- `is my codex key live still?`
- `ping my codex api for me`
- Disconnect at least one connector

Record:

- Whether speech names user-facing service names
- Whether fake keys are marked connected vs unverified
- Whether live connector status matches capability speech
- Whether key-health/ping language routes deterministically or truthfully
  reports that no health check exists yet
- Whether approvals are required for write-ish actions

### 7. Internal Tools

Try keyless/internal tools:

- `weather in <city>`
- Notes
- Memory
- Task packet
- Idle nudge: `POST /v1/nudge`

Record:

- Whether results land in `content`
- Whether speech/content split is respected
- Whether missing config is reported cleanly

### 8. Audio Endpoint

Try:

- Missing form body
- Missing `audio` field
- Tiny invalid audio bytes
- Valid sample audio if available and allowed

Record:

- HTTP status
- Blob-shaped JSON error or raw 500
- STT fallback path: OpenAI key, local faster-whisper, or no STT

### 9. Restart Persistence

Restart the server with the same isolated DB.

Check:

- Health/provider status
- Current project
- Project plan
- Memory
- Notes
- Connector statuses
- Current task
- Work run lookup for a pre-restart run

Record:

- What persisted
- What was intentionally in-memory
- Any provider or connector key side effects

### 10. Negative Paths

Try:

- Empty `/v1/message`
- Unknown connector connect
- Internal connector connect
- Disconnect missing/not connected connector
- Unknown work run
- Malformed JSON if practical

Record:

- 4xx vs 5xx
- Error detail quality
- Whether errors are Blob-shaped when they should be

## Report Requirements

Create:

```text
docs/validation/server-api-shakeout-<NNN>-YYYY-MM-DD.md
```

The report must include:

- Date and run number
- Scope and non-scope
- Environment summary with no secret values
- What worked well
- P0/P1/P2 findings
- Exact evidence from prompts/routes
- Code anchors for actionable issues
- Why each issue matters for the phone-first workflow
- Recommended fix order
- Retest criteria for the next shakeout

Also update:

- `docs/saves/blob-version-history.md`
- `docs/checklist.md` if findings create or change planned work
- `docs/README.md` if a new docs area or report type is introduced

## Stop Conditions

Stop and report instead of continuing if:

- The server cannot boot after setup attempts.
- The API cannot be reached because of sandbox/network restrictions and the
  owner does not approve local escalation.
- A real credential is required and the owner did not explicitly approve using
  it.
- A destructive command would be needed.

Before final response:

- Stop all dev server sessions started for the shakeout.
- Summarize any validation that was not run.
- State whether code was changed or docs-only changes were made.
