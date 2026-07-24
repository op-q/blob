# Three Deployment Profiles Plan

Status: done
Created: 2026-07-20
Last updated: 2026-07-20

## Owner Direction

Blob must work in three forms now, while remaining one server-first product:

1. Blob local on the owner's computer.
2. Blob mobile backed by the owner's cloud deployment.
3. Blob on an owner-operated self-hosted server.

Only the owner is expected to use Blob now. The existing subscription path is
future product infrastructure and must remain intact without becoming a
requirement for the local or self-hosted forms.

## Verified Starting Point

- The local-private operator slice introduced `BLOB_MODE=local|hosted`.
  `local` bypasses Supabase authentication and entitlement; `hosted` preserves
  the existing Supabase/Postgres path.
- The hosted entitlement function already treats `admin` and `comped` roles as
  billing bypasses, so the owner's cloud account can work without an active
  subscription while the future subscription rule stays unchanged.
- Fly explicitly selects `BLOB_MODE=hosted`, and the mobile build points at the
  Fly API. That is the mobile-cloud profile.
- The existing internal-header gate covers HTTP routes but not the complete
  WebSocket authentication story, so it is not sufficient by itself as the
  identity boundary for a remotely reachable self-hosted Blob.
- Local CLI workers operate only on files visible to the machine where the
  Python server process runs. A cloud or self-hosted instance cannot reach
  repositories on the owner's computer without a future mediated bridge.
- SQLite/Postgres state is not synchronized across independent deployments.

## Architecture Decision

Keep deployment posture separate from reasoning-brain and worker selection:

- `local`: one local SQLite user, no Supabase or subscription gate, localhost
  by default. This is the primary coding-assistant profile for repositories on
  the owner's computer.
- `hosted`: Supabase bearer authentication plus the existing database-owned
  role/trial/subscription entitlement rule. The owner's `admin` role bypasses
  billing now; the same path can serve subscriptions later.
- `self_hosted`: one owner, SQLite, no Supabase or subscription gate, and a
  required server-owned bearer token for both HTTP and WebSocket callers.
  The token maps to `ASSISTANT_LOCAL_USER_ID` and is never persisted or logged.

The canonical environment spelling is `self_hosted`. Empty or wrong
self-hosted tokens fail closed. Local mode remains zero-key and loopback-first.
Hosted mode remains positively authenticated and entitled.

## Workflow Change Proposal — Accepted By Owner

- **Current rule:** the local-private slice recognizes only `local` and
  `hosted`; local bypasses hosted identity, while hosted uses Supabase and the
  subscription-capable entitlement function.
- **Proposed change:** recognize a third `self_hosted` posture with single-owner
  bearer authentication, SQLite, and no subscription requirement. Keep local
  and hosted semantics unchanged.
- **Source and reason:** the owner explicitly stated on 2026-07-20 that all
  three forms must work now and that subscriptions are future, not the current
  owner experience.
- **Repository evidence:** Fly and mobile already form the hosted path; local
  SQLite and workers already form the computer path; the missing distinction is
  a remotely reachable owner server that must not inherit either public hosted
  billing or unauthenticated local behavior.
- **Benefits:** one explicit mode per deployment, no subscription dependency
  for owner infrastructure, and no deletion or fork of future commercial code.
- **Risks/tradeoffs:** another configuration value and secret; independent
  instances still do not synchronize; bearer security requires TLS when
  exposed beyond a trusted network.
- **Affected files/wording:** add `self_hosted` to `BLOB_MODE`, require
  `BLOB_SELF_HOSTED_TOKEN`, attach Supabase only for `hosted`, and document
  local/hosted/self-hosted as distinct deployment profiles.
- **Trial/success criteria:** unit-test exact token acceptance/rejection and
  all three auth paths; run full backend/client checks; do not deploy or mutate
  external accounts.
- **Model disagreement:** none. The previous two-mode implementation was a
  narrower interpretation of the owner's deployment intent.
- **Decision:** accepted by the owner in the 2026-07-20 correction. This is the
  named grant for the necessary configuration, safety-document, and deploy-doc
  synchronization; it does not authorize deployment, secrets, commit, or push.

## Scope

### Runtime and security

