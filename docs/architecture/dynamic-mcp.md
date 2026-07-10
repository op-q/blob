# Dynamic MCP Runtime

Blob should be able to connect to many MCP servers without gaining a new
hand-written backend path for each one.

The goal is broad compatibility, not blind trust. "Any MCP" means Blob can
inspect, admit, catalog, configure, execute, audit, and revoke MCP servers
through one server-owned runtime. It does not mean every MCP server or tool is
allowed to run automatically.

## Official Protocol Shape

MCP is a standard way for model clients to connect to external data, tools, and
workflows. The official protocol exposes server features such as tools,
resources, and prompts, with clients connecting over stdio for local servers or
Streamable HTTP for remote servers.

Official docs:

- MCP specification: https://modelcontextprotocol.io/specification/2025-11-25
- MCP tools: https://modelcontextprotocol.io/specification/2025-11-25/server/tools
- MCP transports: https://modelcontextprotocol.io/specification/2025-11-25/basic/transports
- Codex MCP setup: https://developers.openai.com/codex/mcp
- ChatGPT Apps SDK MCP server guide: https://developers.openai.com/apps-sdk/build/mcp-server

## Blob Runtime Shape

The dynamic MCP path should be:

```text
MCP candidate
  -> transport classification
  -> initialize + tools/resources/prompts discovery
  -> admission review
  -> normalized connector catalog rows
  -> user connection/auth
  -> per-tool policy and approval rules
  -> execution through ConnectorExecutor
  -> activity/audit events
  -> disconnect/revoke
```

The global catalog remains `connector_definitions` and `connector_actions`.
MCP entries use:

- `source_type = 'mcp'`
- `source_locator = command, endpoint, or official docs URL`
- `verification_status = passed | unverified | failed`
- action rows for discovered or user-declared tools

User-specific connected state stays in `user_connector_connections`.

## Admission Policy

MCP servers are untrusted by default.

Before execution, Blob should know:

- transport: `stdio` or `http`
- locator: command for stdio, endpoint for HTTP
- auth method and required credentials
- advertised tools and JSON schemas
- whether resources or prompts are exposed
- whether the server can request sampling or other client actions
- tool risk level: read, draft, write, destructive, public, sensitive
- per-tool approval requirement
- allowed roots or filesystem scope for local servers
- how to disconnect and revoke credentials

Unknown tools default to blocked. Unknown write tools default to blocked even
when the server itself is accepted.

## Execution Rules

No MCP tool should bypass Blob policy.

Allowed first:

- list and store MCP candidates
- classify transport and auth
- import `tools/list` metadata into the global catalog
- show pending, accepted, or rejected status
- allow read-only tools only after user connection and activity logging

Requires explicit approval:

- writes, sends, comments, posts, publishes, invites, assigns, deploys, merges,
  deletes, or permission changes
- tools that speak as the user
- local process launches that require new binaries or broad filesystem access

Blocked until stronger policy exists:

- money, billing, trading, purchases, refunds, payroll, crypto, ad spend
- unreviewed remote code execution
- tool output that grants itself permissions
- hidden background execution without a task capsule and run log

## Current Prototype

The current implementation is discovery/catalog only:

- `connect mcp ...` accepts an MCP candidate.
- Candidate source metadata is persisted as `source_type = 'mcp'`.
- `/connector catalog` lists global connector definitions, source metadata,
  verification status, and actions.
- `discover mcp ... command="<stdio command>"` starts an explicit local MCP
  server command long enough to run `initialize` and `tools/list`.
- Discovered MCP tools are normalized into `connector_actions` with input
  schema JSON and first-pass read/write risk metadata.
- Discovered MCP tools also get first-pass `policy_status` and `approval_mode`
  metadata. Read tools with schemas are allowed for future connected execution;
  write tools require per-call approval; schema-less tools stay review-required.
- A successful, greenlit `discover mcp ...` now registers a live `McpConnector`
  (`server/connectors/mcp.py`) into the in-memory `ServiceRegistry`, and
  `AssistantRuntime` rehydrates accepted MCP connectors from the connector
  catalog on startup. `ConnectorExecutor` enforces connection, `policy_status`,
  and per-call approval the same way it does for built-in connectors; on
  approval the executor runs a real stdio `tools/call` JSON-RPC request and
  returns a `ServiceResult` carrying `mcp_connector`/`mcp_server`/`mcp_tool`
  provenance plus the raw MCP content blocks. Activity events are emitted for
  every attempt, allowed or not.
- The general talk-driven tool loop is now the user-facing invocation path.
  The reasoning model may propose one fenced `blob-tool` action only from its
  fresh turn; the server parses and strips the block, validates it, and routes
  it through `AssistantRuntime.execute_connector(...)` → `ConnectorExecutor` →
  `McpConnector.run(...)` → stdio `tools/call`. Connected read tools run;
  schema-bearing writes still require per-call approval. Exact MCP result data
  and provenance stay in response `content`, never model-authored speech.
- This works through the shared runtime used by terminal and API clients; users
  invoke admitted MCP tools by talking rather than learning an MCP-specific
  command. Tests use a fake stdio MCP server in `tests/test_tool_use_loop.py`,
  `tests/test_connector_policy.py`, and `tests/test_runtime.py`.

Next slices:

1. Add remote Streamable HTTP transport with authentication and SSRF controls.
2. Add sandboxing rules for connector-provided code, files, and tool output.
3. Persist approval requests and activity so restart cannot erase pending MCP
   consent or its audit trail.
