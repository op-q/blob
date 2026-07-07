# Terminal Chat Shakeout 002 - 2026-07-07

Last checked: 2026-07-07

This is the retest report for the trust repairs driven by
`terminal-chat-shakeout-001-2026-07-06.md`. Every P0/P1 finding from that
report was retested with the scripted runner (`scripts/terminal_shakeout.py`)
against probe lanes in `docs/validation/probes/`, offline first, then a
live-provider pass.

## Scope

- Surface: terminal (`python3 -m server.assistant_api`, piped stdin).
- Isolation: fresh SQLite DB per conversation under `/tmp`, one gitignored
  log dir per conversation (`ASSISTANT_DB_PATH`, `ASSISTANT_CHAT_LOG_DIR`).
- Offline runs force `OLLAMA_MODEL=""`/`OPENAI_API_KEY=""` (existing env beats
  `.env` in `load_dotenv`). The live pass used the configured local
  environment; the conversational control turn answered from
  `model:ollama:gpt-oss:120b` while every trust-lane turn stayed server-owned.
- Backend suite at time of writing: 385 tests, all passing (baseline before
  the campaign: 341).

Clean logs:

- `logs/chats/baseline-20260707/` — pre-fix reproduction of shakeout-001
  failures with the same probes (evidence the runner catches them).
- `logs/chats/packet4/` — final offline pass, all six lanes, zero failures.
- `logs/chats/live-20260707/` + `logs/chats/live-brain-20260707/` — live pass.

## Retest Results

### P0.1 Natural project state changes — FIXED

Probe lane `projects.txt` (11 turns): `create a project called code` now
returns the server create path with `current_project: code`; `enter it`
resolves to the last-mentioned project ("Already inside code."); `enter code`
switches projects when `code` exists; `enter zzz` / `enter project nope`
refuse truthfully with `No project named "..."`. Every turn is a deterministic
server response; none reach the model. Parser: `parse_project_command`
(natural create regex, pronoun `enter_last`, known-project bare enter with a
reserved-word guard for codex/claude/chatgpt/github). Tests:
`tests/test_project_intent.py`.

### P0.2 Codex key/status + GitHub PR path — FIXED (terminal scope)

- `is my codex key live still?`, `ping my codex api for me`, `check my codex
  key`, `is codex working?` route to `respond_to_codex_key_health_question`:
  unconnected → truthful reply + real connect step + `needs_connect`;
  connected → a real free probe via the new `codex_cloud.check_key` action
  (GET /v1/models with the stored key) reported truthfully either way.
  Tests: `tests/test_codex_key_check.py`, `tests/test_codex_health_routing.py`.
- `/codex` while unconnected no longer leaks the raw policy-gate reason
  ("codex_cloud is not connected. The user must click Connect…"); the denial
  is Blob-voiced with the display name and sets `needs_connect`.
- `/connector codex` resolves the alias to the real component.
- The stored codex_cloud key can no longer become Blob's reasoning brain
  (`bootstrap.py` fallback removed; checklist item 11 first box).
- Project → Codex → GitHub PR is one honest flow, integration-tested with
  fake connectors (`tests/test_codex_github_flow.py`): project context is
  attached to the Codex dispatch on the wire, captured proposed files are
  announced truthfully ("Caught N proposed files — say 'open a PR'"),
  "open a pull request for this" asks for owner/name, creates an
  `ApprovalRequest`, `/approve <id>` dispatches for real, success reports the
  actual PR URL, failure never claims success, and a PR ask with no Codex
  change on hand stays a truthful nudge. Live validation with a real PAT and
  OpenAI key remains owner-gated.

### P1.1 Connector inventory — FIXED

`what connectors do i have` (and variants) returns the live catalog/status in
`content` with short speech, via `respond_with_connector_status`.

### P1.2 Natural task status — FIXED

`what is my current task?` / `what am i working on` hit the task repository
(`parse_task_command` natural phrases); task rows render in `content`; the
no-task answer stays truthful.

### P1.3 Time and date — FIXED

`what time is it?` / `what day is it` / date variants are deterministic
server-clock replies (`respond_to_time_question`), never offline filler.

### P1.4 Pending-name interruption — FIXED

After the first-greeting name ask, a question (`what can you do right now?`)
cancels the capture and gets the real answer instead of "No name then".
Capability questions themselves now answer from live connector state
(`respond_with_live_capabilities`) — the hardcoded `capability_response`
(which still claimed there was no GitHub connector) is gone.

### P2.1 Structured rows in speech — FIXED for memory/notes/task

Memory list/search, notes list/search, task status/start/update, and task
packets now put rows in `content` with short in-character speech. Also fixed:
`replace_response_speech` (repeat-dedup) used to silently drop `content`,
`needs_connect`, `current_project`, and `response_source` from deduped
responses.

### P2.2 Log isolation — ADOPTED

The runner enforces one log dir per conversation and sequential runs.

## Still Open (out of this campaign's scope)

- HTTP API boxes from checklist item 11: auto-backgrounding slash commands,
  marking background work failed, `/v1/audio/message` clean errors, autopilot
  active-task clobbering.
- Owner-gated: live Codex/GitHub validation with real keys, the
  no-local-computer Codex web/cloud demo.
- `last_codex_answer` (the PR handoff buffer) is in-memory only and lost on
  restart.
- Autopilot loop → executor unification
  (`docs/saves/fable-autopilot-2026-07-06.patch`).

## How To Re-run

```bash
.venv/bin/python scripts/terminal_shakeout.py --run-id retest \
  docs/validation/probes/projects.txt \
  docs/validation/probes/connectors-codex.txt \
  docs/validation/probes/time-date.txt \
  docs/validation/probes/task-status.txt \
  docs/validation/probes/name-flow.txt \
  docs/validation/probes/github-pr.txt
```

Exit code 0 with "All expectations met." is the pass bar. Add `--live` (with
the brain env configured) for the live-provider pass; expectations are
identical because every probe turn must be server-owned either way.
