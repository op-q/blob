# Docs Map

Blob uses docs as part of the product operating system. Keep docs short,
current, and tied to server behavior.

## Where Things Go

- `architecture/`: durable architecture rules and system boundaries.
- `product/`: product behavior, interaction model, and UX decisions.
- `personality/`: Blob personality source of truth and examples.
- `services/`: external service and connector docs.
- `rules/`: reusable engineering rules for future work.
- `dev/`: local development notes for specific tools.
- `../saves/`: lightweight save files for cross-agent handoff, current work
  history, and agent continuity.
- `dev/mobile-rive-dev-build.md`: fresh-computer mobile, Rive, and EAS dev-build setup.
- `dev/desktop-install.md`: one-command desktop installer target and hosted
  install-script rules.
- `checklist.md`: current milestone roadmap and practical next checkpoints.
- `CODEX_COMMANDS.md`: short commands agents and humans can run.
- `architecture/dynamic-connectors.md`: dynamic connector runtime rules for
  MCP, OpenAPI/discovery docs, built-ins, and thin adapters.
- `architecture/dynamic-mcp.md`: MCP-specific admission, discovery, policy, and
  execution direction for arbitrary MCP servers.
- `product/attention-operator.md`: Blob as a general attention-preserving
  operator, with development as the first proving ground.
- `product/blob-v1-goals.md`: the current V1 target and small goals.
- `product/roadmap.md`: narrative roadmap, phase order, and V1 definition of done.
- `dev/autonomous-agent-workflow.md`: dev-first workflow and prompt templates
  for coordinating Codex, Claude, or future coding workers.
- `../apps/desktop/README.md`: desktop shell direction; one React/Vite/Electron
  app with platform adapters, not separate OS apps.

Do not hide product rules in prompts only. If behavior changes, update code,
tests, and the relevant docs together.
