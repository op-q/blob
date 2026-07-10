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

- **Branches:** `main` is release-only; `dev` is the integration branch. The
  repository owner may work directly on `dev` for solo development. Everyone
  else uses a short-lived topic branch and a pull request into `dev`.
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

## Branch And Pull Request Workflow

1. Start from current `dev` and create a topic branch:

   ```bash
   git switch dev
   git pull --ff-only
   git switch -c fix/short-description
   ```

2. Use one of `feat/`, `fix/`, `docs/`, `refactor/`, `test/`, `chore/`, or
   `ci/`. Keep one coherent change per branch; do not mix unrelated cleanup
   into the pull request.
3. Make small thematic commits and run the checks that cover the change. If
   `dev` moves, merge current `dev` into the topic branch and resolve conflicts
   there. Do not rewrite shared history.
4. Authorized human contributors may push their own topic branches and open a
   draft pull request targeting `dev`. Coding agents need explicit approval for
   each push, pull-request, merge, or branch-deletion action.
5. In the pull request, explain the problem and solution, list validation run,
   call out owner-gated or untested work, and link the relevant issue or plan
   when one exists. Keep docs and tests in the same pull request as behavior.
6. Resolve review feedback and required checks before merge. Prefer squash
   merge for a clean integration history, then delete the merged topic branch.

Direct pushes to `main` are forbidden. Direct pushes to `dev` are reserved for
the repository owner's solo workflow and explicitly designated maintainers.
Releases move from `dev` to `main` through an owner-approved pull request.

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

Agent authorization is intentionally narrower than human contributor access:
creating a local topic branch and local commits is allowed, but any remote push,
pull request, merge, deploy, or branch deletion requires an explicit instruction
for that action.
