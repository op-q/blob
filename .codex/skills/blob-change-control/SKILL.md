---
name: blob-change-control
description: >
  Load BEFORE committing, pushing, opening a PR, or deciding whether a change is
  allowed in the Blob repo. Covers: integration/topic branch rules, the autopilot
  never-touch list, which changes need owner approval, what must accompany a
  behavior change (tests, docs, save-file row), commit style, connector
  enablement gates, personality/schema paired-file duties. Triggers: "can I
  push", "should I edit AGENTS.md / .env / migrations / approval policy",
  "open a PR", "commit this work", "is this change allowed", "fly deploy",
  "change connector scopes", or any doubt about whether an action needs the owner.
---

# Blob Change Control

How changes are classified, gated, and reviewed in this repo, with the incident
behind each rule. Facts dated 2026-07-03 unless noted.

**Jargon:** "the owner" = the single human user of this personal project.
"Never-touch list" = actions requiring explicit owner approval, defined in
`docs/product/autopilot.md`. "Save file" = `docs/saves/current-handoff.md`.

## When NOT to use this skill

- Running tests/typechecks (the gate mechanics) → `blob-validation-and-qa`
- Doc formatting and house style → `blob-docs-and-writing`
- Building the autopilot feature itself → `blob-autopilot-campaign`
- Understanding WHY the architecture is shaped this way → `blob-architecture-contract`

## The one hard rule

> **Blob can improve Blob, but Blob cannot silently change the rules that
> govern Blob.** — `docs/product/autopilot.md` (owner-stated 2026-07-02)

This applies to coding agents working on this repo, not just the product
feature. If your change would alter safety rules, permissions, approval policy,
or `AGENTS.md`, stop and ask the owner.

## Branch workflow (non-negotiable)

Source: `AGENTS.md` "Branch Workflow (read first)".

| Rule | Detail |
|---|---|
| Protect `main` | Release-only; promotion from `dev` requires an owner-approved release PR |
| Integrate through `dev` | The owner may work directly on `dev`; other contributors and isolated/concurrent agents use short-lived topic branches from `dev` and target `dev` in a PR |
| Never push or open a PR | Unless the owner explicitly grants that exact action — a grant for one push does not carry to the next (save file rows 2026-07-02: "push awaits explicit grant") |
| Never force-push / rewrite shared history / merge / delete branches | `docs/product/autopilot.md` "Branch and repo rules" |

Incident: commit `547ba03` had to remove two accidentally committed worktree
gitlinks (`.claude/worktrees/docs-cleanup`, `.claude/worktrees/keyless`). Keep
worktrees outside the repository and remove temporary ones after integration.
Topic branches themselves are expected and are not the cause of that incident.

## The never-touch list (owner approval required)

Source: `docs/product/autopilot.md` "Never without explicit owner approval".
Enforcement is **prompt-level only** as of 2026-07-03 — checklist Milestone 12
"Enforce the never-touch list in code" is unchecked. That makes discipline
YOUR job, not the tooling's.

- `main` branch, production releases, deployments, production user data
- secrets, `.env` files, API keys, auth provider configuration
- billing, payments, legal/privacy text
- connector scopes or any permission expansion
- `AGENTS.md`, autonomy/safety rules, approval policy, deploy policy
- destructive git operations (reset, force push, history rewrite, branch deletion)
- anything that expands Blob's own authority
- unclear high-impact product direction

Allowed under standing permission (same doc): edit normal app/server/docs/tests
code on `dev` or a local topic branch; add tests; run unittest/typecheck/build;
local commits with clear messages; delegate to coding agents; auto-fix low-risk
review findings.

## Change classes and their gates

| Change class | Gate | Source |
|---|---|---|
| Normal code + tests on `dev` or a topic branch | Allowed; behavior changes MUST add tests | `AGENTS.md` Coding Rules |
| Personality/tone change | Update `docs/personality/blob.md` AND `server/assistant_api/personality.py` **together** | `AGENTS.md` Personality Rules; see `blob-personality-voice` |
| New/changed connector | Service doc in `docs/services/` required FIRST (shape: `docs/rules/SERVICE_DOCS.md`); execution must route through `ConnectorExecutor` | `AGENTS.md` Coding Rules; see `blob-connector-authoring` |
| Schema change | SQLite (`server/storage/database.py`, additive `ensure_column`) and `supabase/migrations/` must stay conceptually aligned | `AGENTS.md` Coding Rules; see `blob-architecture-contract` |
| Connector write actions | Must create approval requests before execution; draft-vs-act split per `docs/product/connector-ground-rules.md` (drafting allowed; send/publish/merge/deploy/delete need explicit approval; money-movement categories are blocked outright) | connector-ground-rules.md |
| Deploy / secrets / DNS / EAS builds / ElevenLabs credits | **Owner-only.** Marked `(owner)` in `docs/checklist.md` Current Sprint | autopilot.md; deploy-fly.md "Safety Rules" |
| Hosted Supabase migration push | Owner-context operation; verify, don't assume (see `blob-run-and-operate`) | save file 2026-06-26 rows |

