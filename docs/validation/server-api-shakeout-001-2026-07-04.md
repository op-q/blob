# Server API Shakeout 001 - 2026-07-04

Last checked: 2026-07-04

This is the first full exploratory shakeout of Blob's live HTTP server API.
It focused on whether the server can support the owner goal: work from a
phone through one Blob conversation, with CLI/terminal available only when
needed.

## Verdict

Blob has the right server-first bones for the phone-first founder workflow.
The API already owns conversation state, projects, memory, notes, connector
status, task context, background work acknowledgements, and a client-renderable
response contract.

The weak spot is trust polish. Several routes still drift from real server
state or report success too loosely. That makes Blob feel unreliable even when
the underlying architecture is promising.

The next work should prioritize trust repair before adding more features.

## Test Scope

Tested with local HTTP API only. No real user service credentials were used.
Fake connector keys were intentionally connected to test storage, failure, and
restart behavior.

Covered:

- `/health`
- `/v1/sessions`
- `/v1/message`
- `/v1/nudge`
- `/v1/connectors`
- `/v1/components`
- `/v1/connectors/{name}/connect`
- `/v1/connectors/{name}/disconnect`
- `/v1/task`
- `/v1/work/{run_id}`
- `/v1/audio/message` negative path
- Server restart persistence with the same SQLite DB

Not covered:

- Physical phone LAN test
- Real hosted reasoning key
- Real GitHub PAT
- Real Codex/OpenAI key
- Real ElevenLabs voice
- WebSocket stream endurance
- Hosted Fly.io API

## Test Setup

Local server was run against an isolated temporary SQLite DB with chat logging
disabled.

Key properties:

- Temporary DB: `/tmp/blob-api-deep-dive-8766.sqlite3`
- Chat logging: off
- Real OpenAI/Ollama keys: intentionally unset
- Connector keys: fake values only
- Server restarted once against the same DB to test persistence

The first sandbox-started server could bind locally but sandboxed HTTP clients
could not connect. The usable test pass used an escalated localhost server and
local HTTP client. Both server processes were stopped after the run.

## What Worked Well

### Response Contract

The API response shape is useful for thin clients:

- `face_state`
- `caption`
- `speech`
- `content`
- `needs_connect`
- `current_project`
- `response_source`
- optional visual controls
- optional `speech_audio`

This lets mobile render Blob without inventing assistant state locally.

### Project Flow

Project creation, current-project lookup, and plan drafting worked:

- `create project mobile-api-shakeout: Make the phone demo honest and reliable`
- `what project are we in?`
- `plan work for mobile-api-shakeout`
- `what's the plan?`

The plan survived server restart.

### Persistence

These persisted across server restart:

- Current project
- Project plan note
- Manual memory
- Notes
- Connector connection statuses
- Current task capsule
- Autopilot activity log

This is the core of Blob feeling more durable than a normal chat window.

### Connector Grounding

Connector catalog and status routes returned real data. Natural language
connect/status questions routed deterministically:

- `connect github`
- `connect ChatGPT`
- `is github connected yet?`
- `is ChatGPT connected?`

Blob did not ask for keys in chat. It pointed at the connect form, which is
the right safety shape.

### Internal Weather Connector

`weather in Stockholm` returned a real structured weather result in `content`.
This is a good proof of the server-owned tool model.

### Task Packets And Autopilot Foundation

`/task` commands, `/task packet codex`, and the autopilot away-summary path
already produce useful handoff material. The durable activity log is a strong
foundation for "what happened while I was away?"

## P0 Findings

### P0.1 Stored Codex Key Can Become Blob's Brain

Evidence:

- Connected a fake `codex_cloud` key through the API.
- Restarted the server with no explicit reasoning env key.
- Server printed: `reasoning provider: stored codex_cloud OpenAI key`.
- Normal conversation then tried OpenAI with the fake key and failed.

Code anchor:

- [bootstrap.py](/home/user/code/blob/server/assistant_api/bootstrap.py:79)

Why it matters:

