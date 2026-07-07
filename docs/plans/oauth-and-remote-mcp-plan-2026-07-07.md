# Hard Services Plan: Calendar OAuth + Remote MCP Transports

Status: proposed
Created by: Claude Fable plan session, 2026-07-07
Last updated: 2026-07-07

Read `AGENTS.md`, `docs/saves/current-handoff.md`,
`docs/product/connector-ground-rules.md`, `docs/architecture/dynamic-mcp.md`,
and `docs/services/google-calendar.md` (if present) before working this
plan. Work on `dev` only; never push; owner commits. Update checkboxes as
work lands.

Two hardest service problems, one plan (they share the credential and
admission spine). Part A can land without Part B and vice versa.

## Progress Checkpoint

- [ ] A1: OAuth token storage + refresh in the credential spine.
- [ ] A2: device-friendly OAuth connect flow (mobile-first, no fake forms).
- [ ] A3: Calendar first real actions (read first, write approval-gated).
- [ ] B1: remote MCP transport (Streamable HTTP) discovery.
- [ ] B2: remote MCP execution + credential handling.
- [ ] B3: remote-specific safety (SSRF, injection, quotas).

## Context (verified against source 2026-07-07)

**Calendar/OAuth:** the calendar connector is a prototype scaffold;
`auth_type_for_runtime_connector` maps it `oauth`; the mobile card shows
truthful "not self-serve yet" copy (landed Phase 1a). A
`GOOGLE_CALENDAR_ACCESS_TOKEN` env var exists as a dev-only hack (config
catalog). Small Goal 5 gated OAuth on connector status/approvals/activity
being honest — those preconditions have since landed. The credential spine
(encrypted per-credential storage with PBKDF2 + salt, migrations 0009/0010)
stores API keys today; it has no concept of refresh tokens or expiry.

**Remote MCP:** stdio-only end to end. The `connect mcp` help already
advertises `transport=<stdio|http>` (runtime.py ~L4164) but discovery and
execution only speak stdio on the server host (`server/connectors/mcp.py`);
admission via `POST /v1/connectors/mcp/admit` normalizes candidates either
way. So the contract EXPECTS http; the implementation doesn't exist —
a truthfulness gap waiting to bite ("connect mcp ... transport=http"
admits a candidate that can never execute).

Why these are hard: OAuth on a mobile-first, server-owned product means
redirect handling, token refresh, revocation, and multi-provider quirks —
with the server as the only credential holder. Remote MCP means Blob's
server makes outbound calls to arbitrary user-supplied URLs — SSRF,
auth-header handling, and prompt-injection surface, under the same
admission/policy regime as stdio.

## Part A — Calendar OAuth (the first real OAuth connector)

### A1 — Token storage + refresh in the credential spine

- [ ] Extend connector credentials to hold a structured OAuth grant:
  `access_token`, `refresh_token`, `expires_at`, `scopes`,
  `token_endpoint`, all encrypted with the existing PBKDF2+salt scheme
  (new columns via `ensure_column` + Supabase migration, next free number —
  see the numbering note in the autopilot plan).
- [ ] A `TokenRefresher` in the connector layer: executor asks for a valid
  token; expired → refresh via `token_endpoint` (server-side, stdlib
  urllib per house style); refresh failure → connection flips to
  `needs_reauth` and Blob says so truthfully (never a silent dead
  connector).
- [ ] Revocation/disconnect deletes tokens (existing disconnect path).

**Files:** `server/storage/database.py`, `repositories.py`,
`supabase/migrations/`, `server/connectors/execution.py` or a new
`server/connectors/oauth.py`, `tests/test_oauth_tokens.py` (fake token
endpoint).
**Acceptance:** fake-endpoint tests: valid → passthrough; expired →
refreshed + stored; refresh fails → `needs_reauth` state + truthful reply.

### A2 — Device-friendly connect flow (no fake forms)

- [ ] Decision point (owner): Google OAuth on a phone against a LAN server
  has two honest shapes —
  1. **Loopback/redirect flow**: server exposes
     `GET /v1/connectors/{name}/oauth/start` (returns the provider auth
     URL with a server-owned `state`) and `GET /v1/connectors/oauth/callback`
     (exchanges code, stores grant). Mobile opens the URL in the system
     browser; callback hits the server directly. Requires the server to be
     reachable from the phone's browser (LAN or hosted) and the redirect
     URI registered in the owner's Google Cloud project (owner step).
  2. **Manual-code fallback**: the card shows the auth URL + a paste field
     for the code (ugly but works everywhere; still no credential in chat —
     the code goes straight to the server route).
  Proposed: build 1 with 2 as fallback; both are server-owned; the mobile
  `ConnectPrompt` oauth mode replaces "not self-serve yet" with the real
  flow ONLY when the server reports the flow is configured
  (client credentials present).
- [ ] `GET /v1/connectors` rows gain `oauth_ready: bool` so the card stays
  truthful when the owner has not configured client credentials.
- [ ] Owner-gated prerequisites documented in `docs/services/`:
  Google Cloud project, OAuth client id/secret (server env, never client),
  consent screen, redirect URIs.

