# Postgres Switch And Hosted Multi-User Plan

Status: proposed
Created by: Claude Fable plan session, 2026-07-07
Last updated: 2026-07-07

Read `AGENTS.md`, `docs/saves/current-handoff.md`,
`docs/architecture/server-first.md`, `docs/architecture/minimal-db.md`, and
`docs/dev/deploy-fly.md` first. Work on `dev` only; never push; deploys,
secrets, DNS, and hosted-DB pushes are owner-only. Update checkboxes as work
lands.

## Progress Checkpoint

- [ ] Phase 1: storage-boundary audit + repository protocol.
- [ ] Phase 2: Postgres repositories behind the same protocol.
- [ ] Phase 3: dual-backend test matrix.
- [ ] Phase 4: data migration tool (SQLite → Postgres, per user).
- [ ] Phase 5: hosted hardening (Fly.io, secrets, per-user encryption).
- [ ] Phase 6: cutover policy + rollback story.

## Context (verified against source 2026-07-07)

The stack promise is "SQLite until it hurts, Postgres when hosted"
(`docs/architecture/minimal-db.md`), and the storage switch was chosen as a
separate track on 2026-06-30 and never started. Current reality:

- SQLite is the live workspace: `server/storage/database.py` (schema +
  `ensure_column` upgrades) and `server/storage/repositories.py` (~10
  repository classes: users, connectors, sessions, memory, tasks, workers,
  autopilot activity/permissions, projects, project notes).
- Supabase/Postgres exists as MIRROR schema only: 13 migration files under
  `supabase/migrations/` (with a duplicate `0011_` prefix — see the
  autopilot plan's owner decision) + `server/storage/postgres.py` (psycopg
  connection helper + assistant session repository). Auth (email OTP) and
  RLS policies live there; product state does not.
- The HTTP app caches one `AssistantRuntime` per user
  (`runtime_cache.py`, per-user LRU, `check_same_thread=False` on a shared
  SQLite connection) — the design that made mobile stateful.
- Fly.io scaffolding exists (Dockerfile with a `/data` volume for SQLite,
  fly.toml, `docs/dev/deploy-fly.md`); deploy itself is owner-gated and has
  not happened.
- Default-credentials policy (`server-first.md`): product-level keys are
  limited to Supabase + Ollama.

Why this is hard: it swaps the foundation under every feature without a
feature freeze; it must preserve the per-user runtime cache semantics,
the credential encryption model (PBKDF2 + per-credential salt, master key
in `BLOB_ENCRYPTION_KEY`), and the "SQLite keeps working keyless-local"
promise for local-first users. Multi-user correctness (isolation, RLS,
connection pooling, migrations-as-truth) has never been exercised.

## Target state

One repository protocol, two backends:

- Local/dev/terminal: SQLite exactly as today (zero-config, keyless).
- Hosted: Postgres (Supabase) via `DATABASE_URL`, RLS-verified, connection
  pooling sized for Fly, migrations remain the single schema truth.
- Selection is boot-time config (`DATABASE_URL` present → Postgres), never
  per-request; mixed-backend operation is not a goal.

Hosted security shape:

- RLS protects user-owned rows, but feature code still scopes every query by
  `user_id`; RLS is defense in depth, not the only isolation.
- Privileged mutations use narrow repository/RPC paths with explicit input
  validation instead of broad table access. Public/client-safe reads should
  expose only the columns the surface needs.
- Server routes re-check auth, membership, entitlement, and connector
  connection state even if the UI already checked.
- Background cleanup and migration jobs are claim-once, retryable, and
  auditable (`status`, `attempts`, `run_after`, `last_error`) before they touch
  user or provider state.

## Phase 1 — Storage-boundary audit + repository protocol

- [ ] Inventory every SQLite touchpoint OUTSIDE `server/storage/` (grep
  `sqlite3`, `data/*.sqlite3`, direct `connection.` use in runtime/
  http/autopilot). Anything bypassing repositories gets a repository method
  first — no direct SQL in feature code may survive this phase.
- [ ] Extract a `StorageBackend`/repository Protocol set (typing.Protocol,
  stdlib style) from the EXISTING repository class signatures — the SQLite
  classes already define the contract; do not redesign methods while
  extracting.
- [ ] Bootstrap builds repositories from one `build_storage(env)` factory;
  runtime/autopilot/scheduler receive repositories, never connections.

**Files:** `server/storage/repositories.py`, `server/storage/database.py`,
`server/assistant_api/bootstrap.py`, `server/assistant_api/runtime_cache.py`,
`tests/test_storage.py`.
**Risks:** hidden connection sharing (the runtime cache reuses one SQLite
connection across users today — the factory must keep that for SQLite while
giving Postgres a pool). Behavior must not change in this phase: pure
refactor, full suite is the gate.
**Acceptance:** suite green with zero behavior diffs; no `sqlite3` imports
outside `server/storage/`.

## Phase 2 — Postgres repositories

- [ ] Implement the protocol against psycopg (extend
  `server/storage/postgres.py` into a package if needed): same tables the
  migrations define — where SQLite schema and migrations have drifted,
  MIGRATIONS WIN and SQLite's `ensure_column` catches up (schema-alignment
  duty).
- [ ] Concurrency: a small connection pool (psycopg_pool), short
  transactions, explicit `user_id` scoping on every query (RLS is
  belt-and-braces, not the only isolation).