Codex Cloud is supposed to be a delegated coding tool, not Blob's reasoning
brain. A user-connected tool key should not silently change Blob's identity or
provider routing after restart. It also means a bad connector key can poison
normal conversation.

Recommended fix:

- Remove `_reasoning_provider_from_stored_key` from default bootstrap.
- If this behavior is ever needed for a local dev shortcut, gate it behind an
  explicit env var with a loud name.
- Make `/health` show the actual selected provider, not `offline_or_stored`.

### P0.2 Background Work Reports Success When The Result Is An Error

Evidence:

- Fake Codex key produced a final assistant response with `face_state: error`.
- The surrounding work run status was still `succeeded`.

Code anchor:

- [background_work.py](/home/user/code/blob/server/assistant_api/background_work.py:91)

Why it matters:

The phone UI will tell the user "done" while Blob actually failed. For away
work, this is a trust-breaker.

Recommended fix:

- Treat `FaceState.ERROR` as a failed work run.
- Also fail the work run when connector execution returns a failed result.
- Preserve the final response in the work run, but set `status: failed` and
  `error` to a compact reason.

### P0.3 Slash Commands Can Be Accidentally Backgrounded

Evidence:

- `/task next Fix a small UI issue` started background work because the text
  contained `fix `.
- `/task next Use calmer copy` routed correctly.

Code anchor:

- [http.py](/home/user/code/blob/server/assistant_api/http.py:553)

Why it matters:

Commands must be deterministic. If a slash command can be intercepted by a
broad natural-language background heuristic, Blob will feel random.

Recommended fix:

- Return `False` from `should_start_background_work` for slash commands unless
  the request body explicitly sets `background: true`.
- Add route tests for slash commands containing `fix`, `debug`, `build`,
  `review`, and `implement`.

## P1 Findings

### P1.1 Capability Reflex Is Stale

Evidence:

- `what can you do right now?` said Blob was "still saving up for a GitHub
  connector."
- `/v1/connectors` showed GitHub was already in the real catalog.

Code anchor:

- [reflexes.py](/home/user/code/blob/server/assistant_api/reflexes.py:929)

Why it matters:

This is exactly the kind of canned drift that makes Blob feel fake. Capability
answers should never contradict live server state.

Recommended fix:

- Move capability answering into runtime where the real connector catalog is
  available.
- Generate the answer from `runtime.connector_statuses()`.
- Keep a short Blob-voice wrapper, but keep facts server-derived.

### P1.2 Time Question Still Fails In Offline Mode

Evidence:

- `what time is it?` returned an unrelated offline-provider response.

Why it matters:

The server already injects time into model context, but a basic time question
should not depend on model quality. Phone users will ask small utility
questions constantly.

Recommended fix:

- Add deterministic time/date intent before model routing.
- Use server clock, include timezone, and keep the response short.
- Keep time grounding in prompts as a second layer, not the only layer.

### P1.3 Audio Endpoint 500s Without `python-multipart`

Evidence:

- `POST /v1/audio/message` with no form body returned HTTP 500.
- Server log showed `AssertionError: The python-multipart library must be
  installed to use form parsing.`

Code anchor:

- [http.py](/home/user/code/blob/server/assistant_api/http.py:277)

Why it matters:

Voice is central to phone-first Blob. The route is mounted, but the default
environment can fail before returning Blob-shaped error JSON.

Recommended fix:

- Add `python-multipart` to the server dependency set if audio upload is core.
- Or guard import/config at app startup and return a clear 503 from
  `/v1/audio/message`.
- Add an HTTP route test for missing multipart dependency if feasible.

### P1.4 Autopilot Replaces The Active Task

Evidence:

- A user task was active.
- `keep improving yourself while I am away` started autopilot.
- `/v1/task` then showed the autopilot task instead of the previous user task.

Code anchor:

- [runtime.py](/home/user/code/blob/server/assistant_api/runtime.py:2504)

Why it matters:

Autopilot should not silently overwrite what the user was doing. The product
promise is "Blob holds many things," not "one global slot gets clobbered."

Recommended fix:

