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

## Layout

```text
docs/
  architecture/   system boundaries and durable architecture rules
  product/        product behavior, interaction model, and UX decisions
  personality/    Blob's character source of truth and voice examples
  services/       per-service connector/provider reference docs
  rules/          reusable engineering rules for future work
  dev/            local development setup notes for specific tools
  checklist.md    living milestone roadmap (tactical)
  CODEX_COMMANDS.md  short commands humans/agents can run
```

## Architecture (`architecture/`)

- `server-first.md` — the server is the assistant operator; the model is a
  replaceable reasoning adapter behind server policy.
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
- `interaction-model.md` — the one permanent interaction model: conversation
  controls state.
- `discussion-behavior.md` — always-answer, connector-awareness, and
  personality-talk rules.
- `connector-ground-rules.md` — connector safety, autonomy levels, and approval
  rules.
- `projects-and-tasks.md` — projects, queued tasks, scheduled tasks, and
  standalone routines.
- `mobile-app.md` — one-view mobile app rules and Blob presence.
- `onboarding-billing.md` — authentication, onboarding, and billing behavior.
- `blob-face-language.md` — source of truth for the full-body slime form and the
  extended Rive visual contract.
- `blob-rive-build-plan.md` — pixel-art starter build plan for the Rive
  character.
- `ponchii-reuse-notes.md` — historical notes on what to reuse from the Ponchii
  prototype.

## Personality (`personality/`)

- `blob.md` — Blob personality design and the canonical character.
- `examples.md` — canonical voice examples (shaping, not scripts to repeat).
- `workshop.md` — open questions for evolving the personality thoroughly.

## Services (`services/`)

External service and connector reference docs. New real connectors must follow
`rules/SERVICE_DOCS.md` and add a doc here before being enabled.

- `google-calendar.md` — Calendar scopes, actions, approvals, failure modes.
- `mcp.md` — Model Context Protocol connector reference.
- `stripe.md` — Stripe billing reference.
- `supabase.md` — Supabase service reference.
- `web-search.md` — canonical web-search service doc.

## Rules (`rules/`)

- `SERVICE_DOCS.md` — required shape for every external service doc.

## Dev (`dev/`)

Local setup notes for specific tools.

- `autonomous-agent-workflow.md` — dev-first workflow and prompt templates for
  coordinating Codex, Claude, or future coding workers.
- `desktop-install.md` — one-command desktop installer target and hosted
  install-script rules.
- `mobile-rive-dev-build.md` — fresh-computer mobile, Rive, and EAS dev-build
  setup.
- `web-search.md` — older/fuller web-search dev note; overlaps
  `services/web-search.md` and is a candidate for consolidation into it.

## Saves (`../saves/`)

Lightweight cross-agent handoff files, not part of `docs/`:

- `../saves/blob-version-history.md` — current save, message-level work history,
  small goals, and V1 continuity for Codex/Claude handoff.
- `../saves/rive-character-handoff.md` — designer handoff for authoring the
  actual `.riv` art.

## Conventions

- Keep docs in sync with code and tests in the same change.
- Add a service doc before enabling a real external connector.
- Use `reasoning_provider`/`ReasoningProvider` naming in docs, not model-provider
  names, when describing the brain boundary.

## Known Cleanup

Tracked so it is not lost, but left alone for now to avoid breaking references:

- `dev/web-search.md` and `services/web-search.md` overlap; fold the dev note
  into the service doc when convenient.
- `CODEX_COMMANDS.md` and `rules/SERVICE_DOCS.md` use SHOUTING_CASE while the
  rest of `docs/` is kebab-case; rename only with a sweep of references in
  `AGENTS.md`, `CLAUDE.md`, and cross-doc links.
