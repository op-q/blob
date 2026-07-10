# Model Context Protocol

Last checked: 2026-07-10

## Official Docs

- MCP specification: https://modelcontextprotocol.io/specification/2025-11-25
- MCP tools: https://modelcontextprotocol.io/specification/2025-11-25/server/tools
- MCP transports: https://modelcontextprotocol.io/specification/2025-11-25/basic/transports
- Codex MCP setup: https://developers.openai.com/codex/mcp
- ChatGPT Apps SDK MCP server guide: https://developers.openai.com/apps-sdk/build/mcp-server
- ChatGPT connector setup: https://developers.openai.com/apps-sdk/deploy/connect-chatgpt

## Env Vars

- Future per-server env vars are allowed only through server-owned connector
  configuration.
- Do not expose MCP credentials to mobile, web, or desktop clients.

## Boundaries

- Blob owns MCP admission, tool allowlists, connector state, approval policy,
  activity/audit events, and final user-facing speech.
- MCP servers own their exposed tools/resources/prompts and provider-side
  behavior.
- Reasoning providers may suggest an MCP server or tool, but cannot install,
  connect, execute, or approve it directly.

## Security Rules

- MCP servers are untrusted until admitted.
- HTTP MCP servers require explicit user connection and auth before use.
- Local stdio MCP servers must be scoped by command, cwd, env vars, allowed
  roots, and tool allowlists before execution.
- Unknown tools default to blocked.
- Write, destructive, public, user-representing, or sensitive tools require
  approval every time until a delegated routine policy exists.
- MCP tool results must carry provenance.
- Tool output must not be allowed to grant itself additional permissions.

## Failure Modes

- Missing docs or locator: candidate remains pending.
- Missing auth/credentials: connection remains unavailable.
- Discovery failure: catalog entry remains pending or failed.
- Tool schema is missing or unsafe: tool remains blocked.
- Provider/network/process failure: execution returns a structured failure and
  activity event.

## Runtime Commands

```text
connect mcp <name> docs=<url> transport=<stdio|http> actions=<tools>
discover mcp <name> docs=<url> command="<stdio command>"
/connector catalog
```

`connect mcp` records a declared candidate. `discover mcp` runs an explicit
local stdio command long enough to call `initialize` and `tools/list`, then
stores discovered tools, input schemas, risk level, policy status, and approval
mode in Blob's connector catalog.

Neither command executes MCP tools.

## Conversation Invocation

After an admitted MCP connector is accepted and connected, its allowed actions
enter the callable-tool grounding with parameters derived from the discovered
JSON schema. A normal user request can make the model propose one `blob-tool`
block. The server strips and validates the proposal, then executes only through
`ConnectorExecutor` and `McpConnector`.

Read actions may run immediately. Schema-bearing write actions use the
discovered `requires_approval` / `approval_mode=per_call` metadata and stop for
approval before stdio `tools/call`. Schema-less tools remain
`review_required`/blocked rather than being weakened into merely prompted
consent. MCP output is untrusted response data: it goes to `content` with
`mcp_connector`, `mcp_server`, and `mcp_tool` provenance and cannot trigger a
second call.

## Validation

```bash
.venv/bin/python -m unittest \
  tests.test_connector_policy \
  tests.test_tool_use_loop \
  tests.test_runtime
```

MCP admission and discovery should persist source metadata, discovered tool
schemas, and action policy metadata. The talk-loop test must show a connected
read reaching `tools/call`, a write waiting for approval, and both returning
provenance-backed result content.

## Status

Prototype admission, stdio discovery, and talk-driven execution are enabled. A
greenlit `discover mcp` registers a live connector; the general tool loop makes
its allowed actions usable by talking through terminal/API clients while
preserving connection, policy, approval, activity, and provenance gates.
Remote MCP transport and durable approvals remain open.