## Post-change duties (every meaningful session)

1. Update `docs/checklist.md` if work adds/completes a checkpoint (`AGENTS.md` Coding Rules).
2. Append a row to the `Recent Message Log` in `docs/saves/current-handoff.md`;
   update its `Current Save` section if the focus changed (save file "Update Rules").
3. Keep `AGENTS.md` in sync when architecture or commands change — but note
   editing `AGENTS.md` itself is on the never-touch list, so propose the edit
   to the owner rather than silently applying it when the change touches rules.
4. Keep docs in sync with behavior in the same change (`docs/README.md` Conventions).

Failure mode this prevents: commit `4682abf` (EAS profile change) landed on dev
with **no save-file row** — the next agent had to rediscover it from `git log`.

## Commit style

Evidence: save file rows 2026-06-29 and 2026-07-02 ("Split-committed the
session pile to dev as three thematic commits"); `git log --oneline` shows
single-theme messages.

- Prefer 2–3 **thematic** commits over one blob or many fragments.
- Message = one plain sentence describing the theme ("Fix Blob lying about
  connectors"), no conventional-commit prefixes (verify: `git -C /home/user/code/blob log --oneline -15`).
- Never commit secrets. `.env*` is gitignored (`.gitignore` lines 15–18);
  generated files/caches/unrelated formatting churn stay out (`AGENTS.md` Coding Rules).

## Rule → incident table (why each rule exists)

| Rule | Incident / decision behind it |
|---|---|
| No owner-mode code path; access comes from connectors only | Owner corrected a wrong "product-owner mode" framing twice on 2026-07-02; commits `b003273` + `88d9e2d`; `docs/product/autopilot.md` "Ownership Model" |
| No example personality lines in docs | `docs/personality/examples.md` deleted in `f8a798f` — a 3B model parroted example lines verbatim (save row 2026-06-29) |
| Do not start localhost/dev servers to validate | `AGENTS.md` Architecture Rules; validate with typecheck/build instead |
| Never claim success without a real result | Fake-success incidents: silent key-drop reported "connected" (fixed in `71c46be`), hallucinated clock (fixed in `6c87efa`) — see `blob-debugging-playbook` |
| Web stays on `next dev --webpack` | Next 16.2/Turbopack local request hang (`apps/web/README.md`) — `open`: revisit when Next fixes it |
| Keep worktrees outside the repo; remove temporary ones after integration | `547ba03` gitlink cleanup |

## Decision checklist before you commit

Mechanical items below are enforced by `.venv/bin/python
scripts/agent_preflight.py` (added 2026-07-07; see
docs/dev/agent-preflight.md) — run it first, then judge the rest.

- [ ] On `dev` for the owner/integration lane, or a topic branch from `dev`?
- [ ] Nothing on the never-touch list touched without an owner grant?
- [ ] Behavior change → test added? (`blob-validation-and-qa` for the ladder)
- [ ] Connector/personality/schema paired duties done (table above)?
- [ ] `docs/checklist.md` + save-file row updated?
- [ ] Commits thematic, no secrets, no generated-file churn?
- [ ] NOT pushing/opening a PR/merging/deleting a branch unless this session has an explicit grant for that action?

## Provenance and maintenance

- Never-touch list current? → `grep -n "Never without" docs/product/autopilot.md`
- Enforcement still prompt-only? → `grep -n "Enforce the never-touch" docs/checklist.md` (unchecked box = still prompt-only)
- Branch rules unchanged? → `grep -n "Branch Workflow" AGENTS.md`
- Commit style drift? → `git log --oneline -15`
- Gitignore still covers .env? → `grep -n "^\.env" .gitignore`

All paths relative to the repo root. Run all verification from the repo root.
