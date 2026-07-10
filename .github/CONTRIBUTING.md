# Contributing

BLOB is proprietary software owned by Ponchii OÜ (see [LICENSE](../LICENSE)).
Contributions are accepted only from people and coding agents expressly
authorized by the Company. By contributing, you agree that all contributions
become the exclusive property of Ponchii OÜ under the license terms.

## Before You Start

1. Read [`AGENTS.md`](../AGENTS.md) — the canonical engineering contract
   (product thesis, architecture rules, personality rules, coding rules).
2. Read [`docs/saves/current-handoff.md`](../docs/saves/current-handoff.md) for
   the current state, then the active plan it links.
3. For local setup, follow
   [`docs/dev/local-development.md`](../docs/dev/local-development.md).

## Ground Rules

- **Branches:** work on `dev` only. Only `main` and `dev` may exist. Never push
  without an explicit owner grant — each push needs its own grant.
- **Owner-gated paths:** `AGENTS.md`, `.env*`, migrations, autonomy/approval
  policy, deploys, secrets, and DNS require explicit owner approval
  (see `docs/product/autopilot.md`).
- **Tests:** behavior changes must add or update tests.
- **Docs move with behavior:** update the relevant doc, `docs/checklist.md`,
  and add a save row in `docs/saves/current-handoff.md` in the same change.
- **Paired files:** personality changes update `docs/personality/blob.md` and
  `server/assistant_api/personality.py` together; schema changes keep SQLite
  and `supabase/migrations/` aligned; new connectors need a service doc first.
- **No secrets:** never commit keys, tokens, connection strings, or `.env`
  values anywhere, including docs and fixtures.

## Validation

Run the end-of-session gate before finishing any work session:

```bash
.venv/bin/python scripts/agent_preflight.py
```

Full checks:

```bash
python3 -m unittest discover -s tests   # server suite (use .venv for FastAPI tests)
npm run check                           # suite + mobile/desktop/web typechecks
```

## Commit Style

Prefer a few thematic commits with one plain-sentence message each
(e.g. "Fix Blob lying about connectors"). No conventional-commit prefixes.

## AI Coding Agents

Codex and Claude workflows, escalation rules, and handoff shapes live in
[`docs/dev/autonomous-agent-workflow.md`](../docs/dev/autonomous-agent-workflow.md).
Agents follow the same rules as humans, plus the never-touch list.
