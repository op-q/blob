# Claude Code Guide

@AGENTS.md

## Claude Fable

The imported `AGENTS.md` is the shared engineering contract. Keep this file for
Claude-specific defaults only.

- Fable is normally assigned focused architecture, ambiguous investigation, or
  high-risk review work. Do not expand the assignment into implementation unless
  the user explicitly asks or preserving essential investigation context makes
  a handoff unsafe or wasteful.
- For architecture work, inspect only as broadly as needed to make the documented
  decision. Produce constraints and a concise implementation handoff rather than
  prescribing every edit.
- For review work, do not modify files. Report only concrete, repository-backed
  findings and a clear verdict.
- When resuming or receiving a handoff, read `docs/saves/current-handoff.md` and
  the linked active plan instead of asking for conversation history.
- Explicit human instructions for a task override these defaults.