- [ ] Encryption unchanged: credentials encrypt/decrypt in server code with
  `BLOB_ENCRYPTION_KEY` + per-credential salt; Postgres stores the same
  ciphertext columns (migration 0009/0010 shapes already exist).

**Files:** `server/storage/postgres.py` (or `server/storage/pg/`),
`pyproject.toml` (psycopg extra if not present), `.env.example`.
**Risks:** SQL dialect drift (parameter style, upsert syntax, boolean/JSON
types); autoincrement vs identity; UTC discipline on timestamps.
**Acceptance:** Phase 3 matrix green.

## Phase 3 — Dual-backend test matrix

- [ ] Repository test suites run against BOTH backends: SQLite in-memory
  (as today) and Postgres via env-gated tests
  (`BLOB_TEST_DATABASE_URL` set → run; absent → skip with a LOUD count in
  the validation docs so the skip trap stays known).
- [ ] A local Postgres for tests comes from `supabase start` (CLI local
  stack) or a plain Docker postgres — document the choice in
  `docs/dev/local-postgres.md`; never run tests against the hosted DB.
- [ ] Contract tests assert cross-backend equivalence for the tricky bits:
  connector credential round-trip, task capsule ordering, memory search,
  autopilot activity rows, project notes.

**Files:** `tests/test_storage_postgres.py`, `docs/dev/local-postgres.md`,
`docs/validation/` note on expected skip counts.
**Acceptance:** both matrices green locally; CI story stated honestly (CI
runs SQLite-only unless a postgres service is added — record as known gap).

## Phase 4 — Data migration tool

- [ ] `python -m server.storage.migrate_to_postgres --user <id> --all`:
  copies users, connections (ciphertext as-is), sessions, memory, tasks,
  projects, notes, autopilot rows from the local SQLite file to Postgres;
  idempotent (upsert by primary key), dry-run mode, row-count report per
  table, refuses to run without explicit `--yes`.
- [ ] Verify step built in: re-read both sides and diff counts + spot
  checksums; print a truthful report (no "migrated!" without numbers).

**Files:** new `server/storage/migrate_to_postgres.py`, tests with a temp
SQLite + test Postgres.
**Risks:** encryption key mismatch between machines (ciphertext moves, key
must be the same `BLOB_ENCRYPTION_KEY` — say so in the tool's preflight);
partial failure mid-copy (idempotence makes rerun safe).
**Acceptance:** golden-path test migrates a seeded SQLite and verifies
counts; rerun changes nothing.

## Phase 5 — Hosted hardening (owner-gated execution)

- [ ] Fly deploy readiness re-check per `docs/dev/deploy-fly.md`: secrets
  (`BLOB_ENCRYPTION_KEY`, `DATABASE_URL`, Supabase keys, optional Ollama
  cloud key) via `fly secrets`, `/data` volume becomes unnecessary in
  Postgres mode (SQLite fallback stays for single-box mode — keep the
  volume until cutover).
- [ ] Runtime-cache sizing + eviction under multi-user load: cache keys are
  user ids from Supabase-verified tokens ONLY (anonymous/None-key runtime
  disabled in hosted mode — verify `cached_runtime_provider` behavior and
  gate it).
- [ ] RLS verification pass: with two real test users, prove user A cannot
  read user B's rows through any API route (scripted probe, results into
  `docs/validation/`).
- [ ] `get_advisors` (Supabase security/performance advisors) run and
  findings triaged before first real deploy.

**Files:** `docs/dev/deploy-fly.md` updates, `server/assistant_api/
runtime_cache.py`, probe script under `scripts/`.
**Risks:** this phase mixes agent-preparable work with owner-only actions —
every owner step stays marked `(owner)`; agents prepare and verify locally.
**Acceptance:** a written go/no-go checklist in `deploy-fly.md` with every
box either checked or truthfully blocked-on-owner.

## Phase 6 — Cutover policy + rollback

- [ ] Cutover order: hosted API boots Postgres mode → owner migrates their
  own data with the Phase 4 tool → physical-phone rehearsal against the
  hosted URL (`EXPO_PUBLIC_BLOB_API_URL=https://api.blob.lifbom.com`) → local
  SQLite remains the dev default indefinitely.
- [ ] Rollback story: hosted trouble → point mobile back at LAN SQLite
  server; nothing in the cutover may make local mode second-class.
- [ ] Update `docs/architecture/minimal-db.md` (KNOWN-STALE list candidate)
  and `server-first.md` in the same change as the mode switch.

**Acceptance:** rehearsal passes hosted; local mode still fully green;
docs updated; save-file row + checklist mirror.

## Owner decisions needed

- [ ] Supabase Postgres direct vs. a separate managed Postgres (proposed:
  Supabase — auth and RLS already live there).
- [ ] Whether hosted mode allows the anonymous/no-token runtime at all
  (proposed: no).
- [ ] Timing: before or after the mobile MVP demo (proposed: after — the
  demo runs great on LAN SQLite).

## Kickoff prompt for a fresh agent

```text
Read AGENTS.md, docs/saves/current-handoff.md,
docs/architecture/server-first.md, docs/architecture/minimal-db.md, and
docs/plans/postgres-switch-and-hosted-multiuser-plan-2026-07-07.md. Work on
dev only; never push; never touch hosted resources or .env files (owner
steps stay marked). Execute the next unchecked phase (Phase 1 is a pure
refactor gated on a green suite). Update this plan's checkboxes and append
a save-file Recent Message Log row when you stop.
```
