---
name: blob-connector-authoring
description: >
  Load when adding, changing, or wiring a connector (external service/tool)
  in the Blob server: new ServiceConnector, new action, approval/risk
  settings, seed.sql catalog rows, service docs, MCP admission/discovery,
  natural-language intent routing to a connector, or credential storage.
  Triggers: "add a connector", "new service", "ServiceConnector",
  "ConnectorExecutor", "requires_approval", "seed.sql", "connect flow",
  "MCP server", "GitHub connector", "codex_cloud", "web connect form".
---

# Blob Connector Authoring

The most common extension task in this repo, end to end. Verified 2026-07-03.

**Jargon:** "connector" = an external service adapter implementing the
`ServiceConnector` protocol; "action" = one named operation on it; "internal
service" = keyless/Blob-owned connector that skips the connect requirement;
"catalog" = the global `connector_definitions`/`connector_actions` tables.

## When NOT to use this skill

- Policy gate design rationale → `blob-architecture-contract`
- Whether the change is allowed at all → `blob-change-control`
- A connector misbehaving in production → `blob-debugging-playbook`

## Ground rules (gate everything below)

- **Service doc FIRST.** Before a real connector executes, write
  `docs/services/<name>.md` in the shape required by
  `docs/rules/SERVICE_DOCS.md` (Last checked date, official docs links, env
  var NAMES, boundaries, security rules, failure modes, validation steps,
  status). Known gap as of 2026-07-03: `codex_cloud` and `weather` execute
  without service docs — do not widen this gap; close it if you touch them.
- **All execution routes through `ConnectorExecutor`** — never call a
  connector from conversation code (`AGENTS.md` Coding Rules).
- **Opt-in:** never use a user-owned service until the user clicked Connect
  and the server recorded it. Writes need approval; money-movement categories
  are blocked outright (`docs/product/connector-ground-rules.md`).
