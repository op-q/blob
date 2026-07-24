# Local CLI Workers

Last checked: 2026-07-20

These are delegated workers, not connectors and not Blob's reasoning brain.
They follow the service-doc shape because they execute real external CLI
products on the user's machine.

## Official Docs

- Codex CLI: https://developers.openai.com/codex/cli
- Codex authentication: https://developers.openai.com/codex/auth
- Codex sandboxing: https://developers.openai.com/codex/agent-approvals-security
- Claude Code quickstart: https://code.claude.com/docs/en/quickstart
- Claude Code authentication: https://code.claude.com/docs/en/authentication
- Claude Code non-interactive mode: https://code.claude.com/docs/en/headless
- Claude Code permissions: https://code.claude.com/docs/en/permissions
- Ollama CLI: https://docs.ollama.com/cli

## Env Vars

- `BLOB_ALLOWED_ROOTS`: comma-separated absolute roots approved for worker
  admission; empty fails closed.
- `BLOB_DEFAULT_WORKER`: `codex`, `claude`, or `ollama`.
- `BLOB_DEFAULT_WORKER_MODE`: default `inspect`; command invocations still name
  their actual mode explicitly.
- `BLOB_REQUIRE_APPROVAL_FOR_WRITES`: defaults true.
- `BLOB_REQUIRE_APPROVAL_FOR_EXECUTION`: defaults true.
- `BLOB_WORKER_TIMEOUT_SECONDS`: per-run timeout, default 1800.
- `BLOB_WORKER_OUTPUT_LIMIT`: persisted stdout/stderr bound, default 50000.
- `BLOB_CODEX_COMMAND`: Codex executable/approved wrapper, default `codex`.
- `BLOB_CLAUDE_COMMAND`: Claude executable/approved wrapper, default `claude`.
- `BLOB_CLAUDE_MAX_TURNS`: non-interactive turn bound, default 12.
- `BLOB_OLLAMA_WORKER_COMMAND`: optional trusted inspect wrapper.
- `BLOB_OLLAMA_WORKER_MODEL`: optional model used by `ollama run`.

CLI authentication variables and tokens remain owned by their CLIs. Blob does
not copy them into SQLite or its connector credential store.

## Boundaries

- Blob owns root admission, access mode, approval, timeout, worker selection,
  run status, evidence hygiene, persistence, and the user-facing response.
- Codex CLI owns its authenticated model session and OS-enforced sandbox.
- Claude Code owns its authenticated model session and tool permission engine.
- Ollama owns local model inference. Plain output is inspect evidence only and
  never proof of file edits.

## Security Rules

- Commands use argument arrays and `shell=False`.
- Empty roots, relative paths, symlink escapes, broad system roots, entire-home
  roots, and known credential/config directories are rejected.
- Workspaces containing symlinks that resolve outside the approved directory
  are blocked before authentication probing or worker start.
- Inspect starts without write approval but detected writes fail the run.
- Edit requires explicit approval and an approved directory that is itself the
  root of a clean Git tree.
- Execute requires approval and remains disabled until a narrow allowlisted
  workflow exists.
- Codex uses `--ask-for-approval never` inside a server-chosen `read-only` or
  `workspace-write` sandbox so a non-interactive child cannot widen access.
- Claude uses strict empty MCP config, no Chrome, no session persistence, no
  slash-command plugins, and an explicit tool set. Inspect uses `plan`; edit
  uses `acceptEdits` without Bash.
- No worker may commit, push, merge, create branches, change Git HEAD, or act
  outside the approved working directory.
- Auth status output is discarded. Inherited environment and tokens are never
  persisted. Secret-bearing environment variables and auth-agent sockets are
  removed from subprocesses; captured output is redacted and truncated, then
  redacted again at persistence.

Provider sandboxes are not a hardened container boundary. Both CLIs must read
their own authentication state, so workers should only run trusted local tasks
and repositories until the OS-isolation phase lands.

## Failure Modes

- No approved roots: all requests return `blocked`.
- CLI missing: `unavailable` with the executable name.
- CLI installed but not authenticated: `unavailable`; use the CLI's own login
  command, then re-run `/workers`.
- Timeout: `timed_out` with partial redacted output when available.
- Non-zero process exit: `failed`, never completed.
- Inspect changed files, changed files outside the working directory, or Git
  HEAD moved: `failed` with recorded evidence. Blob does not auto-revert.
- Dirty or non-Git edit directory: `blocked` before delegation.
- Ollama edit/execute: `blocked`; a model answer is not a patch mechanism.

## Validation

```bash
codex login status
claude auth status --text
ollama list
python3 -m server.assistant_api.doctor
python3 -m unittest tests.test_workers tests.test_worker_commands -v
```

Inside Blob:

```text
/workers
/worker codex inspect /absolute/repo explain the architecture
/worker claude inspect /absolute/repo review the design
/worker codex edit /absolute/repo implement the approved task
/worker runs
```

The edit command must return an approval request before the CLI starts. A path
outside `BLOB_ALLOWED_ROOTS` must return blocked without invoking a worker.

## Status

- Codex inspect/edit: implemented with real local CLI execution.
- Claude inspect/edit: implemented with real headless JSON execution.
- Ollama inspect: implemented when a model or wrapper is configured.
- Execute: intentionally blocked pending named allowlisted workflows.
- Runs: stored durably in local SQLite and readable in conversation.
