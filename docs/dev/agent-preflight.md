# Agent Preflight (the end-of-session gate)

Added 2026-07-07. One command any coding agent — regardless of model
strength or harness — runs before finishing a session:

```bash
.venv/bin/python scripts/agent_preflight.py           # standard gate
.venv/bin/python scripts/agent_preflight.py --full    # + npm run check
.venv/bin/python scripts/agent_preflight.py --owner-approved AGENTS.md
```

Exit 0 = pass (warnings allowed), 1 = failures to fix or report, 2 = the
script could not run its own safety checks (treat as failure).

## Why it exists

The repo's rules live in `AGENTS.md` and the skills, but rules in prose
only bind agents smart enough to load and follow them. This gate enforces
the mechanical ones in code — the same philosophy as the autopilot
never-touch guard, which it reuses directly
(`server/autopilot/guardrails.py`), so the protected-path list has exactly
one home.

## What it checks

- **Branch hygiene:** `main` and detached HEAD are a FAIL; `dev` and topic
  branches are valid. A worktree nested inside the repository is a FAIL
  (incident `547ba03`); multiple external worktrees are a cleanup WARN.
  Topic branches without an upstream and unpushed local commits are WARNs with
  the never-push-without-a-fresh-grant reminder.
- **Owner-gated paths (FAIL):** any working-diff path the never-touch guard
  protects (`.env*`, `AGENTS.md`, existing migrations, auth/billing/deploy
  config, `docs/product/autopilot.md`). `--owner-approved <path>`
  downgrades to WARN for edits the owner explicitly sanctioned — using the
  flag is a statement, and the grant must be named in the save-file row.
- **Paired duties (WARN):** personality code ↔ personality doc together;
  migrations ↔ `server/storage/database.py` alignment; connector code ↔
  `docs/services/` doc; behavior change ↔ tests; non-empty diff ↔
  save-file Recent Message Log row.
- **The suite:** runs `unittest discover` with the venv interpreter,
  understands the skip trap (~24 skips outside the venv is normal, 0
  inside), fails loudly on failures.
- **Typechecks:** `--full` runs `npm run check`; without it, changed
  `apps/` code produces a WARN so client changes never ship untypechecked.

It ends with a one-line block to paste into the save-file row and the five
rules past incidents keep teaching.

## What it does NOT do

It cannot judge whether code is good, personality is intact, or docs tell
the truth — it enforces the mechanical floor so human/agent attention goes
to the parts that need judgment. A passing preflight is necessary, not
sufficient.