- **Credentials never pass through chat.** Keys enter via the server-owned
  mobile connect prompt (metadata from `GET /v1/connectors`, POSTs to
  `/v1/connectors/{name}/connect` on the user's own server) or terminal
  `/connect`. The web connect form (`?connect=`) was removed 2026-07-08 —
  mobile is the only key-entry UI.

## Add-a-connector runbook

Reference implementation: `server/connectors/github.py` (the newest full one:
read + approval-gated write, credential injection, honest failure).

1. **Define the connector** in `server/connectors/<name>.py`:
   implement the `ServiceConnector` protocol (`server/connectors/services.py`):
   `name`, `actions` (tuple of `ServiceAction` with `requires_approval`,
   `risk_level`; write-ish actions MUST set `requires_approval=True`), and
   `run(request) -> ServiceResult`. Never fabricate success — return the real
   API outcome or a failed `ServiceResult` (GitHub's `open_pr` "never claims
   success without the API response", save row 2026-07-02).
2. **Register it** in `default_connectors()` (`server/connectors/builtin.py`).
3. **Update the registry pin test** — `tests/server/test_platform_structure.py`
   pins the sorted connector name list (8 names as of 2026-07-03); it fails by
   design until you add yours. **Run it explicitly** —
   `.venv/bin/python -m unittest tests.server.test_platform_structure` — the
   normal `discover -s tests` run skips this directory (no `__init__.py`).
4. **Keyless/Blob-owned?** Add the name to
   `ConnectorPolicyGate.internal_services` (`server/connectors/execution.py:74`)
   so it skips the connect requirement (current members: elevenlabs, notes,
   weather). Otherwise it requires a recorded connection.
5. **Credentials:** stored encrypted (Fernet + PBKDF2 per-credential salt,
   `server/auth/encryption.py`); injected at execution time by the runtime
   (`_inject_credentials`), NOT read from env inside the connector (GitHub
   pattern). If a connector is only meaningful with a stored key, add it to
   `_CONNECTORS_REQUIRING_STORED_CREDENTIALS` (`runtime.py:3763`).
6. **Catalog rows:** add the connector + actions to `supabase/seed.sql`
   (auth_type, per-action `requires_approval`) and keep the SQLite-seeded
   catalog conceptually aligned (`server/storage/bootstrap.py` seeds from the
   registry).
7. **Connect prompt metadata:** if users connect it with a key, the mobile
   connect prompt renders server-owned metadata — make sure
   `auth_type_for_runtime_connector` maps it correctly and add a "get your
   key" link to `_CONNECTOR_KEY_URLS` (`connector_key_url`, `runtime.py`).
   No client-side catalog mirror exists anymore (web form removed 2026-07-08).
8. **Grounding:** the model learns about connectors from
   `connector_grounding_lines()` automatically (it reads the catalog), but
   check for connector-specific hard rules there (e.g. "codex is coding ONLY")
   if your connector could be confused with another's domain.
9. **Natural-language intent (optional, deliberate):** deterministic intent
   handlers live in `runtime.py` (`respond_to_connect_intent`,
   `respond_to_codex_intent` `:1964`, `respond_to_github_pr_intent` `:1922`,
   `respond_to_weather_intent` `:2005`). Keep detectors NARROW — the codex
   detector deliberately lets "what to do in codex" reach the model. Respect
   pipeline order (see `blob-architecture-contract`): capture-states run
   before connect-intent so multi-turn flows aren't hijacked.
10. **Tests:** connector unit tests with a fake transport/opener (pattern:
    `tests/test_github_connector.py` — 17 tests; also
    `test_web_search_connector.py`, `test_elevenlabs_connector.py`), plus
    runtime-level tests for any intent routing. See `blob-validation-and-qa`
    patterns.md.
11. **Service doc, checklist, save-file row** per `blob-change-control`.

## Approval and policy semantics (what your action metadata means)

Evaluated in this order by `ConnectorPolicyGate.evaluate`
(`execution.py:76`): not-found → connection-required → action-not-found →
`policy_status != "allowed"` → approval-required → allowed.

- `requires_approval=True` or `approval_mode="per_call"` → execution returns
  an `ApprovalRequest`; the user confirms with `/approve <id>`; the runtime
  re-dispatches with `approved=True`. Approvals are in-memory (restart loses
  them — known weak point).
- `policy_status` (`allowed`/`blocked`/`review_required`) is durable catalog
  state — MCP-discovered tools with no input schema are auto-set
  `review_required`; write-marker keywords auto-set per-call approval
  (`server/connectors/mcp.py`).

## MCP connectors (dynamic source)

Flow: `connect mcp <cmd>` (admission parsing) → `discover mcp <cmd>` (stdio
JSON-RPC `initialize` + `tools/list`; schemas/risk persisted to the catalog) →
on greenlight the runtime registers a live `McpConnector` and rehydrates
accepted ones at startup. Execution goes through the same
executor/policy/approval path. **Open as of 2026-07-03:** no user-facing
command triggers an MCP `tools/call` outside tests (checklist M9). Admission
rules: `docs/architecture/dynamic-mcp.md` (untrusted by default, unknown
writes blocked, output can't grant itself permissions).

## Connect-flow traps (all burned us once)

- New connect-style HTTP routes: type params as `Request` (module-level
  import) — see failure-log.md #2 in `blob-debugging-playbook`.
- `BLOB_ENCRYPTION_KEY` must be loaded (bootstrap `load_dotenv`) or key
  storage fails; the runtime now errors loudly rather than faking "connected".
- Connector definition status must be `available`/`accepted` before connect
  is allowed (`respond_to_connector_connection_change`).
- User-facing speech should say "Codex"/"ChatGPT", not internal ids like
  `codex_cloud` (save row 2026-07-02) — internal ids stay in API fields.

## Provenance and maintenance

- Protocol shape: `grep -n "class ServiceConnector\|class ServiceAction" server/connectors/services.py`
- Registry members: `grep -n "Connector(" server/connectors/builtin.py`
- Pin test: `grep -n "codex_cloud" tests/server/test_platform_structure.py`
- internal_services: `grep -n "internal_services" server/connectors/execution.py`
- Service-doc gap: `ls docs/services/` vs registry names
- Seed rows: `grep -n "connector_definitions" supabase/seed.sql | head -3`

Run everything from the repo root.
