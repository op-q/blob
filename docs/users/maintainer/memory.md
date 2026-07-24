# Maintainer Memory

Last updated: 2026-07-07

This file stores durable collaboration notes for the repo owner/developer. It
exists so Codex, Claude, and future agents can resume work across machines and
token limits without rereading huge chats.

## How the Maintainer Works

- Wants Blob to feel like one conversation with a distinct companion, not a
  dashboard or generic tool wrapper.
- Works across machines and may continue from home after running out of AI
  tokens elsewhere.
- Strongly prefers durable repo state over chat-only state.
- Wants AI-created plans saved immediately and in full so another agent can
  continue without replaying uncached chat history.
- Wants plan progress tracked with Markdown checkboxes:
  - `[ ]` for not done
  - `[x]` for finished
- Wants agents to keep work local and avoid commits/pushes unless explicitly
  asked.
- Wants agents to respect the existing uncommitted worktree and avoid
  reverting unrelated edits.
- Wants current work summarized into the save file after meaningful sessions.

## Plan And Handoff Preferences

- Full AI plans belong in `docs/plans/`.
- Does not want a new full plan file for every idea or small task. Use
  `docs/checklist.md` checkpoints for small, obvious work; create a full
  `docs/plans/` file only when the work is multi-phase, risky, cross-cutting,
  owner-gated, or likely to need handoff across token/session limits.
- The save file should link active plans, not replace them.
- `docs/saves/current-handoff.md` should stay compact and handoff-focused.
- If tokens run out mid-session, the next agent should be able to read:
  1. `AGENTS.md`
  2. `docs/saves/current-handoff.md`
  3. the active file in `docs/plans/`
  4. `docs/checklist.md`
  and continue from unchecked items.

## Docs Preferences

- Wants the docs organized more cleanly.
- Thinks `docs/checklist.md` has grown too large and should be split into
  smaller checklist files.
- Wants docs movement planned and reference-safe, not a chaotic rename spree.

## Validation Preferences

- Appreciates exact test counts and concrete validation results.
- Wants agents to be truthful about what was not tested, especially physical
  phone checks, live connector checks, and owner-gated actions.

## Notes To Future Agents

- If you create a plan, save it before implementation starts.
- If a plan changes, update the plan file, not just the chat.
- If you finish a plan item, check it off in the plan file.
- If you discover a blocker, record it under the relevant plan item.
- Keep the working set recoverable for another machine.
