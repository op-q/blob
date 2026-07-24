# Local Private Operator

Last checked: 2026-07-20

Blob's default posture is a private personal operator on one machine. The local
path uses SQLite, one local user, a localhost API binding, explicit filesystem
roots, and approval-gated workers. The same server also supports the mobile
cloud `hosted` profile and an owner-token `self_hosted` profile. Their identity,
storage, billing, and continuity boundaries are defined in
`docs/architecture/deployment-profiles.md`.

## Four Boundaries

- **Brain:** a replaceable `ReasoningProvider` that proposes Blob's speech.
  Supported selectors are offline, Ollama, OpenAI, and Anthropic. The provider
  does not own identity, memory, tools, permissions, or final responses.
- **Worker:** a local CLI process given one bounded task, one approved working
  directory, one access mode, and a timeout. It returns process evidence and
  never becomes Blob's identity or brain.
- **Connector/tool:** a concrete external service action routed through
  `ConnectorExecutor` and its service policy.
- **Runtime:** Blob itself. It owns conversation state, memory, projects,
  permissions, approvals, worker selection, activity history, and the final
  response contract.

The worker boundary lives under `server/workers/`. Runtime sees one injected
`WorkerCommandHandler`; provider-specific argument construction, availability,
path checks, output hygiene, and run evidence stay outside the large runtime
module.

## Local Configuration

`BLOB_MODE` defaults to `local`. Local mode does not attach Supabase terminal
auth even when hosted variables happen to exist. `hosted` preserves the
Supabase/Postgres identity and entitlement path. `self_hosted` uses SQLite and
a required `BLOB_SELF_HOSTED_TOKEN`; it does not attach Supabase or billing.

`BLOB_ALLOWED_ROOTS` is the worker admission boundary. Empty means no worker
path is approved. Configured roots and requested paths must be absolute; Blob
resolves symlinks before containment checks. Blob rejects `/`, broad system
roots, the entire home directory, and credential/configuration trees such as
`.ssh`, `.config`, `.local/share`, `.aws`, `.gnupg`, and `.kube`.

This first slice is not a hardened container boundary. It combines server-side
path admission, a single working root, provider CLI sandbox/permission modes,
restricted Claude tools, clean-tree/edit checks, before/after file evidence,
escaping-symlink rejection, a scrubbed subprocess environment, and a Git-HEAD
guard. The CLI process still needs access to its own normal machine
authentication files through its home directory, and the provider's sandbox
remains responsible for isolating model-driven reads and commands. API keys,
tokens, database URLs, proxy credentials, and auth-agent sockets are removed
from the child environment. Do not run untrusted prompts or untrusted
repositories as workers. Stronger OS isolation is a later phase.

## Access Modes

- `inspect`: no write approval. Codex uses `read-only`; Claude uses `plan` with
  read/search tools; Ollama is supported only here. Any detected file change
  turns the run into a failure.
- `edit`: explicit approval by default. The directory must be inside an
  approved root and must be the root of a clean Git working tree. Codex uses
  `workspace-write`; Claude uses `acceptEdits` with read/edit tools and no Bash.
  Blob records changed files and rejects Git-HEAD movement. Workers never
  commit, push, merge, or create branches.
- `execute`: explicit approval is collected, but execution currently fails
  closed. No generic natural-language command allowlist is safe enough yet.
  A future phase may add named, narrowly constructed workflows.

Approval is server-owned. A worker edit/execute request creates a pending
worker approval and states the worker, access, directory, task, and timeout.
Only `/approve <id>` starts it. Worker approvals are not connector
`ServiceRequest`s even though both use the same conversational approval entry.

## Process And Evidence

Subprocesses always receive argument arrays with `shell=False`. Each run has a
bounded timeout and captures exit code, stdout, stderr, timestamps, changed
files, and a safe command display where the task prompt is replaced by
`<task>`. Missing executables, missing authentication, timeouts, non-zero exits,
read-only violations, outside-directory changes, and Git-HEAD changes have
distinct truthful statuses.

Common credential/token patterns are redacted and output is bounded before it
is returned or stored. Blob never stores the inherited environment, Codex
login tokens, Claude credentials, or auth-probe output. The repository applies
redaction and truncation again at persistence time as a defense-in-depth check.

## Persistence

The existing `worker_definitions` and `worker_jobs` tables are used in both
SQLite and the original Supabase migration. `worker_jobs.input_json` stores the
bounded request; `result_json` stores the evidence, validation field, and safe
error detail. `/worker runs` and `/worker run <id>` are the conversation-first
activity surface. No worker dashboard or CRUD screen is added.

## Brain Selection

`BLOB_BRAIN_PROVIDER` supports `offline`, `ollama`, `openai`, and `anthropic`.
When set, missing required configuration is a startup error and Blob never
silently selects another paid provider. When unset, compatibility order is
Ollama, OpenAI, Anthropic, then offline.

`/brain` and `/brain status` report both the active provider and configured
selection. `/brain <provider>` does not mutate process configuration; it gives
the exact env change and says a restart is required.

## Deferred Work

- durable background execution, cancellation, retries, and restart recovery
- approval expiry, cancellation, and replay protection
- hardened OS/container isolation with separately mediated CLI credentials
- named execute workflows and validation profiles
- budget/rate controls and scheduled worker dispatch
- precise natural-language worker routing