- Give autopilot a separate lane from the current user task.
- Or ask before replacing an active task.
- Or preserve the previous task and restore it when autopilot stops.

### P1.5 Work Runs Are Not Durable

Evidence:

- After server restart, `GET /v1/work/{old_run_id}` returned 404.

Why it matters:

This is okay for an MVP bridge, but it conflicts with the "work while I am
away" experience. Away work needs restart-safe run state.

Recommended fix:

- Persist work runs and events to SQLite/Postgres.
- Treat in-memory runs as a local dev fallback only.
- If not fixed before demo, make UI wording avoid implying durable background
  execution across restarts.

## P2 Findings

### P2.1 Structured Data Still Leaks Into Speech

Evidence:

- Memory search and notes search returned table-like rows in `speech`.
- Task packet content is useful but still terminal-shaped.

Code anchor:

- [runtime.py](/home/user/code/blob/server/assistant_api/runtime.py:695)

Why it matters:

The speech/content split is the right contract. Mobile needs structured
results in `content`, with Blob's voice kept short and natural.

Recommended fix:

- Move memory results into `content`.
- Move notes rows into `content`.
- Add compact content cards for task packets and activity summaries.

### P2.2 `list my projects` Omits `current_project`

Evidence:

- The project list returned content but top-level `current_project` was null,
  even though a current project existed.

Code anchor:

- [runtime.py](/home/user/code/blob/server/assistant_api/runtime.py:1165)

Why it matters:

Mobile can lose state hints if only some project responses include
`current_project`.

Recommended fix:

- Include current project on project list responses when one exists.

### P2.3 `/connectors` Is Less Useful Than `/connector status`

Evidence:

- `/connectors` produced component-style output.
- `/connector status` produced clearer status content.

Why it matters:

Users will ask for "connectors" when they want "what is connected?"

Recommended fix:

- Make `/connectors` an alias for status, or clearly separate
  `/components` from connector status.

### P2.4 Fake Keys Are Marked Connected

Evidence:

- Fake keys for GitHub, Codex, and web search were stored and reported as
  `connected`.
- First real call then failed.

Why it matters:

The key storage succeeded, but the service was not verified. The UI should not
overstate readiness.

Recommended fix:

- Add `stored_unverified` or `connected_unverified`.
- Mark `verified` only after a successful capability check or first call.

## Phone-Founder Workflow Assessment

The direction is possible with today's web connections and the current
architecture. The pieces Blob needs are already visible:

- Phone client stays thin.
- Server owns memory, tools, approvals, tasks, projects, and background state.
- Connectors become the hands.
- The model remains replaceable.
- CLI/terminal remains a power surface, not the main UI.

But the phone lifestyle requires stronger truth guarantees than a terminal
prototype. On a phone, the user will not inspect logs, retry commands, or
notice subtle state drift. Blob must be boringly honest about:

- What is connected
- What is running
- What failed
- What persisted
- What it can do right now
- Whether background work is actually durable

## Recommended Next Agenda

Fix in this order:

1. Remove stored Codex key as reasoning fallback.
2. Exclude slash commands from auto-background heuristics.
3. Make background work status reflect assistant/connector failure.
4. Replace hardcoded capability speech with live connector-derived speech.
5. Add deterministic time/date intent.
6. Fix or dependency-lock `/v1/audio/message`.
7. Prevent autopilot from clobbering the active task.
8. Move memory/notes/task result rows into `content`.
9. Add verified/unverified connector state.
10. Persist background work runs.

## Retest Criteria For Shakeout 002

The next API shakeout should pass these before calling the phone demo reliable:

- `what can you do?` matches the live connector catalog.
- `what time is it?` answers from the server clock in offline mode.
- `/task next Fix ...` does not start background work unless explicitly asked.
- Failed fake-Codex background work returns work status `failed`.
- Restarting after a connected Codex key does not switch Blob's brain.
- `/v1/audio/message` returns Blob-shaped JSON errors when upload parsing is
  unavailable or malformed.
- Starting autopilot does not erase the user's active task without an explicit
  choice.