**Files:** `server/assistant_api/http.py`, `server/connectors/oauth.py`,
`apps/mobile/.../ConnectPrompt.tsx`, `blobApi.ts`, `useBlobSession.ts`,
`.env.example` (`GOOGLE_OAUTH_CLIENT_ID`/`_SECRET`), service doc,
`tests/test_http_api.py`.
**Risks:** `state` forgery (server-generated, single-use, expiring);
callback on LAN http (fine for LAN dev, hosted must be https — note in
deploy doc); never log tokens (chat-log redaction already covers otp/verify
— extend the redaction list).
**Acceptance:** with a fake provider (test double for Google), the full
start→callback→stored-grant→status `connected` path passes; mobile card
renders the real flow only when `oauth_ready`.

### A3 — Calendar first real actions

- [ ] Replace the scaffold with real Google Calendar actions through
  `ConnectorExecutor`: `list_events` (read, next 7 days) and
  `create_event` (write, per-call approval per connector ground rules).
- [ ] Results follow the speech/content split (event lists in `content`).
- [ ] Natural phrases route deterministically ("what's on my calendar
  tomorrow") only when connected; otherwise the truthful connect step.
- [ ] Service doc updated BEFORE enabling (change-control rule); seed.sql
  row updated (hosted push owner-gated).

**Acceptance:** fake-API tests green; live proof owner-watched (their real
Google account) before the checklist box checks.

## Part B — Remote MCP (Streamable HTTP)

### B1 — Remote discovery

- [ ] Implement MCP Streamable HTTP client transport in
  `server/connectors/mcp.py` alongside stdio: `initialize` + `tools/list`
  against a user-supplied URL (verify against the current MCP spec revision
  at implementation time — the transport story moved from SSE to Streamable
  HTTP in 2025; support `Mcp-Session-Id` headers).
- [ ] Admission parity: the same candidate → evaluate → persist path;
  transport recorded on the catalog row; the `transport=http` help text
  stops being a lie.
- [ ] Fix the existing truthfulness gap in the SAME change: until B2 lands,
  an http-transport candidate that passes admission gets an honest
  "discovered, execution for remote servers lands next" status — never a
  runnable-looking row that cannot run.

**Files:** `server/connectors/mcp.py`, `server/connectors/policy.py`,
`tests/test_mcp_remote.py` (fake HTTP MCP server via socketserver/asyncio
test double — no real network).
**Acceptance:** fake remote server discovers tools with schemas/risk
classification identical in shape to stdio discovery.

### B2 — Remote execution + credentials

- [ ] `tools/call` over the HTTP transport through the SAME `McpConnector`
  → `ConnectorExecutor` spine (policy status, per-call approvals, activity
  rows unchanged).
- [ ] Remote-server auth: optional bearer/header credential stored via the
  EXISTING encrypted credential path, entered through the mobile MCP card
  (extend `POST /v1/connectors/mcp/admit` fields; never chat).
- [ ] Timeouts + response-size caps (env, class experimental) so a hostile
  server can't hang a turn or flood memory.
- [ ] Remote calls default to no cache, use stable server-owned error codes,
  and record attempts/activity before returning to the user so failures are
  diagnosable instead of disappearing inside the model turn.

**Acceptance:** fake remote server: approved tool executes with approval in
between; bearer header sent only over https URLs (or explicitly-flagged
local http); oversize/slow responses fail truthfully.

### B3 — Remote-specific safety

- [ ] SSRF guard: admission rejects URLs resolving to private/loopback/
  link-local ranges unless env `BLOB_MCP_ALLOW_LOCAL=1` (dev default off in
  hosted mode); re-resolve at call time (DNS rebinding).
- [ ] Injection posture: tool descriptions/results from remote servers are
  DATA — they render in `content`, never get concatenated into system
  prompts beyond the existing grounding shapes, and never alter policy
  (aligns with the self-building-connectors plan's invariants).
- [ ] Per-connector call quotas (simple daily cap, env) as a blast-radius
  limit for hosted mode.
- [ ] Per-IP and per-user connection/call rate limits for remote discovery and
  execution. Start in-process for local single-server mode; move to Redis or a
  platform limiter before multi-instance hosted traffic.

**Acceptance:** unit tests for each guard; a planted "malicious" fake
server (huge payload, private-IP redirect, injection-styled description)
fails safely with truthful errors.

## Owner decisions needed

- [ ] A2 flow shape sign-off (loopback+fallback proposed) and the Google
  Cloud owner steps (client id/secret, consent screen).
- [ ] Whether remote MCP ships before or after the self-building-connectors
  Phase 0 execution surface (they touch the same files; proposed order:
  Phase 0 first, it is tiny).
- [ ] Hosted defaults for `BLOB_MCP_ALLOW_LOCAL` (proposed: off) and call
  quotas.

## Kickoff prompt for a fresh agent

```text
Read AGENTS.md, docs/saves/current-handoff.md,
docs/product/connector-ground-rules.md, docs/architecture/dynamic-mcp.md,
and docs/plans/oauth-and-remote-mcp-plan-2026-07-07.md. Work on dev only;
do not push; leave work uncommitted unless the owner says otherwise. Pick
the next unchecked box in Part A or Part B per the owner's stated priority
(they are independent); load blob-connector-authoring if available. Service
docs come BEFORE enabling any real external call. Update this plan's
checkboxes and append a save-file Recent Message Log row when you stop.
```
