# Docs Index

Docs are part of Blob's operating system, not afterthought notes. Keep every doc
short, current, and tied to real server behavior. If behavior changes, update
the code, the tests, and the relevant doc together — do not hide product rules
in prompts only.

`AGENTS.md` (repo root) is the canonical agent guide and takes precedence over
anything here. This file is the map of everything under `docs/`.

## Start Here

New to the project, read these first, in order:

1. `product/companion-thesis.md` — what Blob is and the experience it promises.
2. `personality/blob.md` — Blob's character ("The Sleepy Collector").
3. `architecture/server-first.md` — the core architecture rule: the server is
   the operator, the model is a replaceable adapter.
4. `product/roadmap.md` — phase order and the V1 definition of done.
5. `checklist.md` — the tactical, living checkpoint list.

## Project Policies

- [`../LICENSE`](../LICENSE) — Apache License 2.0 for Blob's original work.
- [`../NOTICE`](../NOTICE) — project and bundled-asset attribution notices.
- [`../THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md) — bundled
  dependency and asset notices.
- [`../.github/CONTRIBUTING.md`](../.github/CONTRIBUTING.md) — contribution
  workflow and validation expectations.
- [`../.github/SECURITY.md`](../.github/SECURITY.md) — private vulnerability
  reporting and testing rules.

## Layout

```text
docs/
  architecture/   system boundaries and durable architecture rules
  product/        product behavior, interaction model, and UX decisions
  personality/    Blob's character source of truth and voice rules
  plans/          full AI-created plans with checkbox progress
  services/       per-service connector/provider reference docs
  rules/          reusable engineering rules for future work
  validation/     dated exploratory API and product-readiness test reports
  dev/            local development setup notes for specific tools
  saves/          cross-agent handoff/save files for continuity
  users/          durable user/developer workflow memory
  checklist.md    living milestone roadmap (tactical)
  CODEX_COMMANDS.md  short commands humans/agents can run
```

## Architecture (`architecture/`)

- `server-first.md` — the server is the assistant operator; the model is a
  replaceable reasoning adapter behind server policy.
- `deployment-profiles.md` — the local computer, mobile-cloud hosted, and
  owner self-hosted profiles, including identity, billing, storage, and
  no-sync boundaries.
- `local-operator.md` — private local mode, brain/worker/connector/runtime
  boundaries, approved roots, and worker evidence.
- `minimal-db.md` — current minimal DB schema and local setup, kept aligned with
  the Supabase migrations.
- `dynamic-connectors.md` — dynamic connector runtime so Blob does not grow one
  bespoke backend per service (MCP, OpenAPI/discovery, built-ins, thin adapters).
- `dynamic-mcp.md` — MCP-specific admission, discovery, policy, and execution
  direction for arbitrary MCP servers.

## Product (`product/`)

- `companion-thesis.md` — mainstream working-companion product direction.
- `attention-operator.md` — Blob as a general attention-preserving operator,
  with development as the first proving ground.
- `blob-v1-goals.md` — the current V1 target and small goals.
- `roadmap.md` — narrative roadmap, phase order, and V1 definition of done.
- `autopilot.md` — supervised autonomy: the self-improvement loop, ownership
  model, never-touch list, and standing permissions.
- `mvp-demo.md` — the current sprint: next-week showable MVP, demo flow, and
  ordered technical priorities.
- `interaction-model.md` — the one permanent interaction model: conversation
  controls state.
- `discussion-behavior.md` — always-answer, connector-awareness, and
  personality-talk rules.
- `connector-ground-rules.md` — connector safety, autonomy levels, and approval
  rules.
- `projects-and-tasks.md` — projects, queued tasks, scheduled tasks, and
  standalone routines.
- `token-aware-delegation.md` — banked work orders, per-connector token
  budgets, and the reset-aware dispatch loop (planned).
- `mobile-app.md` — one-view mobile app rules and Blob presence.
- `onboarding-billing.md` — authentication, onboarding, and billing behavior.
- `blob-face-language.md` — source of truth for the full-body slime form and the
  extended Rive visual contract.
- `blob-rive-build-plan.md` — pixel-art starter build plan for the Rive
  character.

## Personality (`personality/`)

- `blob.md` — Blob personality design and the canonical character, including the
  signature voice direction.
- `workshop.md` — open questions for evolving the personality thoroughly.

## Plans (`plans/`)

Full AI-created plans. These files preserve the entire plan context, phases,
risks, validation steps, and prompts so work can resume across token limits and
machines. Keep progress updated with `[ ]` and `[x]`.

- `plans/README.md` — the plan contract every agent follows plus the full
  index (active plans and the 2026-07-07 hard-problems library: autopilot
  completion, scheduler/routines, companion concurrency, self-building
  connectors, token-aware delegation, OAuth + remote MCP, Postgres/hosted).
- `mobile-first-mvp-plan-2026-07-07.md` — recovered full mobile-first MVP plan
  (the current active handoff path).
- `docs-organization-plan-2026-07-07.md` — proposed docs split and cleanup plan.

## Services (`services/`)

External service and connector reference docs. New real connectors must follow
`rules/SERVICE_DOCS.md` and add a doc here before being enabled.

- `codex.md` — Codex web/cloud, local CLI/app boundaries, GitHub PR path, and
  Blob connector status.
- `cli-workers.md` — local Codex, Claude Code, and optional Ollama worker
  configuration, permissions, failure modes, and validation.
- `elevenlabs.md` — ElevenLabs text-to-speech configuration, boundaries, and failure modes.
- `github.md` — GitHub scopes, read/write actions, and approval rules for the doer loop.
- `google-calendar.md` — Calendar scopes, actions, approvals, failure modes.
- `mcp.md` — Model Context Protocol connector reference.
- `stripe.md` — Stripe billing reference.
- `supabase.md` — Supabase service reference.
- `web-search.md` — canonical web-search service doc.

## Rules (`rules/`)

- `SERVICE_DOCS.md` — required shape for every external service doc.

## Validation (`validation/`)

Exploratory test reports and repeatable test recipes.

- `server-api-shakeout-001-2026-07-04.md` — first deep HTTP API shakeout
  report, focused on phone-readiness, persistence, connectors, and background
  work.
- `server-api-shakeout-template.md` — repeatable checklist and invocation
  prompt for future numbered API shakeouts.
- `ai-test-logging-manual.md` — required evidence checklist for AI-run manual
  tests, chat-log triage, and validation reports.
- `terminal-chat-shakeout-001-2026-07-06.md` — 10 terminal conversation
  shakeout covering projects, Codex/GitHub/Claude workflow readiness, memory,
  notes, connectors, weather, and capability/status routing.
- `terminal-chat-shakeout-002-2026-07-07.md` — retest report for the
  trust-repair campaign: per-finding evidence, offline and live-provider
  passes, and the re-run recipe.
- `probes/` — assertable probe lanes for `scripts/terminal_shakeout.py`
  (one file per conversation; expectations ride on each line).

## Dev (`dev/`)

Local setup notes for specific tools.

- `local-development.md` — the full "run Blob locally, tune its brain, and talk
  to the live API" guide; the deep companion to the root `README.md` quick
  start (reasoning-provider tuning, voice, terminal behavior, memory env, the
  HTTP/WebSocket surface, clients, and hosted setup links).
- `agent-preflight.md` — the one-command end-of-session gate every agent
  runs (`scripts/agent_preflight.py`): never-touch guard on the diff,
  paired-file duties, suite + skip trap, typecheck nudge.
- `autonomous-agent-workflow.md` — the Codex Sol/Claude Fable division of work,
  architecture escalation, selective review, durable handoffs, reusable
  prompts, and controlled workflow evolution.
- `deploy-fly.md` — Fly.io deploy steps for the hosted API at
  api.blob.lifbom.com, with owner-only moments marked.
- `email-templates/` — source of truth for every email Blob sends: one folder
  per template (`body.html` + `body.txt`), subjects/variables and the
  Postmark-vs-Supabase destination split in its README
  (see `docs/services/postmark.md`).
- `desktop-install.md` — one-command desktop installer target and hosted
  install-script rules.
- `mobile-rive-dev-build.md` — fresh-computer mobile, Rive, and EAS dev-build
  setup.

## Saves (`saves/`)

Lightweight cross-agent handoff files:

- `saves/README.md` — save-file map and archive rules.
- `saves/current-handoff.md` — current save, recent message-level work history,
  small goals, and V1 continuity for Codex/Claude handoff.
- `saves/archive/` — monthly archives of older message-log rows.
- `saves/rive-character-handoff.md` — designer handoff for authoring the
  actual `.riv` art.

## Users (`users/`)

Durable user/developer workflow memory. Keep this folder free of secrets.

- `users/maintainer/memory.md` — maintainer collaboration, planning, and
  validation preferences.
- `users/templates/memory.md` — template for future dev-user memory files.

## Conventions

- Keep docs in sync with code and tests in the same change.
- Add a service doc before enabling a real external connector.
- Save full AI-created plans in `plans/`, not in chat-only context.
- Use `reasoning_provider`/`ReasoningProvider` naming in docs, not model-provider
  names, when describing the brain boundary.

## Known Cleanup

Tracked so it is not lost, but left alone for now to avoid breaking references:

- `CODEX_COMMANDS.md` and `rules/SERVICE_DOCS.md` use SHOUTING_CASE while the
  rest of `docs/` is kebab-case; rename only with a sweep of references in
  `AGENTS.md`, `CLAUDE.md`, and cross-doc links.
