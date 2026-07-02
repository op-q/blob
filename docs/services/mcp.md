# Model Context Protocol

Last checked: 2026-06-26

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

## Validation

```bash
python3 -m unittest tests.test_connector_policy tests.test_runtime
```

MCP admission and discovery should persist source metadata, discovered tool
schemas, and action policy metadata, but must not execute any MCP tools.

## Status

Prototype admission and stdio discovery are enabled. A greenlit `discover mcp`
now registers a live connector, and `ConnectorExecutor` can run stdio
`tools/call` for connected, allowed actions with per-call approval and
provenance. There is no user-facing command yet to trigger an MCP tool call;
it is only reachable through `AssistantRuntime.execute_connector(...)`.
