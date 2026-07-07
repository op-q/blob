# Terminal command reference (verified against AGENTS.md Commands + runtime dispatch, 2026-07-03)

Wake the terminal with `blob`. Natural language now drives connect/codex/
github/weather too — slash commands remain the deterministic path. Dispatch
order lives in `respond_to_component_command` (`runtime.py:645` region); see
`blob-architecture-contract` for why order matters.

## Diagnostics and state

| Command | Does |
|---|---|
| `/mode` | Explains provider routing (which brain is live) |
| `/status` | Face state + active brain |
| `/components` | Client-renderable components incl. task.current |
| `/activity` | Recent connector activity events (in-memory, capped 50) |

## Connectors

| Command | Does |
|---|---|
| `/connectors` | List connectors + connection status |
| `/connector <name>` | Detail for one (calendar, files, github, notes…) |
| `/connector status` | DB-backed connection status |
| `/connector catalog` | Global dynamic catalog + admission statuses |
| `/connect connector <name>` / `/disconnect connector <name>` | Connect/disconnect (key entry happens on the web form, not in chat) |
| `connect mcp <command>` / `check mcp <command>` | MCP admission parsing |
| `discover mcp <command>` / `inspect mcp <command>` | stdio discovery (initialize + tools/list); persists schemas/risk. Does NOT execute tools |
| `connect app <...>` / `check app <...>` | Dynamic app-candidate admission |

## Doing work

| Command | Does |
|---|---|
| `/codex <prompt>` | ask_code through the codex_cloud connector (needs stored key) |
| `/codex task <description>` | approval-gated submit_task |
| `/github repo <owner/name>` | read_repo context |
| `/github pr <owner/name> <title>` | approval-gated open_pr — turns fenced files from the latest Codex answer into branch + commits + PR. NOT yet live-validated with a real PAT (open item) |
| `/approvals` | List pending approval requests |
| `/approve <id>` (or `approve <id>`) | Confirm and execute a pending request |

## Task capsule (the current-objective record)

`/task` (show) · `/task start <objective>` · `/task scope <scope>` ·
`/task next <action>` · `/task budget <budget>` · `/task blocker <blocker>` ·
`/task unblock` · `/task log <what happened>` · `/task pause` / `resume` /
`stop` / `done` · `/task packet` (bounded handoff packet) ·
`/task packet codex` / `/task packet claude` (agent-targeted packets).

## Projects

Verified phrasing (`runtime.py:~3640-3650`): `create project <name>` (or
`create project <name>: <description>`) · `projects` (list) ·
`project <name>` / `enter project <name>` · `project` (show current).
Connector/note attachment phrasing: check the project command block in
`runtime.py` before quoting it.

## Memory and notes (no slash)

`memory` · `memory search <words>` · `remember preference: <text>` ·
`forget memory <words>` · `notes` · `notes create <title>: <body>` ·
`notes search <words>` · `notes append <id or words>: <body>`

## Lifecycle

`sleep` · `knock out` (mic-closed pause, content preserved — distinct from
sleep) · `quit`.

Re-verify list: `grep -n '"/' server/assistant_api/runtime.py | head -40` and
AGENTS.md "Commands" section.