- [x] Extend strict operating-mode parsing to `local`, `hosted`, and
  `self_hosted`.
- [x] Attach Supabase terminal/HTTP authentication only in `hosted` mode.
- [x] Add `BLOB_SELF_HOSTED_TOKEN` and constant-time bearer verification for
  the self-hosted HTTP/WebSocket caller boundary.
- [x] Keep local callers anonymous/local and hosted callers Supabase-verified.
- [x] Carry the mobile Supabase bearer through both session creation and the
  live WebSocket upgrade.
- [x] Keep subscription entitlement checks hosted-only; self-hosted/local are
  owner deployments and bypass billing.
- [x] Extend doctor with fail-closed self-hosted token and exposure guidance.

### Tests

- [x] Pin all three mode values and reject unknown values.
- [x] Prove local ignores hosted variables and requires no token.
- [x] Prove self-hosted rejects missing/wrong bearer tokens, accepts the exact
  token, maps to the configured local user, and never touches Supabase or the
  subscription database.
- [x] Prove hosted still verifies Supabase callers and retains entitlement
  behavior.
- [x] Keep all worker/brain tests green in the focused suite.

### Documentation

- [x] Add a deployment-profile architecture document with exact setup for all
  three forms, data/project visibility, and truthful no-sync limitations.
- [x] Update `.env.example`, local-development, Fly, docs index, checklist,
  AGENTS.md, config catalogs, the completed local-operator plan note, and the
  current handoff.
- [x] Document the current owner-only cloud posture: keep public signup closed
  operationally and give the owner's existing Supabase account the `admin`
  role; do not remove billing/subscription code.

## Risks And Mitigations

- **Remote self-host exposure:** require a high-entropy bearer token, compare
  it in constant time, reject missing configuration, keep TLS/reverse-proxy and
  strict origin guidance explicit, and do not treat CORS as authentication.
- **Hosted regression:** Fly remains explicitly `hosted`; existing Supabase
  verification and database entitlement tests stay pinned.
- **Subscription architecture drift:** reuse the existing database-owned
  `admin` bypass; do not add a second hosted billing-policy implementation.
- **False continuity claims:** state clearly that independent deployments do
  not yet share memory, approvals, activity, project state, or files.
- **Worker overreach:** worker roots remain machine-local and fail closed in
  every deployment mode.

## Validation

- Focused mode/bootstrap/HTTP/doctor tests.
- `.venv/bin/python -m unittest discover -s tests` with zero skips.
- `npm run check` because mobile-cloud compatibility is part of acceptance.
- Command-level caller probes for local, hosted-misconfiguration, and
  self-hosted token acceptance/rejection; no server startup.
- `.venv/bin/python scripts/agent_preflight.py` with the owner-directed grants
  for `.env.example`, `AGENTS.md`, and `fly.toml` already named in this plan and
  the save row.

Results before preflight: focused profile/API/doctor/worker suite 96 passed;
full backend suite 702 passed with zero skips; `npm run check` passed the same
702 backend tests, mobile/desktop/web typechecks, and 39 web tests. Direct
caller probes returned local anonymous, self-hosted wrong token `401`, exact
owner token `owner-local`, and hosted missing auth `503`. Doctor reported the
self-hosted TLS warning and hosted missing-auth failure without printing a
token. Preflight 2026-07-20 passed with zero failures and five expected
warnings: the unpushed topic branch, three declared owner-gated paths, and its
typecheck nudge; `npm run check` had already passed all client typechecks. No
server or external service was started.

## Acceptance Criteria

- All three deployment profiles are explicit, runnable, and tested.
- Local computer mode works without Supabase, subscriptions, or a server token.
- Mobile cloud mode keeps Supabase identity and the owner's billing bypass,
  with future subscription enforcement intact.
- Self-hosted mode works without Supabase or billing and refuses callers unless
  they present its configured owner token.
- Blob never claims cross-deployment memory or filesystem access that does not
  exist.

## Recommended Follow-Up

Design one owner-controlled continuity layer so the three surfaces can share
selected memory, projects, approvals, and activity without exposing the local
filesystem. Project-file access should use an explicit paired local agent or
repository sync, never an implicit cloud path into the owner's computer.
