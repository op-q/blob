# Dynamic Connector Runtime

Blob should not grow one hand-written backend API for every outside service.
The server should grow one trustworthy connector runtime that can admit,
configure, execute, audit, and revoke many kinds of tools.

Service-specific code is allowed only when it protects a real boundary, such as
OAuth, token refresh, payload normalization, or a safety rule the generic runner
cannot infer. The default direction is dynamic discovery plus server-owned
policy.

## Target Shape

Blob's connector path should be:

```text
candidate source
  -> discovery
  -> admission review
  -> connection/auth setup
  -> normalized tool catalog
  -> server policy and approval rules
  -> execution runner
  -> activity/audit events
```

The reasoning model may suggest that a tool could help. It must not directly
install, connect, execute, or approve a tool. The server owns every step above.

## Connector Sources

Blob should support multiple connector source types behind one registry:

- Built-in: small local Blob-owned tools, such as Notes and Memory.
- MCP: local or remote MCP servers that expose tool schemas.
- OpenAPI or discovery docs: services that publish machine-readable API specs.
- Thin adapters: narrow code adapters for auth, pagination, or response shaping
  when a service cannot be safely used from a generic spec alone.

The global available connector catalog lives in `connector_definitions` and
`connector_actions`. Those tables say which connectors exist, whether each is
pending, accepted, rejected, or otherwise available, and what actions Blob knows
about. Source type, source locator, verification status, status message, action
risk, and action schema live on those same global catalog rows until a separate
table earns its keep.

User-specific connection state belongs in `user_connector_connections`. That
table says whether a particular user has connected an available connector. It
must not become the global catalog, and the global catalog must not imply that
any user has granted access.

Runtime code should ask the registry/catalog what actions exist instead of
importing a service-specific module for normal tool routing.

MCP-specific details live in `dynamic-mcp.md`. The short version: MCP is a
source type for the same connector catalog, not a separate privilege lane.

## Admission Rules

Dynamic does not mean automatic trust.

Before a connector can execute, the server should record:

- who requested it
- where the tool catalog came from
- what scopes or credentials it needs
- which actions are read, draft, write, destructive, public, or sensitive
- which actions require approval every time
- whether tool output can influence later actions
- how the connector can be disconnected and revoked

Unknown write actions default to blocked. Unknown read actions default to
connection-required and activity-logged. Money, legal, medical, security-admin,
and irreversible destructive categories stay blocked until stronger policy
exists.

## Calendar Direction

Google Calendar should not become a permanent hand-written API island.

For the current prototype, Calendar can use a small adapter to prove OAuth,
approval requests, and activity events. The durable direction is one of:

- MCP-first: connect to an approved Google Calendar MCP server and import its
  exposed tool catalog.
- Discovery-first: import Google's machine-readable Calendar API description,
  normalize actions such as list/create/update/delete, then apply Blob's policy.
- Hybrid: use generic discovery for actions, with a small Google auth adapter
  for OAuth, refresh, revoke, and selected-calendar scoping.

In all cases, Calendar writes remain approved writes, Calendar reads remain
connected-account reads, and Blob must be able to explain what connector source
produced the action.

## Setup Autonomy

Blob may help set up a connector, but setup is also policy-governed.

Allowed early behavior:

- inspect a documented connector candidate
- summarize required scopes and risks
- create a pending connector proposal
- ask the user to approve installation or connection
- open a local OAuth flow after explicit connect intent

Blocked early behavior:

- silently installing unknown code
- granting scopes without user consent
- running unreviewed remote tools
- storing plaintext long-lived secrets for production use
- allowing tool output to grant itself more permissions

The long-term goal is that the user can say "connect my calendar" and Blob can
discover the best available connector path, explain the scopes, request the
minimum required approval, complete the setup, and then use the connector
through the same executor as every other tool.
